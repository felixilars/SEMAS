"""
Parts List Lexicon Recall
=========================
Reads the parts list pages of a manual with the OCR engine and the table parser, builds the lexicon D_BOM and compares it with the RefDes of the ground truth.

- recall: share of the ground truth components that have a parts list page and whose RefDes is in the lexicon.
- candidate recall: same on the tri-sync candidates; a candidate missing from the lexicon cannot be linked whatever the detector does.
- precision: share of the lexicon that names a component of the ground truth.

Usage:
  python -m src.evaluation.lexicon_recall --manual Toshiba_SY_330 --out results/week1/lexicon_Toshiba_SY_330.json
"""

import argparse
import json
from pathlib import Path

import cv2

from src.evaluation.evaluate_graph import GT_DIR
from src.evaluation.ground_truth import load_ground_truth
from src.graph.entities import ManualGraph
from src.ingestion.manifest import find_manual_dir, get_manual_entry, page_image_name
from src.layout.bom_parser import BOMTableParser
from src.ocr_engine import get_ocr_engine

def read_bom_pages(manual_id):
    """ Parts list page images of a registered manual.

    Args:
      - manual_id (str) : Manual identifier.
    Returns: Dict {page number: image array}.
    Raises: FileNotFoundError when a listed page image is missing.
    """
    entry = get_manual_entry(manual_id)
    folder = find_manual_dir(manual_id) / "bom"
    pages = {}
    for page in entry.pages["bom"]:
        image = cv2.imread(str(folder / page_image_name(entry.manual_id, page)))
        if image is None:
            raise FileNotFoundError("Missing parts list page " + str(page) + " in " + str(folder))
        pages[page] = image
    return pages

def lexicon_scores(lexicon, gt):
    """ Compare a lexicon with the RefDes of a ground truth.

    Args:
      - lexicon (list) : RefDes read from the parts list.
      - gt (ManualGT) : Ground truth of the manual.
    Returns: Dict with recall, candidate recall, precision and the RefDes on each side of the gap.
    """
    found = set(lexicon)
    listed = sorted(r for r, c in gt.components.items() if c.has_bom)
    candidates = [c.refdes for c in gt.tri_sync_candidates()]
    missing = [r for r in listed if r not in found]
    extra = sorted(found - set(gt.components))
    return {
        "lexicon_size": len(found),
        "gt_with_parts_list": len(listed),
        "recall_pct": round(100 * (len(listed) - len(missing)) / max(1, len(listed)), 2),
        "candidate_recall_pct": round(100 * sum(1 for r in candidates if r in found) / max(1, len(candidates)), 2),
        "precision_pct": round(100 * (len(found) - len(extra)) / max(1, len(found)), 2),
        "missing": missing,
        "not_in_gt": extra,
    }

def main():
    """ Build the lexicon of one manual and score it."""
    parser = argparse.ArgumentParser(description="Lexicon D_BOM read from the parts list, against the ground truth")
    parser.add_argument("--manual", required=True, help="Manual identifier of the registry")
    parser.add_argument("--out", required=True, help="Result JSON")
    args = parser.parse_args()

    entry = get_manual_entry(args.manual)
    graph = ManualGraph(manual_id=entry.manual_id, device_model=entry.device_model)
    for item in BOMTableParser().parse_pages(read_bom_pages(entry.manual_id), get_ocr_engine("paddleocr")):
        graph.add_bom_item(item)
    result = dict({"manual_id": entry.manual_id, "pages": entry.pages["bom"]}, **lexicon_scores(graph.lexicon(), load_ground_truth(GT_DIR / (entry.manual_id + ".json"))))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("[RESULT] Lexicon " + str(result["lexicon_size"]) + " RefDes | recall " + str(result["recall_pct"]) + "% | candidate recall "
          + str(result["candidate_recall_pct"]) + "% | precision " + str(result["precision_pct"]) + "%")
    print("[INFO] Saved: " + str(out))

if __name__ == "__main__":
    main()
