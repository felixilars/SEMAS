"""
Detector Recall
===============
Runs the label detector on the schematic and PCB pages of one manual and matches its boxes with the ground truth labels (IoU >= 0.5), for several ways of covering the page. Ground truth lists only components it annotates, so an unmatched detection is not always a false one.
"""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

from src.detection.detector import detect_labels, load_detector, read_page
from src.evaluation.ground_truth import GT_DIR, load_ground_truth
from src.evaluation.metrics import match_boxes, precision_recall_f1
from src.ingestion.manifest import find_manual_dir, get_manual_entry, page_image_name

GT_FIELDS = {"schematic": ("page_schema", "bbox_schema"), "pcb": ("page_pcb", "bbox_pcb")}

def truth_boxes(gt, view, page):
    """ Ground truth label boxes of one page of one view.

    Args:
      - gt (ManualGT) : Ground truth of the manual.
      - view (str) : schematic or pcb.
      - page (int) : Page number.
    Returns: List of [x1, y1, x2, y2] in pixels.
    """
    page_field, box_field = GT_FIELDS[view]
    return [getattr(c, box_field) for c in gt.components.values() if getattr(c, page_field) == page and getattr(c, box_field)]

def draw(image, predictions, truths, pairs, path):
    """ Save the page with matched labels in green, missed labels in red and unmatched detections in blue.

    Args:
      - image (np.ndarray) : Page as given to the detector.
      - predictions (list) : Detected boxes in pixels.
      - truths (list) : Ground truth boxes in pixels.
      - pairs (list) : Matched (prediction index, truth index) pairs.
      - path (Path) : Output image.
    Returns: None.
    """
    canvas = Image.fromarray(image).convert("RGB")
    pen = ImageDraw.Draw(canvas)
    matched_p = {p for p, _ in pairs}
    matched_t = {t for _, t in pairs}
    for index, box in enumerate(truths):
        if index not in matched_t:
            pen.rectangle(box, outline=(220, 0, 0), width=4)
    for index, box in enumerate(predictions):
        pen.rectangle(box, outline=(0, 170, 0) if index in matched_p else (0, 0, 230), width=3)
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path)

def evaluate_mode(model, manual_id, gt, mode, draw_dir=None):
    """ Detect on every schematic and PCB page of a manual and match with the ground truth.

    Args:
      - model : Output of load_detector.
      - manual_id (str) : Manual identifier.
      - gt (ManualGT) : Ground truth of the manual.
      - mode (dict) : Keyword arguments of detect_labels (slice_size, overlap_ratio, full_page_pass).
      - draw_dir (Path | None) : Folder for the drawn pages; None draws nothing.
    Returns: Dict with counts per page and overall recall and precision.
    """
    entry = get_manual_entry(manual_id)
    folder = find_manual_dir(manual_id)
    pages = []
    totals = {"detections": 0, "labels": 0, "matched": 0}
    for view in GT_FIELDS:
        for page in entry.pages[view]:
            image = read_page(folder / view / page_image_name(entry.manual_id, page))
            height, width = image.shape[:2]
            predictions = [r.bbox.to_pixels(width, height) for r in detect_labels(model, image, view, page, **mode)]
            truths = truth_boxes(gt, view, page)
            pairs, _, _ = match_boxes(predictions, truths, 0.5)
            pages.append({"view": view, "page": page, "detections": len(predictions), "labels": len(truths), "matched": len(pairs)})
            totals["detections"] += len(predictions)
            totals["labels"] += len(truths)
            totals["matched"] += len(pairs)
            if draw_dir is not None:
                draw(image, predictions, truths, pairs, Path(draw_dir) / (view + "_page_" + str(page).zfill(3) + ".png"))
    precision, recall, _ = precision_recall_f1(totals["matched"], totals["detections"] - totals["matched"], totals["labels"] - totals["matched"])
    return dict(totals, mode=mode, recall_pct=round(100 * recall, 2), precision_pct=round(100 * precision, 2), pages=pages)

def main():
    """ Compare whole-page detection with windowed detection on one manual."""
    parser = argparse.ArgumentParser(description="Detector recall against the ground truth labels")
    parser.add_argument("--manual", required=True, help="Manual identifier of the registry")
    parser.add_argument("--weights", required=True, help="YOLO weights file")
    parser.add_argument("--conf", type=float, required=True, help="Detection threshold, from detector_threshold")
    parser.add_argument("--slice", type=int, nargs="+", default=[], help="SAHI window sides to compare with the whole-page pass")
    parser.add_argument("--overlap", type=float, default=0.25, help="Overlap of adjacent windows")
    parser.add_argument("--draw", help="Folder for drawn pages, one subfolder per mode")
    parser.add_argument("--out", required=True, help="Result JSON")
    args = parser.parse_args()

    gt = load_ground_truth(GT_DIR / (args.manual + ".json"))
    model = load_detector(args.weights, args.conf)
    modes = {"full_page": {}}
    for side in args.slice:
        modes["slice_" + str(side)] = {"slice_size": side, "overlap_ratio": args.overlap, "full_page_pass": False}
        modes["slice_" + str(side) + "+full_page"] = {"slice_size": side, "overlap_ratio": args.overlap, "full_page_pass": True}
    results = {}
    for name, mode in modes.items():
        results[name] = evaluate_mode(model, args.manual, gt, mode, Path(args.draw) / name if args.draw else None)
        print("[RESULT] " + name + ": recall " + str(results[name]["recall_pct"]) + "%, precision " + str(results[name]["precision_pct"]) + "%, detections " + str(results[name]["detections"]))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"manual_id": args.manual, "weights": args.weights, "conf": args.conf, "iou_thresh": 0.5, "modes": results}, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
