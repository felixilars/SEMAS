"""
Detector Threshold
==================
Runs the YOLO validation on the validation split of the training dataset and writes, per class, the confidence threshold that gives the best F1, so the threshold used later comes from data the dev and test manuals are not part of.
"""

import argparse
import json
from pathlib import Path

def best_thresholds(weights, data):
    """ F1-optimal confidence per class on the validation split.

    Args:
      - weights (str | Path) : YOLO weights file.
      - data (str | Path) : data.yaml of the training dataset.
    Returns: Dict {class name: {"conf": threshold, "f1": F1 at that threshold}}.
    """
    from ultralytics import YOLO
    model = YOLO(str(weights))
    metrics = model.val(data=str(data), split="val", imgsz=model.ckpt["train_args"]["imgsz"], plots=False, verbose=False)
    confs = metrics.box.px
    result = {}
    for index, name in metrics.names.items():
        curve = metrics.box.f1_curve[index]
        best = int(curve.argmax())
        result[name] = {"conf": round(float(confs[best]), 3), "f1": round(float(curve[best]), 4)}
    return result

def main():
    """ Write the thresholds of one weights file."""
    parser = argparse.ArgumentParser(description="F1-optimal detection threshold per class on the validation split")
    parser.add_argument("--weights", required=True, help="YOLO weights file")
    parser.add_argument("--data", required=True, help="data.yaml of the training dataset")
    parser.add_argument("--out", required=True, help="Result JSON")
    args = parser.parse_args()

    result = {"weights": args.weights, "data": args.data, "classes": best_thresholds(args.weights, args.data)}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("[RESULT] " + json.dumps(result["classes"]))

if __name__ == "__main__":
    main()
