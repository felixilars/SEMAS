"""
Unit tests for the resolver that files OCR readings into the manual graph.
"""

import pytest
from pydantic import ValidationError

from src.graph.entities import BBox, BOMItem, Reading
from src.graph.resolver import build_graph
from src.ocr_engine.post_corrector import PostCorrector

BOX = BBox(x1=0.1, y1=0.1, x2=0.2, y2=0.15)

def reading(view, text):
    """ Reading on page 9 with a fixed box."""
    return Reading(view=view, page_number=9, bbox=BOX, raw_text=text, confidence=0.8)

def demo_graph(readings):
    """ Graph of two parts list rows of R101 (pages 6 and 7) and one of C5."""
    rows = [BOMItem(ref_des="R101", page_number=6, bbox=BOX, value="47k"), BOMItem(ref_des="R101", page_number=7, value="10k"), BOMItem(ref_des="C5", page_number=6, bbox=BOX)]
    return build_graph("Demo", "Demo", rows, readings, PostCorrector())

def test_repeated_refdes_keeps_every_parts_list_row():
    """ The second row of R101 is added, not written over the first."""
    graph = demo_graph([])
    assert [o.page_number for o in graph.entities["R101"].occurrences["bom"]] == [6, 7]
    assert graph.entities["R101"].value == "47k"

def test_readings_are_filed_by_status():
    """ A close reading joins its entity, a doubtful one is queued with its candidates, the rest is unresolved."""
    graph = demo_graph([reading("schematic", "R1O1"), reading("pcb", "R10"), reading("pcb", "Q999"), reading("pcb", "")])
    linked = graph.entities["R101"].occurrences["schematic"]
    assert len(linked) == 1 and (linked[0].raw_text, linked[0].confidence) == ("R1O1", 0.8)
    assert [(o.ref_des, o.candidates) for o in graph.review_queue] == [("R101", ["R101"])]
    assert [o.ref_des for o in graph.unresolved] == ["Q999", ""]

def test_lexicon_comes_from_the_parts_list_only():
    """ Readings never add an entity that the parts list does not list."""
    graph = demo_graph([reading("schematic", "Q999")])
    assert sorted(graph.entities) == ["C5", "R101"]

def test_reading_from_a_parts_list_page_is_refused():
    """ Parts list rows come from the table parser, not from the detector."""
    with pytest.raises(ValidationError):
        reading("bom", "R101")
