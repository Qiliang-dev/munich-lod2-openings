import json
from pathlib import Path
import tempfile
import unittest
import importlib.util
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from calibration import fit
from dxf_audit import audit

class AdaptersTests(unittest.TestCase):
    def setUp(self):
        self.data={"anchors":[{"id":"a","source":[0,0],"target_m":[10,20]},{"id":"b","source":[1,0],"target_m":[10,22]},{"id":"c","source":[0,1],"target_m":[8,20]}],"holdout":[{"id":"d","source":[2,1],"target_m":[8,24]}]}
    def test_alignment(self):
        r=fit(self.data)
        self.assertAlmostEqual(r["scale_m_per_source_unit"],2)
        self.assertAlmostEqual(r["rotation_degrees"],90)
        self.assertAlmostEqual(r["holdout_metrics"]["rmse_m"],0,places=10)
    def test_residual_not_hidden(self):
        self.data["holdout"][0]["target_m"]=[9,24]
        self.assertAlmostEqual(fit(self.data)["holdout_metrics"]["rmse_m"],1)
    def test_repeated_bay_width_cannot_verify_position(self):
        # Fictional planar bay geometry: bay B is six metres east of bay A.
        # The same observed cloud can be matched to either repeating bay.
        import math
        def candidate(offset):
            return fit({
                "anchors": [
                    {"id": "bay-left", "source": [0, 0], "target_m": [offset, 0]},
                    {"id": "bay-right", "source": [4, 0], "target_m": [offset+4, 0]},
                    {"id": "bay-back", "source": [0, 3], "target_m": [offset, 3]},
                ],
                # The distinct corner is outside the repetitive geometry.
                # Its target is independently known and is NEVER shifted or fit.
                "holdout": [
                    {"id": "unique-corner", "source": [9, 7], "target_m": [9, 7]}
                ],
            })
        correct, wrong = candidate(0), candidate(6)
        for result in (correct, wrong):
            # A separate 2-metre width observation, not used in the fit.
            # Both transforms preserve it; both also have zero fit error.
            width = math.dist([1, 2], [3, 2]) * result["scale_m_per_source_unit"]
            self.assertAlmostEqual(width, 2)
            self.assertAlmostEqual(result["fit_metrics"]["max_m"], 0)
        self.assertAlmostEqual(correct["holdout_metrics"]["max_m"], 0)
        self.assertAlmostEqual(wrong["holdout_metrics"]["max_m"], 6)
        self.assertEqual(wrong["holdout"][0]["target_m"], [9, 7])
        self.assertEqual(wrong["holdout"][0]["predicted_m"], [15, 7])

    def test_no_position_holdout_does_not_report_zero(self):
        self.data.pop("holdout")
        report = fit(self.data)
        self.assertEqual(report["holdout"], [])
        self.assertIsNone(report["holdout_metrics"])

    def test_collinear_rejected(self):
        self.data["anchors"][2]["source"]=[2,0]
        with self.assertRaises(ValueError): fit(self.data)
    @unittest.skipUnless(importlib.util.find_spec("ezdxf"),"optional ezdxf not installed")
    def test_dxf_example(self):
        import ezdxf
        with tempfile.TemporaryDirectory() as d:
            doc=ezdxf.new("R2010"); doc.units=4
            m=doc.modelspace(); m.add_line((0,0),(1,1))
            m.add_text("Example Door",dxfattribs={"insert":(4,5,0)})
            p=Path(d)/"synthetic.dxf"; doc.saveas(p)
            result=audit(p)
            self.assertEqual(result["insunits_code"],4)
            self.assertEqual(result["door_label_candidates"][0]["provenance"],"candidate")
            self.assertEqual(result["door_label_candidates"][0]["insertion_dxf"],[4,5,0])
if __name__=="__main__": unittest.main()
