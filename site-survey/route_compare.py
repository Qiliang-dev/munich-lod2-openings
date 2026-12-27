"""Compare an explicitly documented route with an observed event sequence.

This is evidence reconciliation, not route planning or validation of traffic safety.
"""
from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher
from typing import Any

KINDS = {"waypoint", "door", "transfer", "hold", "release"}
PROVENANCE = {"confirmed", "candidate", "unverified", "synthetic"}


def text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where}: nonempty string required")
    return value


def events(items: Any, where: str) -> list[dict]:
    if not isinstance(items, list):
        raise ValueError(f"{where}: event list required")
    result = []
    for i, event in enumerate(items):
        loc = f"{where}[{i}]"
        if not isinstance(event, dict):
            raise ValueError(f"{loc}: object required")
        event_id = text(event.get("id"), loc + ".id")
        kind = event.get("kind")
        if kind not in KINDS:
            raise ValueError(f"{loc}: invalid kind")
        if kind == "door":
            a = text(event.get("from"), loc + ".from")
            b = text(event.get("to"), loc + ".to")
            if a == b:
                raise ValueError(f"{loc}: door sides must differ")
        if event.get("provenance") not in PROVENANCE:
            raise ValueError(f"{loc}: explicit provenance required")
        evidence = event.get("evidence")
        if not isinstance(evidence, list) or not all(isinstance(s, str) and s.strip() for s in evidence):
            raise ValueError(f"{loc}: evidence must be a list of nonempty references")
        result.append(dict(event, id=event_id))
    return result


def compare(document: dict) -> dict:
    """Compare separately recorded events; preserve repeats and directional evidence."""
    expected = events(document.get("expected"), "expected")
    observed = events(document.get("observed"), "observed")
    if not expected:
        raise ValueError("Expected route must not be empty")
    expected_ids = [e["id"] for e in expected]
    observed_ids = [e["id"] for e in observed]
    ec, oc = Counter(expected_ids), Counter(observed_ids)
    # Unique IDs identify event occurrences, not buildings; a repeated door visit needs its own ID.
    if len(ec) != len(expected_ids):
        raise ValueError("Expected event IDs must identify unique occurrences (including repeat visits)")
    missing = [{"id": i, "count": n} for i, n in (ec-oc).items()]
    unexpected = [{"id": i, "count": n} for i, n in (oc-ec).items()]
    expected_by_id = {e["id"]: e for e in expected}
    missing_doors = [item["id"] for item in missing if expected_by_id[item["id"]]["kind"] == "door"]
    sequence_edits = []
    for op, a, b, c, d in SequenceMatcher(a=expected_ids, b=observed_ids, autojunk=False).get_opcodes():
        if op != "equal":
            sequence_edits.append({"operation": op, "expected_indices": [a,b], "observed_indices": [c,d],
                                   "expected_ids": expected_ids[a:b], "observed_ids": observed_ids[c:d]})
    mismatches = []
    evidence_gaps = []
    for side, records in (("expected",expected),("observed",observed)):
        for index, event in enumerate(records):
            if not event["evidence"] or event["provenance"] in {"candidate","unverified"}:
                evidence_gaps.append({"side":side,"index":index,"id":event["id"],"provenance":event["provenance"],
                                      "evidence":event["evidence"]})
            reference = expected_by_id.get(event["id"])
            if side != "observed" or not reference:
                continue
            if event["kind"] != reference["kind"]:
                mismatches.append({"id":event["id"],"index":index,"difference":"kind",
                                   "expected":reference["kind"],"observed":event["kind"]})
            elif event["kind"] == "door":
                pair = [event["from"],event["to"]]
                planned = [reference["from"], reference["to"]]
                if pair != planned:
                    mismatches.append({"id":event["id"],"index":index,
                                       "difference":"reversed_door" if pair == planned[::-1] else "door_side_mismatch",
                                       "expected":planned,"observed":pair})
    planned_edges = set(zip(expected_ids, expected_ids[1:]))
    reverse_edges = [{"from":a,"to":b,"index":i}
                     for i,(a,b) in enumerate(zip(observed_ids,observed_ids[1:]))
                     if (b,a) in planned_edges and (a,b) not in planned_edges]
    return {"schema":1,"kind":"route_evidence_comparison","name":text(document.get("name"),"name"),
            "expected_count":len(expected),"observed_count":len(observed),
            "sequence_matches":expected_ids == observed_ids,"missing_events":missing,
            "unexpected_or_repeated_events":unexpected,"missing_door_events":missing_doors,
            "sequence_edits":sequence_edits,"reversed_adjacent_edges":reverse_edges,
            "event_mismatches":mismatches,"evidence_gaps":evidence_gaps,
            "expected_events":expected,"observed_events":observed,
            "matches_documented_sequence_and_types":expected_ids == observed_ids and not mismatches,
            "warning":"Matches compare supplied event evidence only. A missing event does not prove a physical door was skipped. No collision, clearance, access or safety approval inferred."}
