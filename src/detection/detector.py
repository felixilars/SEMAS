"""
Component Label Detector
========================
Finds RefDes labels on schematic and PCB pages with the YOLO model, either in one pass over the whole page or over overlapping windows through SAHI, and returns them as readings with no text yet.
"""

import numpy as np
from PIL import Image

from src.graph.entities import BBox, Reading

# Class of the detector that marks a RefDes label; the other class marks a value or spec
REFDES_CLASS = "compo_name"

def read_page(path):
    """ Load a page image as the detector expects it.

    Args:
      - path (str | Path) : Rendered page image.
    Returns: RGB array of shape (height, width, 3) with the three channels equal, since most training pages are grey scans.
    """
    with Image.open(path) as page:
        return np.asarray(page.convert("L").convert("RGB"))

def load_detector(weights, conf_thresh):
    """ Load the YOLO weights for SAHI, on the GPU when there is one.

    Args:
      - weights (str | Path) : YOLO weights file.
      - conf_thresh (float) : Minimum detection score kept.
    Returns: SAHI detection model.
    """
    import torch
    from sahi import AutoDetectionModel
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    return AutoDetectionModel.from_pretrained(model_type="ultralytics", model_path=str(weights), confidence_threshold=conf_thresh, device=device)

def readings_from_predictions(predictions, width, height, view, page_number):
    """ Keep the RefDes label boxes of a SAHI result as readings.

    Args:
      - predictions (list) : SAHI ObjectPrediction list, boxes in page pixels.
      - width (int) : Page width in pixels.
      - height (int) : Page height in pixels.
      - view (str) : schematic or pcb.
      - page_number (int) : Page number.
    Returns: List of Reading with empty text; boxes that overshoot the page are clamped to it.
    """
    return [
        Reading(view=view, page_number=page_number, bbox=BBox.from_pixels(p.bbox.to_xyxy(), width, height), confidence=p.score.value)
        for p in predictions
        if p.category.name == REFDES_CLASS
    ]

def detect_labels(model, image, view, page_number, slice_size=None, overlap_ratio=0.0, full_page_pass=True):
    """ Detect the RefDes labels of one page.

    Args:
      - model : Output of load_detector.
      - image (np.ndarray) : Output of read_page.
      - view (str) : schematic or pcb.
      - page_number (int) : Page number.
      - slice_size (int | None) : SAHI window side in pixels; None runs one pass over the whole page.
      - overlap_ratio (float) : Overlap of adjacent windows.
      - full_page_pass (bool) : With windows, also run the whole page and merge both results.
    Returns: List of Reading.
    """
    from sahi.predict import get_prediction, get_sliced_prediction
    if slice_size:
        result = get_sliced_prediction(
            image, model, slice_height=slice_size, slice_width=slice_size,
            overlap_height_ratio=overlap_ratio, overlap_width_ratio=overlap_ratio,
            perform_standard_pred=full_page_pass, verbose=0,
        )
    else:
        result = get_prediction(image, model)
    height, width = image.shape[:2]
    return readings_from_predictions(result.object_prediction_list, width, height, view, page_number)
