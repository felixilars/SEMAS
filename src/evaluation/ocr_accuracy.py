"""
Label Reading Accuracy
======================
Detects the labels of the schematic and PCB pages of one manual, reads them at the four rotations and matches the text against the lexicon read from its parts list. Each detected box that overlaps a ground truth label (IoU >= 0.5) is then counted as linked to the right RefDes, linked to a wrong one, queued with the right RefDes among the candidates, queued without it, or unresolved.
"""

import argparse
import json
import time
from pathlib import Path

from src.detection.detector import detect_labels, load_detector, read_page
from src.evaluation.detector_recall import GT_FIELDS
from src.evaluation.ground_truth import GT_DIR, load_ground_truth
from src.evaluation.lexicon_recall import read_bom_pages
from src.evaluation.metrics import match_boxes
from src.graph.entities import ManualGraph
from src.ingestion.manifest import find_manual_dir, get_manual_entry, page_image_name
from src.layout.bom_parser import BOMTableParser
from src.ocr_engine import PostCorrector, get_ocr_engine, read_labels

OUTCOMES = ("auto_right", "auto_wrong", "review_with_truth", "review_without_truth", "unresolved")

def outcome(correction, truth):
    """ Name what the post-corrector did with the text of a box whose true RefDes is known.

    Args:
      - correction (Correction) : Result of PostCorrector.resolve.
      - truth (str) : RefDes of the ground truth label under the box.
    Returns: One of OUTCOMES.
    """
    if correction.status == "auto":
        return "auto_right" if correction.ref_des == truth else "auto_wrong"
    if correction.status == "review":
        return "review_with_truth" if truth in correction.candidates else "review_without_truth"
    return "unresolved"

def main():
    """ Score the label reading of one manual."""
    parser = argparse.ArgumentParser(description="Accuracy of label reading after post-correction, on detected boxes that match a ground truth label")
    parser.add_argument("--manual", required=True, help="Manual identifier of the registry")
    parser.add_argument("--weights", required=True, help="YOLO weights file")
    parser.add_argument("--conf", type=float, required=True, help="Detection threshold, from detector_threshold")
    parser.add_argument("--slice", type=int, help="SAHI window side; without it one pass over the whole page")
    parser.add_argument("--overlap", type=float, default=0.25, help="Overlap of adjacent windows")
    parser.add_argument("--out", required=True, help="Result JSON")
    args = parser.parse_args()

    entry = get_manual_entry(args.manual)
    gt = load_ground_truth(GT_DIR / (entry.manual_id + ".json"))
    engine = get_ocr_engine("paddleocr")
    graph = ManualGraph(manual_id=entry.manual_id, device_model=entry.device_model)
    for item in BOMTableParser().parse_pages(read_bom_pages(entry.manual_id), engine):
        graph.add_bom_item(item)
    corrector = PostCorrector(graph.lexicon())
    model = load_detector(args.weights, args.conf)
    mode = {"slice_size": args.slice, "overlap_ratio": args.overlap, "full_page_pass": True} if args.slice else {}

    counts = dict.fromkeys(OUTCOMES, 0)
    errors = []
    read_seconds = 0.0
    folder = find_manual_dir(entry.manual_id)
    for view, (page_field, box_field) in GT_FIELDS.items():
        for page in entry.pages[view]:
            image = read_page(folder / view / page_image_name(entry.manual_id, page))
            height, width = image.shape[:2]
            start = time.time()
            readings = read_labels(image, detect_labels(model, image, view, page, **mode), engine, corrector)
            read_seconds += time.time() - start
            labels = [c for c in gt.components.values() if getattr(c, page_field) == page and getattr(c, box_field)]
            pairs, _, _ = match_boxes([r.bbox.to_pixels(width, height) for r in readings], [getattr(c, box_field) for c in labels], 0.5)
            for p, t in pairs:
                name = outcome(corrector.resolve(readings[p].raw_text), labels[t].refdes)
                counts[name] += 1
                if name != "auto_right":
                    errors.append({"view": view, "page": page, "truth": labels[t].refdes, "text": readings[p].raw_text, "outcome": name})

    matched = sum(counts.values())
    result = {
        "manual_id": entry.manual_id, "weights": args.weights, "conf": args.conf, "detection_mode": mode,
        "lexicon_size": len(corrector.lexicon), "matched_boxes": matched, "outcomes": counts,
        "auto_right_pct": round(100 * counts["auto_right"] / max(1, matched), 2),
        "detect_and_read_seconds": round(read_seconds, 1), "errors": errors,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("[RESULT] " + json.dumps(counts) + ", auto right " + str(result["auto_right_pct"]) + "% of " + str(matched) + " boxes")

if __name__ == "__main__":
    main()
