import hashlib,json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/"frontend/src/library/fresh-voice/v1"
class FreshVoiceSourceTests(unittest.TestCase):
    def test_pinned_canonical_assets(self):
        pin=json.loads((ROOT/"source.json").read_text())
        self.assertEqual(pin["repository"],"soufekladislav/Karel")
        self.assertEqual(pin["commit"],"95b5dd685c43a12ed782738c42f458d311cf9fa9")
        for name,expected in pin["git_blob_sha1"].items():
            data=(ROOT/name).read_bytes()
            self.assertEqual(hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest(),expected,name)
