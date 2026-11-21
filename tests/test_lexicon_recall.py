"""
Unit tests for the comparison of a lexicon with the ground truth.
"""

from src.evaluation.ground_truth import ManualGT
from src.evaluation.lexicon_recall import lexicon_scores

def test_lexicon_scores():
    """ Recall counts listed components found, precision counts lexicon entries that exist."""
    box = [1, 1, 5, 5]
    full = {"page_bom": 7, "bbox_table": box, "page_schema": 2, "bbox_schema": box, "page_pcb": 6, "bbox_pcb": box}
    components = {
        "R1": dict(full, refdes="R1", component_type="Resistor"),
        "C1": dict(full, refdes="C1", component_type="Capacitor"),
        "Q1": {"refdes": "Q1", "component_type": "Transistor", "page_schema": 2, "bbox_schema": box},
    }
    result = lexicon_scores(["R1", "SY330"], ManualGT(manual_id="Demo", device_model="Demo", components=components))
    assert (result["recall_pct"], result["candidate_recall_pct"], result["precision_pct"]) == (50.0, 50.0, 50.0)
    assert result["missing"] == ["C1"] and result["not_in_gt"] == ["SY330"]
