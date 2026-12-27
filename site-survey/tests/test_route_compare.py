import copy
import unittest
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from route_compare import compare

def item(i, kind="waypoint", **kwargs):
    return {"id":i,"kind":kind,"provenance":"synthetic","evidence":["fictional-"+i],**kwargs}

class RouteComparisonTests(unittest.TestCase):
    def setUp(self):
        expected = [item("a"),item("door-enter","door",**{"from":"outside","to":"inside"}),
                    item("b"),item("transfer","transfer"),
                    item("door-exit","door",**{"from":"inside","to":"outside"})]
        self.data={"name":"Synthetic route","expected":expected,"observed":copy.deepcopy(expected)}
    def test_exact(self):
        result=compare(self.data)
        self.assertTrue(result["matches_documented_sequence_and_types"])
        self.assertEqual(result["evidence_gaps"],[])
    def test_missing_door(self):
        del self.data["observed"][1]
        result=compare(self.data)
        self.assertFalse(result["sequence_matches"])
        self.assertEqual(result["missing_door_events"],["door-enter"])
        self.assertTrue(result["sequence_edits"])
    def test_reverse(self):
        self.data["observed"].reverse()
        event=self.data["observed"][0]
        event["from"],event["to"]=event["to"],event["from"]
        result=compare(self.data)
        self.assertEqual(len(result["reversed_adjacent_edges"]),4)
        self.assertEqual(result["event_mismatches"][0]["difference"],"reversed_door")
    def test_direction_apart_from_sequence(self):
        event=self.data["observed"][1]
        event["from"],event["to"]=event["to"],event["from"]
        result=compare(self.data)
        self.assertTrue(result["sequence_matches"])
        self.assertFalse(result["matches_documented_sequence_and_types"])
    def test_repeat_and_evidence_gap(self):
        event=self.data["observed"][1].copy()
        event["evidence"]=[]
        self.data["observed"].append(event)
        result=compare(self.data)
        self.assertEqual(result["unexpected_or_repeated_events"],[{"id":"door-enter","count":1}])
        self.assertEqual(result["evidence_gaps"][0]["id"],"door-enter")
    def test_duplicate_expected_reject(self):
        self.data["expected"].append(self.data["expected"][0])
        with self.assertRaises(ValueError): compare(self.data)
    def test_empty_observation(self):
        self.data["observed"]=[]
        self.assertEqual(compare(self.data)["missing_door_events"],["door-enter","door-exit"])
