import hashlib,json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/"frontend/src/library/fresh-voice"
class FreshVoiceSourceTests(unittest.TestCase):
    def test_pinned_canonical_assets(self):
        for version,commit in (("v1","95b5dd685c43a12ed782738c42f458d311cf9fa9"),("v2","f801f65bdbe75f199d280f8cf0b918aa071c8fa6"),("v3","fedd9854fc3e996ebf3eb56e34c7896f7247da90")):
            root=ROOT/version
            pin=json.loads((root/"source.json").read_text())
            self.assertEqual(pin["repository"],"soufekladislav/Karel")
            self.assertEqual(pin["commit"],commit)
            self.assertEqual(set(pin["git_blob_sha1"]),{p.name for p in root.iterdir()}-{"source.json"})
            for name,expected in pin["git_blob_sha1"].items():
                data=(root/name).read_bytes()
                self.assertEqual(hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest(),expected,name)

