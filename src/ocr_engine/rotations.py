"""
Label Reading at Right-Angle Rotations
======================================
Reads each detected label crop turned by 0, 90, 180 and 270 degrees, all crops of a page in one engine call, and keeps for each box the reading that matches the lexicon best, then the most confident one.
"""

import cv2

from src.graph.entities import STATUSES

ROTATIONS = (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_180, cv2.ROTATE_90_COUNTERCLOCKWISE)

def crop_box(image, bbox):
    """ Cut a normalized box out of a page.

    Args:
      - image (np.ndarray) : Page array.
      - bbox (BBox) : Box in page-normalized coordinates.
    Returns: Crop array, empty when the box is thinner than a pixel.
    """
    height, width = image.shape[:2]
    x1, y1, x2, y2 = bbox.to_pixels(width, height)
    return image[y1:y2, x1:x2]

def read_labels(image, readings, engine, corrector):
    """ Fill the text of the readings of one page.

    Args:
      - image (np.ndarray) : Page array the boxes refer to.
      - readings (list) : Reading records with boxes and no text.
      - engine (BaseOCREngine) : OCR engine.
      - corrector (PostCorrector) : Holds the lexicon used to compare the four readings of a box.
    Returns: New list of Reading with raw_text set; the reading auto-linked first, then queued, then the highest OCR score wins.
    """
    crops = [crop_box(image, r.bbox) for r in readings]
    to_read = [i for i, crop in enumerate(crops) if crop.size]
    results = engine.read_texts([crops[i] if flag is None else cv2.rotate(crops[i], flag) for i in to_read for flag in ROTATIONS])
    texts = [""] * len(readings)
    for n, i in enumerate(to_read):
        candidates = results[n * len(ROTATIONS):(n + 1) * len(ROTATIONS)]
        texts[i] = min(candidates, key=lambda tc: (STATUSES.index(corrector.resolve(tc[0]).status), -tc[1]))[0]
    return [r.model_copy(update={"raw_text": text}) for r, text in zip(readings, texts)]
