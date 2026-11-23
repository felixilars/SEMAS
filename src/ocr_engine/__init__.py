"""
OCR Engine Package
==================
OCR engines, the post-corrector and the reading of detected labels. `get_ocr_engine` returns a cached engine.
"""

from .base import BaseOCREngine
from .paddle_ocr import PaddleOCREngine

_ENGINE_CACHE = {}

def get_ocr_engine(engine_name="paddleocr", use_angle_cls=True, lang="en"):
    """ Return the cached engine of that name and settings, creating it on first use.

    Args:
      - engine_name (str) : Engine identifier; only 'paddleocr' exists.
      - use_angle_cls (bool) : Text orientation classification flag.
      - lang (str) : Target recognition language code.
    Returns: Instance conforming to BaseOCREngine.
    Raises: ValueError for an unknown engine name.
    """
    name = engine_name.lower().strip()
    if name != "paddleocr":
        raise ValueError("Unknown OCR engine: " + engine_name)
    key = (name, use_angle_cls, lang)
    if key not in _ENGINE_CACHE:
        _ENGINE_CACHE[key] = PaddleOCREngine(use_angle_cls, lang)
    return _ENGINE_CACHE[key]

from .post_corrector import (
    Correction,
    PostCorrector,
    compute_weighted_levenshtein,
    split_refdes_and_spec,
)
from .rotations import read_labels

__all__ = [
    "BaseOCREngine",
    "PaddleOCREngine",
    "get_ocr_engine",
    "PostCorrector",
    "Correction",
    "split_refdes_and_spec",
    "compute_weighted_levenshtein",
    "read_labels",
]