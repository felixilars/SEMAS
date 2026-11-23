"""
Unit tests for reading detected labels at the four right-angle rotations.
"""

import numpy as np
import pytest

from src.graph.entities import BBox, Reading
from src.ocr_engine import get_ocr_engine
from src.ocr_engine.base import BaseOCREngine
from src.ocr_engine.post_corrector import PostCorrector
from src.ocr_engine.rotations import read_labels

class ScriptedEngine(BaseOCREngine):
    """ Engine that reads only wide crops, and returns given answers for the rest."""

    def __init__(self, wide=("R1O1", 0.9), tall=("", 0.0)):
        """ Store the answers.

        Args:
          - wide (tuple) : Text and score for a crop wider than tall.
          - tall (tuple) : Text and score for any other crop.
        """
        self.wide = wide
        self.tall = tall
        self.calls = 0

    def read_text(self, crop_img):
        """ Answer by crop shape."""
        self.calls += 1
        return self.wide if crop_img.shape[1] > crop_img.shape[0] else self.tall

    def extract_text_boxes(self, image_np):
        """ Not used here."""
        return []

PAGE = np.zeros((100, 200, 3), dtype=np.uint8)

def reading(x1, y1, x2, y2):
    """ Schematic reading with a box given in pixels of PAGE."""
    return Reading(view="schematic", page_number=5, bbox=BBox.from_pixels([x1, y1, x2, y2], 200, 100), confidence=0.7)

def test_vertical_label_is_read_after_rotation():
    """ A tall box is read once turned a quarter; box and detector score are kept."""
    labels = read_labels(PAGE, [reading(10, 10, 20, 50)], ScriptedEngine(), PostCorrector(["R101"]))
    assert labels[0].raw_text == "R1O1"
    assert (labels[0].bbox, labels[0].confidence) == (reading(10, 10, 20, 50).bbox, 0.7)

def test_rotation_that_resolves_wins_over_a_more_confident_one():
    """ R1O1 matches the lexicon; Q77 does not, even read with a higher score."""
    engine = ScriptedEngine(wide=("Q77", 0.99), tall=("R1O1", 0.6))
    assert read_labels(PAGE, [reading(10, 10, 20, 50)], engine, PostCorrector(["R101"]))[0].raw_text == "R1O1"

def test_four_rotations_per_box_in_one_call():
    """ The engine gets every rotation of every box of the page."""
    engine = ScriptedEngine()
    read_labels(PAGE, [reading(10, 10, 20, 50), reading(50, 10, 120, 30)], engine, PostCorrector(["R101"]))
    assert engine.calls == 8

def test_empty_box_gives_empty_text():
    """ A box thinner than a pixel is not sent to the engine."""
    engine = ScriptedEngine()
    labels = read_labels(PAGE, [reading(10, 10, 10, 50)], engine, PostCorrector(["R101"]))
    assert (labels[0].raw_text, engine.calls) == ("", 0)

def test_unknown_engine_name_is_refused():
    """ Only PaddleOCR is wrapped; another name is an error, not a KeyError deep in the cache."""
    with pytest.raises(ValueError):
        get_ocr_engine("tesseract")
