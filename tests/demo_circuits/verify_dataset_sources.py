"""Verify candidate PCB dataset source URLs with real HTTP requests.

Writes data/catalog/source_verification.json with the actual HTTP status
of every candidate URL. A source that cannot be reached is recorded as
NOT_VERIFIED, never assumed to exist.
"""
import json
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "catalog" / "source_verification.json"

# Candidate sources: (dataset_id, name, url, kind)
CANDIDATES = [
    ("DS-001", "DeepPCB", "https://github.com/tarikul-islam/DeepPCB", "github"),
    ("DS-002", "PCB-DSLR", "https://github.com/IITBM/PCB-DSLR", "github"),
    ("DS-003", "HRIPCB", "https://github.com/coalballj/PCB-DATASETS", "github"),
    ("DS-004", "PKU-Market-PCB", "https://github.com/pku-icst-mipl/PKU-Market-PCB", "github"),
    ("DS-005", "FICS-PCB", "https://www.trust-hub.org/#/data", "portal"),
    ("DS-006", "PCB-Vision", "https://zenodo.org/records/13329417", "zenodo"),
    ("DS-007", "TDD-PCB", "https://zenodo.org/records/10943139", "zenodo"),
    ("DS-008", "Roboflow PCB Detection", "https://universe.roboflow.com/search?q=pcb+component", "roboflow"),
    ("DS-009", "Hugging Face PCB datasets", "https://huggingface.co/datasets?search=pcb", "huggingface"),
    ("DS-010", "Kaggle PCB Defects", "https://www.kaggle.com/datasets?search=pcb+defect", "kaggle"),
    ("DS-011", "Papers with Code PCB", "https://paperswithcode.com/search?q=pcb+defect+detection", "pwc"),
    ("DS-012", "OpenCV PCB sample", "https://github.com/opencv/opencv", "github"),
    ("DS-013", "PCB-AoI (Zenodo)", "https://zenodo.org/records/13329417", "zenodo"),
    ("DS-014", "Mendeley PCB", "https://data.mendeley.com/research-data/?search=pcb", "mendeley"),
    ("DS-015", "Ultralytics YOLO docs", "https://docs.ultralytics.com/datasets/", "docs"),
]

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; Kitool-research/1.0)"}


def check(url: str) -> dict:
    request = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return {
                "status": "REACHABLE",
                "http_status": response.status,
                "final_url": response.geturl(),
            }
    except urllib.error.HTTPError as exc:
        return {
            "status": "HTTP_ERROR",
            "http_status": exc.code,
            "final_url": url,
        }
    except Exception as exc:
        return {
            "status": "NOT_VERIFIED",
            "http_status": 0,
            "error": f"{type(exc).__name__}: {str(exc)[:120]}",
            "final_url": url,
        }


def main() -> None:
    results = []
    for dataset_id, name, url, kind in CANDIDATES:
        result = check(url)
        result.update({"dataset_id": dataset_id, "name": name,
                       "url": url, "kind": kind})
        results.append(result)
        print(f"{dataset_id} {name:<28} {result['status']:<12} "
              f"{result.get('http_status', 0)}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
