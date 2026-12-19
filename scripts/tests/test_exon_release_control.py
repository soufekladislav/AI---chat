"""Offline failure injection for the restricted EXON controller."""
import hashlib
import contextlib
import io
import subprocess
import importlib.util
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('release_control', Path(__file__).resolve().parents[1] / 'exon-release-control.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.root = self.home / 'app'
        self.state = self.home / 'state'
        self.work = self.home / 'work'
        for p in (self.root, self.state, self.work): p.mkdir()
        self.old = '0.6.26.15'
        self.new = '0.6.26.16'
        self.sha = 'a' * 64
        self.commit = 'b' * 40
        self.payload = {'requirements.txt': b'old dependency\n', 'chat_migrations.py': b'# unchanged\n',
                        'schema.sql': b'-- schema\n', 'upgrade-0.6.1.sql': b'-- historical\n',
                        'app.py': b'APP_VERSION="0.6.26.16"\n', 'static/account.css': b'body{color:green}',
                        'static/fresh-chat-ui/entry-0.6.26.16.js': b'new js'}
        for name, body in self.payload.items():
            if 'entry-' in name: continue
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body if c.protected('chat', name) else b'old content')
            p.chmod(0o644)
        (self.root / '.env').write_text('PRIVATE=unchanged')
        (self.root / '.env').chmod(0o600)
        (self.root / '.htaccess').write_text('unchanged')
        self.previous = {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def package(self, payload=None):
        payload = self.payload if payload is None else payload
        archive = self.work / 'release.zip'
        inner = {'version': self.new, 'files': {n: hashlib.sha256(b).hexdigest() for n, b in payload.items()}}
        with zipfile.ZipFile(archive, 'w') as z:
            for name, body in payload.items(): z.writestr(name, body)
            z.writestr('release-manifest.json', json.dumps(inner))
        return {'version': self.new, 'sha256': c.digest(archive)}, archive

    def run_deploy(self, payload=None, waits=None):
        manifest, archive = self.package(payload)
        with patch.object(c, 'verified_manifest', return_value=(manifest, archive)), patch.object(c, 'verify_live', return_value=self.old), patch.object(c, 'check_syntax'), patch.object(c, 'wait_live', side_effect=waits) as live:
            c.deploy('chat', self.new, self.commit, self.sha, self.root, self.state, self.work)
            return live.call_args_list

    def test_exact_command_grammar(self):
        self.assertEqual(c.parse('probe'), ('probe', None))
        self.assertEqual(c.parse('rollback-engine'), ('rollback', 'engine'))
        self.assertEqual(c.parse('deploy-chat ' + self.new + ' ' + self.commit + ' ' + self.sha)[1], 'chat')
        for bad in ['deploy-chat; id', 'deploy-other 0.1.1 ' + self.commit + ' ' + self.sha, 'restart-chat\nwhoami', 'deploy-chat 0.6.26.16 https://evil ' + self.sha, 'bash']:
            with self.assertRaises(RuntimeError): c.parse(bad)

    def test_migration_and_dependencies_refused_before_any_change(self):
        for name in ('requirements.txt', 'schema.sql', 'upgrade-0.6.1.sql', 'upgrade-0.6.2.sql', 'chat_migrations.py'):
            with self.subTest(name=name):
                payload = dict(self.payload, **{name: b'# edited'})
                manifest, archive = self.package(payload)
                with tempfile.TemporaryDirectory(dir=self.work) as stage:
                    names = c.unpack('chat', archive, manifest, Path(stage))
                    with self.assertRaisesRegex(RuntimeError, 'schématu/závislostí'): c.plan_changes('chat', self.root, Path(stage), names)
                self.assertEqual({str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}, self.previous)
        self.assertFalse((self.state / 'current.json').exists())

    def test_failed_public_check_rolls_back_old_files_and_removes_new(self):
        with self.assertRaisesRegex(RuntimeError, 'předchozí verze obnovena'):
            self.run_deploy(waits=[RuntimeError('HTTP 403 CSS'), self.old])
        self.assertEqual({str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob('*') if p.is_file() and p.name != 'restart.txt'}, self.previous)
        self.assertEqual((self.root / '.env').stat().st_mode & 0o777, 0o600)
        backup, journal = c.current_backup(self.state)
        self.assertEqual(journal['state'], 'rolled_back')
        self.assertTrue((backup / 'files/app.py').is_file())

    def test_success_and_independent_manual_rollback(self):
        self.run_deploy(waits=[self.new])
        self.assertEqual((self.root / 'static/account.css').stat().st_mode & 0o777, 0o644)
        self.assertEqual((self.root / 'static/fresh-chat-ui').stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.root / 'app.py').read_bytes(), self.payload['app.py'])
        backup, journal = c.current_backup(self.state)
        self.assertEqual(journal['state'], 'verified_public')
        with patch.object(c, 'wait_live', return_value=self.old): c.restore('chat', self.root, backup, journal, self.work)
        self.assertEqual((self.root / 'app.py').read_bytes(), self.previous['app.py'])
        self.assertFalse((self.root / 'static/fresh-chat-ui/entry-0.6.26.16.js').exists())
        self.assertEqual(c.current_backup(self.state)[1]['state'], 'rolled_back')

    def test_failed_recovery_is_pending_and_retryable(self):
        with self.assertRaisesRegex(RuntimeError, 'old unavailable'):
            self.run_deploy(waits=[RuntimeError('HTTP 403'), RuntimeError('old unavailable')])
        backup, journal = c.current_backup(self.state)
        self.assertEqual(journal['state'], 'pending')
        with patch.object(c, 'wait_live', return_value=self.old): c.restore('chat', self.root, backup, journal, self.work)
        self.assertEqual(c.current_backup(self.state)[1]['state'], 'rolled_back')

    def test_corrupt_backup_stops_rollback_without_changes(self):
        self.run_deploy(waits=[self.new])
        backup, journal = c.current_backup(self.state)
        (backup / 'files/app.py').write_bytes(b'corrupt')
        with self.assertRaisesRegex(RuntimeError, 'poškozená'): c.restore('chat', self.root, backup, journal, self.work)
        self.assertEqual((self.root / 'app.py').read_bytes(), self.payload['app.py'])

    def test_paths_and_symlink(self):
        for name in ('.env', '.htaccess', 'tmp/restart.txt', 'static/../.env', '/static/x', 'static/.hidden'):
            self.assertFalse(c.permitted('chat', name))
        link = self.root / 'static/link.css'
        link.symlink_to(self.root / '.env')
        with self.assertRaises(RuntimeError): c.safe_path(self.root, 'static/link.css')
        manifest, archive = self.package(dict(self.payload, **{'../.env': b'bad'}))
        stage = self.work / 'stage'; stage.mkdir()
        with self.assertRaisesRegex(RuntimeError, 'Nepovolená položka'): c.unpack('chat', archive, manifest, stage)
        self.assertEqual(list(stage.iterdir()), [])

    def test_engine_uses_same_rollback_and_rejects_schema_change(self):
        root=self.home/'engine';root.mkdir()
        stage=self.home/'engine-stage';stage.mkdir()
        names=['requirements.txt','app/models.py','app/cost_models.py','app/schema_upgrade.py','fresh-ai-engine-schema.sql','app/engine.py','app/static/customer-ux.css']
        for name in names:
            for parent in (root,stage):
                path=parent/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'old')
        (stage/'app/engine.py').write_bytes(b'new')
        (stage/'app/static/customer-ux.css').write_bytes(b'new style')
        changes=c.plan_changes('engine',root,stage,names)
        self.assertEqual({r['name'] for r in changes},{'app/engine.py','app/static/customer-ux.css'})
        (stage/'app/models.py').write_bytes(b'changed db model')
        with self.assertRaisesRegex(RuntimeError,'schématu/závislostí'): c.plan_changes('engine',root,stage,names)

    def test_inventory_and_karel_grammar_are_fixed(self):
        self.assertEqual(c.parse('inventory'), ('inventory', None))
        self.assertEqual(c.parse('probe-karel'), ('probe', 'karel'))
        self.assertEqual(c.parse('deploy-karel 2.0.61 ' + self.commit + ' ' + self.sha)[1], 'karel')
        for app in ('ema', 'linda', 'boban', 'eda', 'viki', 'wordpress'):
            with self.assertRaises(RuntimeError): c.parse('restart-' + app)
            with self.assertRaises(RuntimeError): c.parse('deploy-' + app + ' 2.0.61 ' + self.commit + ' ' + self.sha)
        out = io.StringIO()
        with contextlib.redirect_stdout(out): c.inventory(self.home)
        entries = self.events(out)
        self.assertEqual({e['app'] for e in entries}, set(c.INVENTORY))
        self.assertEqual({e['app'] for e in entries if e['deployment_enabled']}, set(c.APPS))

    def test_karel_package_protection_and_rollback(self):
        root = self.home/'karel'; root.mkdir()
        version = '2.0.61'; old = '2.0.59'
        payload = {name: b'unchanged' for name in c.KAREL_REQUIRED}
        payload.update({'app/main.py': b'new', 'app/static/workspace.css': b'new css', 'app/static/karel-kanban.js': b'new js'})
        for name, data in payload.items():
            if name == 'app/static/karel-kanban.js': continue
            path = root/name; path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'old' if name in ('app/main.py', 'app/static/workspace.css') else data)
        (root/'.env').write_text('KEEP ME')
        (root/'storage').mkdir(); (root/'storage/data.db').write_bytes(b'database')
        archive = self.work/'karel.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            for name, data in payload.items(): z.writestr(name, data)
        manifest = {'version': version, 'files': list(payload), 'file_sha256': {name: hashlib.sha256(data).hexdigest() for name,data in payload.items()}}
        for name in ('.env', '.htaccess', 'app/storage/a.db', 'scripts/../.env', 'app/config.json', 'app/.git/x', 'storage/file.py', 'tmp/restart.txt'):
            self.assertFalse(c.permitted('karel', name), name)
        with patch.object(c, 'verified_manifest', return_value=(manifest, archive)), patch.object(c, 'verify_live', return_value=old), patch.object(c, 'check_syntax'), patch.object(c, 'wait_live', side_effect=[RuntimeError('failed'), old]):
            with self.assertRaisesRegex(RuntimeError, 'předchozí verze obnovena'):
                c.deploy('karel', version, self.commit, self.sha, root, self.state, self.work)
        self.assertEqual((root/'app/main.py').read_bytes(), b'old')
        self.assertFalse((root/'app/static/karel-kanban.js').exists())
        self.assertEqual((root/'.env').read_text(), 'KEEP ME')
        self.assertEqual((root/'storage/data.db').read_bytes(), b'database')
        stage = self.work/'stage'
        (stage/'app/bootstrap.py').write_bytes(b'changed migration behavior')
        with self.assertRaisesRegex(RuntimeError, 'schématu/závislostí'): c.plan_changes('karel', root, stage, list(payload))
        manifest['file_sha256']['app/main.py'] = '0'*64
        second = self.work/'second'; second.mkdir()
        with self.assertRaisesRegex(RuntimeError, 'Vnitřní SHA nesouhlasí'): c.unpack('karel', archive, manifest, second)

    def test_karel_live_checks_exact_paths_version_and_assets(self):
        root = self.home/'karel-live'; root.mkdir()
        version = '2.0.61'
        for name, mime in c.asset_paths('karel', version):
            path = root/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(name.encode())
        health = dict(service='karel', ok=True, status='ready', version=version)
        urls = []
        def curl(url, dest, limit):
            urls.append(url)
            if url.endswith('/login'):
                dest.write_text('<html>Karel<input type="password"></html>'); return 'text/html'
            for name, mime in c.asset_paths('karel', version):
                if url.endswith('/'+name[4:]+'?v='+version):
                    dest.write_bytes(name.encode()); return mime
            raise AssertionError(url)
        with patch.object(c, 'fetch_json', return_value=health) as get, patch.object(c, 'curl', side_effect=curl):
            self.assertEqual(c.verify_live('karel', root, self.work, version), version)
        get.assert_called_once_with('https://ai-coder.freshcrackers.cz/healthz', self.work)
        self.assertIn('https://ai-coder.freshcrackers.cz/login', urls)
        health['status']='unavailable'
        with patch.object(c, 'fetch_json', return_value=health):
            with self.assertRaises(c.AcceptanceError) as err: c.verify_live('karel', root, self.work, version)
        self.assertEqual(err.exception.code, 'not_ready')

    def test_wrong_ancestry_stops_before_download(self):
        with patch.object(c, 'fetch_json', return_value={'status': 'diverged', 'merge_base_commit': {'sha': self.commit}}), patch.object(c, 'curl') as download:
            with self.assertRaisesRegex(RuntimeError, 'předkem'): c.verified_manifest('chat', self.new, self.commit, self.sha, self.work)
            download.assert_not_called()

    def test_publish_requires_successful_main_ci_and_exact_manifest(self):
        source = 'c' * 40
        replies = [{'status':'ahead', 'merge_base_commit': {'sha':self.commit}},
                   {'sha':self.commit, 'parents':[{'sha':source}], 'author':{'login':'github-actions[bot]'}},
                   {'workflow_runs':[{'name':'Assistant UI preview','head_sha':source,'head_branch':'main','event':'push','conclusion':'success'}]},
                   {'version':self.new,'archive':'fresh-chat.zip','sha256':'d'*64}]
        with patch.object(c, 'fetch_json', side_effect=replies), patch.object(c, 'curl') as download:
            with self.assertRaisesRegex(RuntimeError, 'Manifest'): c.verified_manifest('chat', self.new, self.commit,self.sha,self.work)
            download.assert_not_called()
        replies[2]={'workflow_runs':[]}
        with patch.object(c,'fetch_json',side_effect=replies[:3]),patch.object(c,'curl') as download:
            with self.assertRaisesRegex(RuntimeError,'úspěšný'): c.verified_manifest('chat',self.new,self.commit,self.sha,self.work)
            download.assert_not_called()


    def events(self, stream):
        return [json.loads(line[len('FRESH_EXON_EVENT '):]) for line in stream.getvalue().splitlines()
                if line.startswith('FRESH_EXON_EVENT ')]

    def test_http_error_is_classified_without_body_or_url(self):
        output = subprocess.CompletedProcess(['curl'], 22, stdout=b'403\ntext/html\n')
        with patch.object(c.subprocess, 'run', return_value=output):
            with self.assertRaises(c.AcceptanceError) as raised:
                c.live_read('asset', '/static/test.css', lambda: c.curl('https://fixed.example/static/test.css?secret=hidden', self.work / 'response', 1000))
        self.assertEqual(c.failure(raised.exception), dict(code='http_status', stage='asset', path='/static/test.css', http_status=403, curl_exit=22))
        self.assertNotIn('secret', str(c.failure(raised.exception)))

    def test_acceptance_distinguishes_stale_version_and_bad_hash(self):
        health = dict(service='fresh-ai-chat', ok=True, version=self.old)
        with patch.object(c, 'fetch_json', return_value=health):
            with self.assertRaises(c.AcceptanceError) as raised:
                c.verify_live('chat', self.root, self.work, self.new)
        self.assertEqual(c.failure(raised.exception), dict(code='version_mismatch', stage='health', path='/health', expected_version=self.new, observed_version=self.old))
        health['version'] = self.new
        def cached_asset(url, dest, limit):
            dest.write_bytes(b'wrong public cache')
            return 'text/css'
        with patch.object(c, 'fetch_json', return_value=health), patch.object(c, 'curl', side_effect=cached_asset):
            with self.assertRaises(c.AcceptanceError) as raised:
                c.verify_live('chat', self.root, self.work, self.new)
        self.assertEqual(c.failure(raised.exception), dict(code='asset_hash_mismatch', stage='asset', path='/static/account.css'))

    def test_attempt_events_are_versioned_and_safe(self):
        out = io.StringIO()
        err = c.AcceptanceError('not_ready', stage='ready', path='/ready')
        with contextlib.redirect_stdout(out), patch.object(c, 'verify_live', side_effect=[err, RuntimeError('TOKEN=secret'), self.new]), patch.object(c.time, 'sleep'):
            self.assertEqual(c.wait_live('chat', self.root, self.work, self.new), self.new)
        events = self.events(out)
        self.assertEqual([x['passed'] for x in events], [False, False, True])
        self.assertEqual([x['attempt'] for x in events], [1, 2, 3])
        self.assertEqual(events[0]['error']['code'], 'not_ready')
        self.assertEqual(events[1]['error']['code'], 'unclassified_error')
        self.assertEqual(events[2]['observed_version'], self.new)
        self.assertTrue(all(x['schema'] == 1 and x['controller'] == '2.2.0' for x in events))
        self.assertNotIn('TOKEN', out.getvalue())

    def test_structured_outcome_distinguishes_rollback_and_unavailable(self):
        out = io.StringIO()
        err = c.AcceptanceError('asset_mime_mismatch', stage='asset', path='/static/account.css')
        with contextlib.redirect_stdout(out), self.assertRaisesRegex(RuntimeError, 'předchozí verze obnovena'):
            self.run_deploy(waits=[err, self.old])
        result = [x for x in self.events(out) if x['event'] == 'result'][-1]
        self.assertEqual(result['status'], 'rolled_back')
        self.assertEqual(result['requested_version'], self.new)
        self.assertEqual(result['observed_version'], self.old)
        self.assertEqual(result['error']['code'], 'asset_mime_mismatch')
        self.assertFalse(result['authenticated_test'])
        out = io.StringIO()
        with tempfile.TemporaryDirectory(dir=self.home) as next_work:
            self.work = Path(next_work)
            with contextlib.redirect_stdout(out), self.assertRaisesRegex(RuntimeError, 'old unavailable'):
                self.run_deploy(waits=[err, RuntimeError('old unavailable')])
        result = [x for x in self.events(out) if x['event'] == 'result'][-1]
        self.assertEqual(result['status'], 'recovery_required')
        self.assertNotIn('observed_version', result)
        self.assertEqual(c.current_backup(self.state)[1]['state'], 'pending')


if __name__ == '__main__': unittest.main()
