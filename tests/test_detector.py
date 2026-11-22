"""
Unit tests for the conversion of detector output into readings.
"""

from types import SimpleNamespace

import numpy as np
from PIL import Image

from src.detection.detector import read_page, readings_from_predictions

def prediction(box, name, score):
    """ Object with the fields of a SAHI ObjectPrediction that the conversion reads."""
    return SimpleNamespace(bbox=SimpleNamespace(to_xyxy=lambda: box), category=SimpleNamespace(name=name), score=SimpleNamespace(value=score))

def test_only_refdes_labels_become_readings():
    """ Value boxes are dropped; label boxes are normalized and keep their score."""
    readings = readings_from_predictions([prediction([100, 50, 300, 100], "compo_name", 0.9), prediction([0, 0, 10, 10], "spec_value", 0.8)], 1000, 500, "pcb", 6)
    assert len(readings) == 1
    r = readings[0]
    assert (r.view, r.page_number, r.confidence, r.raw_text) == ("pcb", 6, 0.9, "")
    assert (r.bbox.x1, r.bbox.y1, r.bbox.x2, r.bbox.y2) == (0.1, 0.1, 0.3, 0.2)

def test_box_past_the_page_edge_is_clamped():
    """ A window at the border can return a box a few pixels outside the page."""
    r = readings_from_predictions([prediction([950, 480, 1004, 503], "compo_name", 0.5)], 1000, 500, "schematic", 2)[0]
    assert (r.bbox.x2, r.bbox.y2) == (1.0, 1.0)

def test_colour_page_is_given_in_grey(tmp_path):
    """ A red pixel reaches the detector with three equal channels."""
    path = tmp_path / "page.png"
    Image.fromarray(np.array([[[255, 0, 0]]], dtype=np.uint8)).save(path)
    pixel = read_page(path)[0, 0]
    assert pixel[0] == pixel[1] == pixel[2]
