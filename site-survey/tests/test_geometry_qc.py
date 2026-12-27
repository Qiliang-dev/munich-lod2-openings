import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geometry_qc import colmap_report, geometry_report, ply_report, scale_check


class GeometryQC(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, name, data):
        file = self.root / name
        file.write_text(data, encoding="utf-8")
        return file

    def colmap_fixture(self, track="1 0 2 0"):
        self.write("cameras.txt", "# camera\n1 PINHOLE 640 480 500 500 320 240\n")
        self.write("images.txt", "# images\n1 1 0 0 0 0 0 0 1 synthetic one.png\n12 14 7 0 0 -1\n2 1 0 0 0 0 0 1 1 synthetic two.png\n15 20 7\n3 1 0 0 0 0 1 0 1 empty.png\n\n")
        self.write("points3D.txt", f"# points\n7 0 1 2 255 0 0 0.6 {track}\n")

    def test_colmap_headers_empty_observations_and_native_bounds(self):
        self.colmap_fixture()
        report = geometry_report(self.root, 4)
        self.assertEqual(report["registered_fraction"], .75)
        self.assertEqual(report["point_count"], 1)
        self.assertEqual(report["bounds_native"]["min_xyz"], [0, 1, 2])
        self.assertEqual(report["track_length"]["mean"], 2)
        self.assertEqual(report["reprojection_error_px"]["mean"], .6)
        self.assertEqual(report["track_mismatch_count"], 0)
        self.assertEqual(report["unmatched_observation_count"], 0)
        self.assertEqual(report["scale"]["status"], "unknown")
        json.dumps(report, allow_nan=False)

    def test_colmap_detects_track_mismatch(self):
        self.colmap_fixture(track="1 0 2 4")
        report = colmap_report(self.root)
        self.assertEqual(report["track_mismatch_count"], 1)
        self.assertEqual(report["unmatched_observation_count"], 1)

    def test_wrong_expected_count(self):
        self.colmap_fixture()
        with self.assertRaises(ValueError):
            colmap_report(self.root, 2)

    def test_nonfinite_colmap_rejected(self):
        self.colmap_fixture()
        self.write("points3D.txt", "7 NaN 1 2 255 0 0 0.6 1 0 2 0\n")
        with self.assertRaises(ValueError):
            colmap_report(self.root)

    def test_ply_reordered_xyz_extra_properties_and_nonfinite(self):
        f = self.write("test.ply", "ply\nformat ascii 1.0\ncomment fictional\nelement vertex 3\nproperty float z\nproperty uchar red\nproperty float x\nproperty float y\nend_header\n3 1 1 2\n4 2 -1 5\nNaN 2 0 0\n")
        report = geometry_report(f)
        self.assertEqual(report["vertex_count"], 3)
        self.assertEqual(report["nonfinite_xyz_count"], 1)
        self.assertEqual(report["bounds_native"]["min_xyz"], [-1, 2, 3])
        self.assertEqual(report["bounds_native"]["extent_xyz"], [2, 3, 1])
        json.dumps(report, allow_nan=False)

    def test_truncated_ply(self):
        f = self.write("test.ply", "ply\nformat ascii 1.0\nelement vertex 2\nproperty float x\nproperty float y\nproperty float z\nend_header\n1 2 3\n")
        with self.assertRaises(ValueError):
            ply_report(f)

    def test_binary_ply_rejected(self):
        f = self.write("test.ply", "ply\nformat binary_little_endian 1.0\n")
        with self.assertRaisesRegex(ValueError, "ASCII"):
            ply_report(f)

    def test_scale_holdout_separate(self):
        reference = {"anchors": [{"id": "a", "evidence": "synthetic independent ruler A",
                                   "start_xyz": [0,0,0], "end_xyz": [2,0,0], "distance_m": 1}],
                     "holdout": [{"id": "b", "evidence": "synthetic independent ruler B",
                                  "start_xyz": [0,0,0], "end_xyz": [0,4,0], "distance_m": 2.2}]}
        result = scale_check(reference)
        self.assertEqual(result["status"], "estimated_with_holdout")
        self.assertEqual(result["metres_per_native_unit"], .5)
        self.assertAlmostEqual(result["holdout_absolute_error_m"]["mean"], .2)
        reference["holdout"][0]["id"] = "a"
        with self.assertRaises(ValueError):
            scale_check(reference)


if __name__ == "__main__":
    unittest.main()
