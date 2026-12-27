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
