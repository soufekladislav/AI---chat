"""Protect generated frontend and pinned voice files from Windows CRLF conversion."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATHS = ('static/fresh-chat-ui/', 'frontend/src/library/fresh-voice/')


class FrontendCheckoutTests(unittest.TestCase):
    def test_published_runtime_is_not_excluded_by_gitignore(self):
        tracked = subprocess.check_output(
            ['git', 'ls-files', '-z', '--', 'static/fresh-chat-ui/'], cwd=ROOT
        )
        self.assertTrue(tracked, 'Published runtime is not tracked')
        result = subprocess.run(
            ['git', 'check-ignore', '--no-index', '-z', '--stdin'],
            input=tracked, cwd=ROOT, capture_output=True,
        )
        self.assertEqual(result.returncode, 1, result.stdout.decode(errors='replace') or result.stderr.decode(errors='replace'))
        self.assertEqual(result.stdout, b'')

    def test_autocrlf_preserves_exact_git_blobs(self):
        tracked = subprocess.check_output(
            ['git', 'ls-files', '--stage', '-z', '--', *PATHS], cwd=ROOT
        ).split(b'\0')
        files = {}
        for record in filter(None, tracked):
            info, path = record.split(b'\t', 1)
            mode, digest, stage = info.split()
            self.assertEqual(stage, b'0')
            self.assertEqual(mode, b'100644')
            files[path] = digest.decode()
        for prefix in PATHS:
            self.assertTrue(any(p.startswith(prefix.encode()) for p in files), prefix)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(
                ['git', '-c', 'core.autocrlf=true', 'checkout-index',
                 '--prefix=' + tmp + '/', '-z', '--stdin'],
                input=b'\0'.join(files) + b'\0', cwd=ROOT, check=True,
            )
            for path, digest in files.items():
                data = (Path(tmp) / path.decode()).read_bytes()
                blob = hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()
                self.assertEqual(blob, digest, path.decode())
