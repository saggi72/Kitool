"""Train YOLOv8n on the LibreYOLO PCB dataset (M25.1 Plan C smoke test).

CPU-only smoke test: small image size, few epochs. The goal is to prove
the training pipeline works end to end and to get a real baseline metric,
not to reach production accuracy.

The pretrained checkpoint is yolov8n.pt from Ultralytics (AGPL-3.0).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "datasets" / "libreyolo_pcb"
RUNS = ROOT / "data" / "training_runs"


def main() -> None:
    from ultralytics import YOLO

    data_yaml = DATA / "data.yaml"
    if not data_yaml.is_file():
        print(f"Missing {data_yaml}")
        sys.exit(1)

    model = YOLO("yolov8n.pt")
    results = model.train(
        data=str(data_yaml),
        epochs=10,
        imgsz=320,
        batch=16,
        device="cpu",
        workers=4,
        project=str(RUNS),
        name="pcb_yolov8n_cpu",
        seed=42,
        exist_ok=True,
        verbose=True,
    )
    print("Training finished.")
    print(f"Results: {results}")


if __name__ == "__main__":
    main()
