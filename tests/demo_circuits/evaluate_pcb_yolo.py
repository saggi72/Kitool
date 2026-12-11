"""Evaluate the trained YOLOv8n model on the PCB test split (M25.1).

Runs the validation on the test split and writes the real metrics to
data/training_runs/pcb_yolov8n_cpu/evaluation.json. The metrics come from
the actual test images, never estimated.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "datasets" / "libreyolo_pcb"
RUNS = ROOT / "data" / "training_runs"
WEIGHTS = RUNS / "pcb_yolov8n_cpu" / "weights" / "best.pt"
OUT = RUNS / "pcb_yolov8n_cpu" / "evaluation.json"


def main() -> None:
    from ultralytics import YOLO

    if not WEIGHTS.is_file():
        print(f"Missing weights: {WEIGHTS}")
        sys.exit(1)

    model = YOLO(str(WEIGHTS))
    metrics = model.val(
        data=str(DATA / "data.yaml"),
        split="test",
        imgsz=320,
        batch=16,
        device="cpu",
        project=str(RUNS),
        name="pcb_yolov8n_eval",
        exist_ok=True,
        verbose=True,
    )

    result = {
        "schema_version": 1,
        "model": "yolov8n",
        "dataset": "LibreYOLO/printed-circuit-board",
        "dataset_license": "CC-BY-4.0",
        "split": "test",
        "imgsz": 320,
        "device": "cpu",
        "metrics": {
            "mAP50": float(metrics.box.map50),
            "mAP50_95": float(metrics.box.map),
            "precision": float(metrics.box.mp),
            "recall": float(metrics.box.mr),
        },
        "per_class": {},
    }
    names = metrics.names
    for index, ap50 in enumerate(metrics.box.ap50):
        result["per_class"][names.get(index, str(index))] = {
            "mAP50": float(ap50),
        }
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print()
    print(f"mAP50:    {result['metrics']['mAP50']:.4f}")
    print(f"mAP50-95: {result['metrics']['mAP50_95']:.4f}")
    print(f"Precision: {result['metrics']['precision']:.4f}")
    print(f"Recall:    {result['metrics']['recall']:.4f}")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
