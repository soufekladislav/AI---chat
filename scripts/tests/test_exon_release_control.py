"""Offline failure injection for the restricted EXON controller."""
import hashlib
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


if __name__ == '__main__': unittest.main()
