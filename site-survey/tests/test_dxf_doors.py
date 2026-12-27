import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))
from dxf_doors import inspect_doors
from synthetic_doors import generate


@unittest.skipUnless(importlib.util.find_spec("ezdxf"), "optional ezdxf not installed")
class DoorGeometryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path, spec = generate(self.root / "metric")
        self.selection = json.loads(spec.read_text(encoding="utf-8"))

    def test_synthetic_block_and_plan_transforms(self):
        report = inspect_doors(self.path, self.selection)
        door = report["doors"][0]
        self.assertEqual(report["units"]["unit"], "mm")
        self.assertEqual(report["units"]["source"], "$INSUNITS")
        self.assertEqual(door["provenance"], "candidate")
        self.assertAlmostEqual(door["drawn_span_m"], 3.2)
        for actual, expected in zip(door["endpoints_plan_m"], ((8, 21), (4.8, 21))):
            for a, e in zip(actual, expected):
                self.assertAlmostEqual(a, e)
        self.assertIsNone(door["height_m"])
        self.assertIsNone(door["automation"])
        self.assertFalse(door["clearance_verified"])

    def test_unitless_requires_explicit_override(self):
        path, spec = generate(self.root / "unitless", unitless=True)
        selection = json.loads(spec.read_text(encoding="utf-8"))
        self.assertAlmostEqual(inspect_doors(path, selection)["doors"][0]["drawn_span_m"], 3.2)
        self.assertEqual(inspect_doors(path, selection)["units"]["source"], "explicit_override")
        del selection["unit_override"]
        with self.assertRaisesRegex(ValueError, "explicit unit_override"):
            inspect_doors(path, selection)

    def test_conflicting_known_units_rejected(self):
        self.selection["unit_override"] = "m"
        with self.assertRaisesRegex(ValueError, "contradicts"):
            inspect_doors(self.path, self.selection)

    def test_block_handles_not_accepted_without_explicit_insert(self):
        del self.selection["doors"][0]["insert_handle"]
        with self.assertRaisesRegex(ValueError, "modelspace LINE"):
            inspect_doors(self.path, self.selection)

    def test_duplication_rejected(self):
        dupe = copy.deepcopy(self.selection["doors"][0])
        dupe["id"] = "other"
        self.selection["doors"].append(dupe)
        with self.assertRaisesRegex(ValueError, "cannot be used twice"):
            inspect_doors(self.path, self.selection)

    def test_direct_modelspace_line_nonmetric_drawing(self):
        import ezdxf
        doc = ezdxf.new()
        doc.units = 2  # feet
        line = doc.modelspace().add_line((1, 1, 0), (11, 1, 0))
        path = self.root / "feet.dxf"
        doc.saveas(path)
        selection = {"doors": [{"id": "span", "line_handle": line.dxf.handle}],
                     "transform": {"rotation_degrees": 0, "translation_m": [0, 0]}}
        self.assertAlmostEqual(inspect_doors(path, selection)["doors"][0]["drawn_span_m"], 3.048)
        self.assertIsNone(inspect_doors(path, selection)["doors"][0]["insert"])

    def test_nonplanar_line_rejected(self):
        import ezdxf
        doc = ezdxf.new()
        doc.units = 6
        line = doc.modelspace().add_line((0, 0, 0), (3.2, 0, 0.1))
        path = self.root / "nonplanar.dxf"
        doc.saveas(path)
        selection = {"doors": [{"id": "span", "line_handle": line.dxf.handle}],
                     "transform": {"rotation_degrees": 0, "translation_m": [0, 0]}}
        with self.assertRaisesRegex(ValueError, "not horizontal"):
            inspect_doors(path, selection)


if __name__ == "__main__":
    unittest.main()
