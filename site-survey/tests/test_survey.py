import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("survey", ROOT / "survey.py")
survey = importlib.util.module_from_spec(spec)
spec.loader.exec_module(survey)

class SurveyTests(unittest.TestCase):
    def setUp(self):
        self.data = survey.loads(ROOT / "examples" / "demo.json")
    def test_validate(self):
        self.assertEqual(survey.validate(self.data), self.data)
    def test_invalid_point(self):
        self.data["routes"][0]["steps"][1]["x"] = -1
        with self.assertRaises(ValueError): survey.validate(self.data)
    def test_unknown_provenance(self):
        self.data["objects"][0]["provenance"] = "magic"
        with self.assertRaises(ValueError): survey.validate(self.data)
    def test_release_flag(self):
        self.data["routes"][0]["steps"][2]["requires_release"] = "yes"
        with self.assertRaises(ValueError): survey.validate(self.data)
    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)/"input.json"; out = Path(d)/"review.html"
            self.data["name"] = "</script><script>alert(1)</script>"
            src.write_text(json.dumps(self.data), encoding="utf-8")
            survey.build(src, out)
            html = out.read_text(encoding="utf-8")
            self.assertNotIn("/*__LAYOUT__*/", html)
            self.assertNotIn(self.data["name"], html)
            self.assertIn("aria-live", html)
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"photo.jpg").write_bytes(b"abc")
            (root/"ignore.txt").write_text("private", encoding="utf-8")
            result = survey.inventory(root, root/"manifest.json")
            self.assertEqual(result["media_count"], 1)
            self.assertEqual(result["files"][0]["sha256"], "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
if __name__ == "__main__":
    unittest.main()
