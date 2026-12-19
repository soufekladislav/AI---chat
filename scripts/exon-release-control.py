#!/usr/bin/env python3
"""EXON controller v2.2. Code-only releases, independent of application code.
Runs as the existing restricted hosting account, never as root. Stdlib only.
"""
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlencode

CONTROLLER_VERSION = '2.2.0'
EVENT_SCHEMA = 1


class AcceptanceError(RuntimeError):
    """Only controlled diagnostic fields; never include HTTP bodies or exception text."""

    def __init__(self, code, **details):
        super().__init__('Přejímka: ' + code)
        self.code = code
        self.details = details


def event(kind, **fields):
    print('FRESH_EXON_EVENT ' + json.dumps(dict(schema=EVENT_SCHEMA, controller=CONTROLLER_VERSION,
          event=kind, **fields), ensure_ascii=True, sort_keys=True), flush=True)


def failure(exc):
    if isinstance(exc, AcceptanceError):
        return dict(code=exc.code, **exc.details)
    # Unexpected exception strings may contain secrets, filesystem paths or content.
    return dict(code='unclassified_error', exception_type=type(exc).__name__)


MAX_ARCHIVE = 100 * 1024 * 1024
MAX_UNPACKED = 180 * 1024 * 1024
APPS = {
    'chat': dict(domain='chat.freshcrackers.cz', repo='AI---chat', archive='fresh-chat.zip',
                 service='fresh-ai-chat', health='/health', workflow='Assistant UI preview'),
    'engine': dict(domain='aiengine.freshcrackers.cz', repo='AI-engine', archive='fresh-ai-engine.zip',
                   service='fresh-ai-engine', health='/v1/health', workflow='Central search regression'),
    'karel': dict(domain='ai-coder.freshcrackers.cz', repo='Karel', archive='karel.zip',
                  service='karel', health='/healthz', workflow='Karel sanity and connector tests'),
}
# Inventory aligns with the Engine's existing fixed internal application catalog.
# Inventory-only entries are never valid write targets. No filesystem discovery.
INVENTORY = {**{k: (v['domain'], v['repo'], 'python') for k, v in APPS.items()},
    'ema': ('hub.freshcrackers.cz', 'Ema', 'python'),
    'linda': ('socialmedia.freshcrackers.cz', 'Linda', 'python'),
    'boban': ('webbooster.freshcrackers.cz', 'Boban', 'python'),
    'eda': ('finance.freshcrackers.cz', 'Eda', 'python'),
    'viki': ('e-commerce.freshcrackers.cz', 'Viki', 'php'),
}
TARGETS = '|'.join(APPS)
KAREL_REQUIRED = {'app/main.py', 'app/models.py', 'app/database.py', 'app/bootstrap.py',
                  'app/config.py', 'scripts/schema_migration.py', 'requirements.txt',
                  'passenger_wsgi.py', 'startup.py'}
KAREL_PROTECTED = KAREL_REQUIRED - {'app/main.py'}
KAREL_SUFFIXES = {'.py','.html','.css','.js','.mjs','.mts','.json','.md','.txt','.svg','.png',
                  '.jpg','.jpeg','.webp','.ico','.woff','.woff2','.ttf','.sql','.webmanifest'}
KAREL_DENIED = {'storage','uploads','outputs','workspaces','logs','backup','backups','__pycache__',
                'venv','node_modules','tmp','download'}
VERSION = re.compile(r'\d{1,4}(?:\.\d{1,4}){2,3}\Z')
COMMIT = re.compile(r'[0-9a-f]{40}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def parse(command):
    # No shell interpolation, arbitrary paths/URLs, options or commands.
    if command in ('probe', 'inventory'):
        return (command, None)
    m = re.fullmatch(r'(probe|restart|rollback)-(' + TARGETS + r')', command)
    if m:
        return m.groups()
    m = re.fullmatch(r'(deploy|check)-(' + TARGETS + r') (\d{1,4}(?:\.\d{1,4}){2,3}) ([0-9a-f]{40}) ([0-9a-f]{64})', command)
    if m:
        return m.groups()
    raise RuntimeError('Nepovolený provozní příkaz.')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def curl(url, dest, limit, timeout=20):
    # Never follow redirects or accept another protocol. No user-controlled URLs.
    proc = subprocess.run(['curl', '--proto', '=https', '--connect-timeout', '10',
                           '--max-time', str(timeout), '--max-filesize', str(limit),
                           '-fsS', '-H', 'User-Agent: Fresh-EXON-Release-Control/' + CONTROLLER_VERSION,
                           '-H', 'Cache-Control: no-cache', '-w', '%{http_code}\n%{content_type}',
                           '-o', str(dest), url], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    lines = proc.stdout.decode('utf-8', 'replace').splitlines()
    status = int(lines[0]) if lines and re.fullmatch(r'[0-9]{3}', lines[0]) else None
    if status not in (None, 0, 200):
        raise AcceptanceError('http_status', http_status=status, curl_exit=proc.returncode)
    if proc.returncode != 0 or not dest.is_file() or dest.stat().st_size > limit:
        raise AcceptanceError('https_transfer', http_status=status, curl_exit=proc.returncode)
    if status != 200:
        raise AcceptanceError('http_status', http_status=status, curl_exit=proc.returncode)
    return lines[1].lower() if len(lines) > 1 else ''


def fetch_json(url, work):
    p = work / 'response.json'
    curl(url, p, 4 * 1024 * 1024)
    data = json.loads(p.read_text(encoding='utf-8'))
    require(isinstance(data, dict), 'Neplatný JSON.')
    return data


def verified_manifest(app, version, commit, sha, work):
    a = APPS[app]
    require(VERSION.fullmatch(version) and COMMIT.fullmatch(commit) and SHA.fullmatch(sha), 'Neplatná identita release.')
    api = 'https://api.github.com/repos/soufekladislav/' + a['repo']
    # Publication must be on main, not a fork or a caller-selected branch.
    comparison = fetch_json(api + '/compare/' + commit + '...main', work)
    require(comparison.get('status') in ('ahead', 'identical') and comparison.get('merge_base_commit', {}).get('sha') == commit,
            'Publikační commit není předkem hlavní větve.')
    published = fetch_json(api + '/commits/' + commit, work)
    parents = published.get('parents', [])
    require(published.get('sha') == commit and len(parents) == 1 and (published.get('author') or {}).get('login') == 'github-actions[bot]',
            'Commit není jednorodičovská CI publikace.')
    source = parents[0]['sha']
    require(COMMIT.fullmatch(source), 'Neplatný zdrojový commit.')
    runs = fetch_json(api + '/actions/runs?' + urlencode({'head_sha': source, 'event': 'push', 'status': 'success', 'per_page': 50}), work)
    require(any(r.get('name') == a['workflow'] and r.get('head_sha') == source and r.get('head_branch') == 'main'
                and r.get('event') == 'push' and r.get('conclusion') == 'success' for r in runs.get('workflow_runs', [])),
            'Zdrojový commit nemá úspěšný publikační workflow na main.')
    raw = 'https://raw.githubusercontent.com/soufekladislav/' + a['repo'] + '/' + commit + '/download/'
    manifest = fetch_json(raw + 'manifest.json', work)
    require(manifest.get('version') == version and manifest.get('archive') == a['archive'] and manifest.get('sha256') == sha,
            'Manifest neodpovídá schválenému release.')
    if app in ('engine', 'karel'):
        require(manifest.get('source_commit') == source, 'Manifest neodpovídá zdrojovému commitu.')
    if app == 'karel':
        require(manifest.get('kind') == 'source-overlay', 'Neplatný typ balíčku Karla.')
    archive = work / 'release.zip'
    curl(raw + a['archive'], archive, MAX_ARCHIVE, timeout=180)
    require(digest(archive) == sha, 'SHA-256 balíčku nesouhlasí.')
    return manifest, archive


def permitted(app, name):
    p = PurePosixPath(name)
    if p.is_absolute() or str(p) != name or '\\' in name or '..' in p.parts or not p.parts:
        return False
    if name == '.env.example':
        return app in ('chat', 'engine')
    if any(part.startswith('.') for part in p.parts):
        return False
    if app == 'chat':
        return (name in ('app.py', 'personality.py', 'passenger_wsgi.py', 'deploy.py', 'deploy_check.py', 'credit_rollout.py',
                         'news_default_sources.py', 'karel_feedback.py', 'schema.sql', 'requirements.txt', 'README.md', 'release-manifest.json',
                         'frontend/THIRD_PARTY_NOTICES.md', 'download/fresh-advisor/fresh-advisor.zip', 'download/fresh-advisor/update.json')
                or bool(re.fullmatch(r'(?:chat_[a-z0-9_]+\.py|upgrade-[0-9.]+\.sql)', name))
                or (len(p.parts) > 1 and p.parts[0] in ('static', 'templates', 'docs')))
    if app == 'karel':
        if any(part in KAREL_DENIED for part in p.parts) or p.name.lower() in {'secrets.json','credentials.json','auth_state.json','config.json'}:
            return False
        return (name in {'startup.py','passenger_wsgi.py','requirements.txt','README.md'}
                or (len(p.parts) > 1 and p.parts[0] in ('app','scripts','docs') and p.suffix.lower() in KAREL_SUFFIXES))
    if app != 'engine':
        return False
    return (name in ('flask_app.py', 'requirements.txt', 'fresh-ai-engine-schema.sql', 'developer_api.md', 'fresh-account-integration.md',
                     'fresh-key-project-linking-api.md', 'ops-collect.example.json')
            or bool(re.fullmatch(r'docs-[A-Za-z0-9_.-]+\.md', name))
            or (len(p.parts) > 1 and p.parts[0] == 'app' and (p.suffix in ('.py', '.html', '.css', '.js', '.sql', '.json', '.png', '.svg', '.woff2', '.md')))
            or bool(re.fullmatch(r'scripts/[A-Za-z0-9_-]+\.py', name)))


def protected(app, name):
    # Automatic lane never changes schema, migration implementation,
    # dependencies, startup adapter, or explicitly model-mapping modules.
    basename = PurePosixPath(name).name
    return (app == 'karel' and (name in KAREL_PROTECTED or any(word in basename.lower() for word in ('migration','schema')))) or (basename.endswith('.sql') or basename in ('requirements.txt', 'chat_migrations.py', 'passenger_wsgi.py',
            'models.py', 'cost_models.py', 'schema_upgrade.py', 'db.py'))


def safe_path(root, name):
    require(not root.is_symlink() and root.is_dir(), 'Neplatný kořen aplikace/zálohy.')
    p = root.joinpath(*PurePosixPath(name).parts)
    require(root in p.resolve().parents and not p.is_symlink() and all(not x.is_symlink() for x in p.parents if root in x.parents), 'Symlink nebo cesta mimo kořen.')
    return p


def unpack(app, archive, manifest, stage):
    with zipfile.ZipFile(str(archive)) as z:
        infos = z.infolist()
        require(0 < len(infos) <= 1500 and sum(i.file_size for i in infos) <= MAX_UNPACKED, 'Balíček překročil limity.')
        names = [i.filename for i in infos]
        require(len(names) == len(set(names)), 'Duplicitní cesta v ZIP.')
        for i in infos:
            kind = stat.S_IFMT(i.external_attr >> 16)
            require(permitted(app, i.filename) and not i.filename.endswith('/') and kind in (0, stat.S_IFREG), 'Nepovolená položka ZIP.')
        if app == 'chat':
            inner = json.loads(z.read('release-manifest.json').decode('utf-8'))
            files = inner['files']
            require(inner.get('version') == manifest['version'] and isinstance(files, dict) and set(names) == set(files) | {'release-manifest.json'}, 'Vnitřní manifest nesouhlasí.')
        elif app == 'karel':
            files = manifest.get('file_sha256')
            require(isinstance(files, dict) and isinstance(manifest.get('files'), list)
                    and set(names) == set(files) == set(manifest['files']) and len(names) == len(manifest['files'])
                    and all(isinstance(h, str) and SHA.fullmatch(h) for h in files.values()),
                    'Karel seznam souborů nebo SHA nesouhlasí.')
        else:
            files = None
            require(set(names) == set(manifest['files']), 'Engine seznam souborů nesouhlasí.')
        for i in infos:
            p = stage / i.filename
            p.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, p.open('xb') as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            if files is not None and (app != 'chat' or i.filename != 'release-manifest.json'):
                require(digest(p) == files[i.filename], 'Vnitřní SHA nesouhlasí: ' + i.filename)
    return names


def check_syntax(app, root, stage, names):
    # Use the real Passenger venv interpreter, not the host's older system Python.
    raw = (root / '.htaccess').read_text(encoding='utf-8')
    match = re.search(r'^\s*PassengerPython\s+"?([^"\s]+)"?\s*$', raw, re.M)
    require(match is not None, 'Chybí PassengerPython.')
    configured = Path(match.group(1))
    expected = Path.home().resolve() / 'virtualenv' / APPS[app]['domain'] / '3.11' / 'bin'
    require(configured.parent.resolve() == expected.resolve(), 'PassengerPython neodpovídá povolenému virtualenv.')
    for exe in (configured, expected / 'python3.11_bin', expected / 'python3.11', expected / 'python'):
        if not os.access(str(exe), os.X_OK):
            continue
        check = subprocess.run([str(exe), '-I', '-c', 'import sys; assert sys.version_info[:2]==(3,11) and sys.prefix!=sys.base_prefix'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if check.returncode == 0:
            paths = [str(stage / name) for name in names if name.endswith('.py')]
            proc = subprocess.run([str(exe), '-I', '-c', 'import sys; from pathlib import Path; [compile(Path(p).read_bytes(), p, "exec") for p in sys.argv[1:]]'] + paths, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            require(proc.returncode == 0, 'Python 3.11 kontrola syntaxe balíčku selhala.')
            return
    raise RuntimeError('Nelze spustit Python virtualenv 3.11.')


def public(app, name):
    return (name.startswith('static/') or name.startswith('download/fresh-advisor/')) if app == 'chat' else name.startswith('app/static/')


def atomic_copy(src, dst, mode, root, is_public=False):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if is_public:
        for parent in dst.parents:
            if parent == root:
                break
            parent.chmod(0o755)
    fd, temp = tempfile.mkstemp(prefix='.fresh-rollout-', dir=str(dst.parent))
    os.close(fd)
    try:
        shutil.copyfile(str(src), temp)
        os.chmod(temp, mode)
        os.replace(temp, str(dst))
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def atomic_json(path, data):
    fd, temp = tempfile.mkstemp(prefix='.state-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, str(path))
        d = os.open(str(path.parent), os.O_DIRECTORY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def asset_paths(app, version):
    if app == 'chat':
        return [('static/account.css', 'text/css'), ('static/app-navigation.css','text/css'),
                ('static/account-feedback-v11.css','text/css'), ('static/fresh-chat-ui/entry-' + version + '.js', 'javascript'),
                ('static/fresh-chat-ui/style-' + version + '.css', 'text/css'), ('static/brand/fresh-crackers-logo.png','image/png'),
                ('static/pwa.js', 'javascript')]
    if app == 'karel':
        return [('app/static/workspace.css', 'text/css'), ('app/static/karel-kanban.js', 'javascript'),
                ('app/static/karel-fresh-chat.js', 'javascript')]
    return [('app/static/style.css', 'text/css'), ('app/static/customer-ux.css', 'text/css'), ('app/static/support.css', 'text/css')]


def live_read(stage, path, read):
    try:
        return read()
    except AcceptanceError as exc:
        raise AcceptanceError(exc.code, stage=stage, path=path, **exc.details) from None
    except (ValueError, OSError, RuntimeError) as exc:
        raise AcceptanceError('read_failed', stage=stage, path=path,
                              exception_type=type(exc).__name__) from None


def verify_live(app, root, work, expected=None):
    a = APPS[app]
    origin = 'https://' + a['domain']
    health = live_read('health', a['health'], lambda: fetch_json(origin + a['health'], work))
    reported = health.get('version')
    if health.get('service') != a['service'] or health.get('ok') is not True or not isinstance(reported, str):
        raise AcceptanceError('health_unhealthy', stage='health', path=a['health'])
    ver = reported.replace('-cpanel-wsgi', '') if app == 'engine' else reported
    if not VERSION.fullmatch(ver):
        raise AcceptanceError('invalid_version', stage='health', path=a['health'])
    if expected is not None and expected != ver:
        raise AcceptanceError('version_mismatch', stage='health', path=a['health'],
                              expected_version=expected, observed_version=ver)
    if app == 'karel' and health.get('status') != 'ready':
        raise AcceptanceError('not_ready', stage='health', path=a['health'])
    if app == 'chat':
        ready = live_read('ready', '/ready', lambda: fetch_json(origin + '/ready', work))
        if ready.get('ok') is not True or ready.get('version') != ver or ready.get('service') != a['service']:
            raise AcceptanceError('not_ready', stage='ready', path='/ready', expected_version=ver)
    for name, mime in asset_paths(app, ver):
        path = safe_path(root, name)
        urlpath = name[4:] if app in ('engine', 'karel') else name
        p = work / 'asset'
        actual = live_read('asset', '/' + urlpath,
                           lambda: curl(origin + '/' + urlpath + '?v=' + ver, p, 8 * 1024 * 1024))
        if not path.is_file():
            raise AcceptanceError('asset_missing_local', stage='asset', path='/' + urlpath)
        if mime not in actual:
            raise AcceptanceError('asset_mime_mismatch', stage='asset', path='/' + urlpath)
        if digest(p) != digest(path):
            raise AcceptanceError('asset_hash_mismatch', stage='asset', path='/' + urlpath)
    p = work / 'login'
    login = '/login' if app == 'karel' else '/account/login'
    brand = {'chat': 'Fresh Chat', 'engine': 'Fresh AI Engine', 'karel': 'Karel'}[app]
    actual = live_read('login', login, lambda: curl(origin + login, p, 2 * 1024 * 1024))
    html = p.read_text(encoding='utf-8', errors='replace')
    if 'text/html' not in actual or 'password' not in html or brand not in html:
        raise AcceptanceError('login_invalid', stage='login', path=login)
    return ver


def wait_live(app, root, work, version):
    started = time.monotonic()
    for index in range(8):
        try:
            observed = verify_live(app, root, work, version)
            event('acceptance_attempt', app=app, attempt=index + 1, expected_version=version,
                  observed_version=observed, passed=True, elapsed_ms=int((time.monotonic() - started) * 1000))
            return observed
        except (RuntimeError, ValueError, OSError) as exc:
            event('acceptance_attempt', app=app, attempt=index + 1, expected_version=version,
                  passed=False, elapsed_ms=int((time.monotonic() - started) * 1000), error=failure(exc))
            if index == 7:
                raise
            time.sleep(3)


def restart(root):
    marker = safe_path(root, 'tmp/restart.txt')
    marker.parent.mkdir(exist_ok=True)
    marker.touch()


def plan_changes(app, root, stage, names):
    result = []
    # Reject all schema/dependency changes BEFORE any write or restart.
    required = {'requirements.txt', 'chat_migrations.py', 'schema.sql'} if app == 'chat' else {'requirements.txt', 'app/models.py', 'app/cost_models.py', 'app/schema_upgrade.py', 'fresh-ai-engine-schema.sql'}
    if app == 'karel':
        required = KAREL_REQUIRED
    require(required.issubset(names), 'Balíček neobsahuje podklady k ověření kompatibility.')
    if app == 'chat':
        require({p.name for p in root.glob('upgrade-*.sql')}.issubset(names), 'Nový release vynechává historickou migraci.')
    for name in names:
        src = stage / name
        dst = safe_path(root, name)
        exists = dst.exists()
        require(not exists or dst.is_file(), 'Cílová položka není soubor: ' + name)
        old_hash = digest(dst) if exists else None
        new_hash = digest(src)
        if protected(app, name):
            require(old_hash == new_hash, 'Změna schématu/závislostí vyžaduje samostatný servisní postup: ' + name)
            continue
        old_mode = stat.S_IMODE(dst.stat().st_mode) if exists else None
        mode = 0o644 if public(app, name) else (old_mode if exists else 0o600)
        if old_hash != new_hash or old_mode != mode:
            result.append(dict(name=name, old_sha=old_hash, old_mode=old_mode, new_sha=new_hash, mode=mode))
    return result


def restore(app, root, backup, journal, work):
    # Validate ALL backup files before changing anything. No database restoration.
    for row in journal['changes']:
        name = row['name']
        require(permitted(app, name), 'Neplatná položka žurnálu.')
        dst = safe_path(root, name)
        current = digest(dst) if dst.is_file() else None
        require(current in (row['old_sha'], row['new_sha']), 'Cíl změněn mimo nasazení: ' + name)
        if row['old_sha'] is not None:
            old = safe_path(backup / 'files', name)
            require(old.is_file() and digest(old) == row['old_sha'], 'Záloha chybí nebo je poškozená: ' + name)
    journal['state'] = 'pending'
    atomic_json(backup / 'journal.json', journal)
    for row in reversed(journal['changes']):
        name = row['name']
        dst = safe_path(root, name)
        if row['old_sha'] is not None:
            atomic_copy(backup / 'files' / name, dst, row['old_mode'], root, public(app, name))
        elif dst.is_file():
            dst.unlink()
    restart(root)
    wait_live(app, root, work, journal['old'])
    journal['state'] = 'rolled_back'
    atomic_json(backup / 'journal.json', journal)


def current_backup(state):
    pointer = state / 'current.json'
    if not pointer.exists():
        return None, None
    require(not pointer.is_symlink(), 'Neplatný ukazatel zálohy.')
    name = json.loads(pointer.read_text())['backup']
    require(re.fullmatch(r'release-[a-zA-Z0-9_\-]+', name), 'Neplatný ukazatel zálohy.')
    b = safe_path(state, name)
    require(b.is_dir() and not (b / 'journal.json').is_symlink(), 'Chybí záloha.')
    return b, json.loads((b / 'journal.json').read_text())


def prepare(app, version, commit, sha, root, state, work):
    _, last = current_backup(state)
    require(not last or last['state'] != 'pending', 'Nedokončený deploy; nejdřív rollback.')
    old = verify_live(app, root, work)
    require(tuple(map(int, version.split('.'))) > tuple(map(int, old.split('.'))), 'Použij vyšší verzi; pro návrat použij rollback.')
    require(shutil.disk_usage(str(state)).free > 2 * MAX_UNPACKED + 100 * 1024 * 1024, 'Nedostatek místa pro bezpečnou zálohu.')
    manifest, archive = verified_manifest(app, version, commit, sha, work)
    stage = work / 'stage'
    stage.mkdir()
    names = unpack(app, archive, manifest, stage)
    check_syntax(app, root, stage, names)
    changes = plan_changes(app, root, stage, names)
    require(changes, 'Balíček nemá změny.')
    return old, stage, changes


def deploy(app, version, commit, sha, root, state, work):
    old, stage, changes = prepare(app, version, commit, sha, root, state, work)
    backup = Path(tempfile.mkdtemp(prefix='release-', dir=str(state)))
    (backup / 'files').mkdir()
    for row in changes:
        if row['old_sha'] is not None:
            name = row['name']
            path = backup / 'files' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(str(safe_path(root, name)), str(path))
            require(digest(path) == row['old_sha'], 'Záloha nesouhlasí.')
    journal = dict(state='pending', app=app, old=old, new=version, publication=commit, archive_sha=sha, changes=changes)
    atomic_json(backup / 'journal.json', journal)
    atomic_json(state / 'current.json', {'backup': backup.name})
    event('backup_verified', app=app, previous_version=old, requested_version=version,
          publication_sha=commit, archive_sha=sha, changed_files=len(changes))
    print('Záloha ověřena; nasazuji ' + app + ' ' + version + ' z ' + old, flush=True)
    try:
        for row in changes:
            name = row['name']
            dst = safe_path(root, name)
            require((digest(dst) if dst.is_file() else None) == row['old_sha'], 'Cíl změněn souběžně: ' + name)
            atomic_copy(stage / name, dst, row['mode'], root, public(app, name))
        restart(root)
        event('restart_requested', app=app, requested_version=version)
        wait_live(app, root, work, version)
        journal['state'] = 'verified_public'
        atomic_json(backup / 'journal.json', journal)
    except BaseException as exc:
        event('deploy_failed', app=app, requested_version=version, error=failure(exc))
        print('Přejímka selhala; obnovuji předchozí verzi.', flush=True)
        event('rollback_started', app=app, requested_version=old, automatic=True)
        try:
            restore(app, root, backup, journal, work)
        except BaseException as rollback_exc:
            event('result', app=app, operation='deploy', status='recovery_required',
                  requested_version=version, error=failure(rollback_exc), authenticated_test=False)
            raise
        print('ROLLBACK OK: ' + old, flush=True)
        event('result', app=app, operation='deploy', status='rolled_back', requested_version=version,
              observed_version=old, automatic=True, authenticated_test=False, error=failure(exc))
        raise RuntimeError('Nasazení neprošlo; předchozí verze obnovena.')
    event('result', app=app, operation='deploy', status='verified_public', requested_version=version,
          observed_version=version, publication_sha=commit, archive_sha=sha, authenticated_test=False)
    print('DEPLOY PUBLIC OK: ' + app + ' ' + version + '; přihlášený AI dotaz nebyl součástí tohoto testu.', flush=True)


def inventory(home):
    # Only known root presence and runtime marker; no secrets, DB, logs or arbitrary paths.
    for key, (domain, repo, runtime) in INVENTORY.items():
        root = home / domain
        present = root.is_dir() and not root.is_symlink()
        marker = '.htaccess' if runtime == 'python' else 'api.php'
        configured = present and (root / marker).is_file() and not (root / marker).is_symlink()
        event('inventory', app=key, domain=domain, repository=repo, runtime=runtime,
              root_present=present, runtime_marker_present=configured, deployment_enabled=key in APPS)


def main():
    request = parse(os.environ.get('SSH_ORIGINAL_COMMAND', ''))
    event('command_started', operation=request[0], app=request[1])
    home = Path.home().resolve()
    ops = home / '.fresh-ops'
    require(ops.is_dir() and not ops.is_symlink() and stat.S_IMODE(ops.stat().st_mode) == 0o700, 'Provozní adresář musí být neveřejný 0700.')
    lock = ops / 'control.lock'
    require(not lock.is_symlink(), 'Neplatný provozní zámek.')
    with lock.open('a') as fd:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with tempfile.TemporaryDirectory(prefix='control-', dir=str(ops)) as tmp:
            work = Path(tmp)
            if request[0] == 'inventory':
                inventory(home)
                return
            for app in APPS if request == ('probe', None) else [request[1]]:
                root = home / APPS[app]['domain']
                require(root.is_dir() and not root.is_symlink() and (root / '.htaccess').is_file(), 'Neplatný kořen aplikace.')
                state = ops / ('rollout-v2-' + app)
                state.mkdir(exist_ok=True)
                require(not state.is_symlink() and stat.S_IMODE(state.stat().st_mode) == 0o700, 'Neplatný neveřejný adresář záloh.')
                backup, journal = current_backup(state)
                if request[0] == 'probe':
                    ver = verify_live(app, root, work)
                    print(app + ': ' + ver + ' – HTTPS/asset/přihlášení OK; ' + (journal['state'] if journal else 'bez žurnálu'), flush=True)
                    require(not journal or journal['state'] != 'pending', 'Předchozí nasazení není dokončené.')
                    event('result', app=app, operation='probe', status='verified_public', observed_version=ver,
                          journal_state=journal['state'] if journal else 'none', authenticated_test=False)
                elif request[0] == 'restart':
                    require(not journal or journal['state'] != 'pending', 'Nedokončený deploy; použij rollback.')
                    restart(root)
                    event('restart_requested', app=app)
                    ver = wait_live(app, root, work, None)
                    print(app + ': ' + ver + ' – veřejně dostupný.', flush=True)
                    event('result', app=app, operation='restart', status='verified_public', observed_version=ver, authenticated_test=False)
                elif request[0] == 'rollback':
                    require(journal and journal['app'] == app and journal['state'] in ('pending', 'verified_public'), 'Není dostupná záloha k návratu.')
                    event('rollback_started', app=app, requested_version=journal['old'], automatic=False)
                    restore(app, root, backup, journal, work)
                    print('ROLLBACK OK: ' + app + ' ' + journal['old'], flush=True)
                    event('result', app=app, operation='rollback', status='rolled_back',
                          observed_version=journal['old'], automatic=False, authenticated_test=False)
                elif request[0] == 'check':
                    old, _, changes = prepare(app, *request[2:], root, state, work)
                    print('CHECK OK: ' + app + ' ' + old + ' → ' + request[2] + '; ' + str(len(changes)) + ' souborů ke změně; bez publikace.', flush=True)
                    event('result', app=app, operation='check', status='preflight_ok', observed_version=old,
                          requested_version=request[2], publication_sha=request[3], archive_sha=request[4], changed_files=len(changes))
                else:
                    deploy(app, *request[2:], root, state, work)


if __name__ == '__main__':
    os.umask(0o077)
    def interrupted(signum, frame):
        raise RuntimeError('Provozní akce přerušena signálem.')
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, interrupted)
    try:
        main()
    except Exception as exc:
        event('command_failed', error=failure(exc))
        print('CONTROL STOP: ' + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__), file=sys.stderr, flush=True)
        sys.exit(1)
