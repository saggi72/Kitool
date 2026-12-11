"""Download the LibreYOLO/printed-circuit-board dataset (CC-BY-4.0).

The dataset is small (672 images) and licensed for commercial use. It is
downloaded into data/datasets/libreyolo_pcb/ and converted into the
canonical schema plus a YOLO training directory.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

TARGET = ROOT / "data" / "datasets" / "libreyolo_pcb"


def main() -> None:
    from huggingface_hub import snapshot_download

    TARGET.mkdir(parents=True, exist_ok=True)
    print(f"Downloading to {TARGET} ...")
    path = snapshot_download(
        repo_id="LibreYOLO/printed-circuit-board",
        repo_type="dataset",
        local_dir=str(TARGET),
    )
    print(f"Downloaded to {path}")
    files = sorted(
        p.relative_to(TARGET) for p in TARGET.rglob("*") if p.is_file()
    )
    print(f"Files: {len(files)}")
    for name in files[:20]:
        print(f"  {name}")
    if len(files) > 20:
        print(f"  ... and {len(files) - 20} more")


if __name__ == "__main__":
    main()
