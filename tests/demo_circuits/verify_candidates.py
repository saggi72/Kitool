"""Verify the top PCB dataset candidates in detail.

Fetches the README and metadata of the most promising repositories and
Hugging Face datasets found by the API search. Writes the verified
details to data/catalog/candidate_details.json.
"""
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "catalog" / "candidate_details.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; Kitool-research/1.0)",
}

GITHUB_CANDIDATES = [
    "wangshnegqi/pcb-component-detection-dataset-yolo",
    "olegofriendz/yolov8-pcb-detection",
    "chinthysl/AXI_PCB_defect_detection",
    "ismh16/PCBA-Dataset",
    "VanillaHours/pcbDefectDetectionYOLO",
    "ChungKein4320/pcb-defect-detection-benchmark",
    "ajosegun/PCBQualityControl",
    "gnmtdt/PCB-IND",
    "IACA-Electronique/PCB-oriented-object-detection-for-Hailo",
]

HF_CANDIDATES = [
    "ParsaVictor/pcb-component-detection",
    "tutitata/PCB_COMPONENTS_LABELLED",
    "P-E-R-O/unified-pcb-components-24c",
    "LibreYOLO/printed-circuit-board",
    "keremberke/pcb-defect-segmentation",
    "RobotHuman/PCB_defect",
    "ParsaVictor/pcb-solder-defect-detection",
    "Tanishjain9/industrial-pcb-defect-detection-dataset",
]


def fetch(url: str, accept: str = "application/json") -> dict:
    request = urllib.request.Request(
        url, headers={**HEADERS, "Accept": accept}
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return {"ok": True, "body": response.read().decode("utf-8")}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}


def github_details(repo: str) -> dict:
    meta = fetch(f"https://api.github.com/repos/{repo}")
    result = {"repo": repo, "url": f"https://github.com/{repo}"}
    if not meta["ok"]:
        result["error"] = meta["error"]
        return result
    data = json.loads(meta["body"])
    result.update({
        "stars": data.get("stargazers_count", 0),
        "license": (
            data["license"]["spdx_id"] if data.get("license") else "NONE"
        ),
        "description": (data.get("description") or "")[:200],
        "updated": data.get("updated_at", ""),
        "size_kb": data.get("size", 0),
    })
    readme = fetch(f"https://api.github.com/repos/{repo}/readme",
                   accept="application/vnd.github.raw")
    if readme["ok"]:
        result["readme_excerpt"] = readme["body"][:1500]
    return result


def hf_details(dataset: str) -> dict:
    meta = fetch(f"https://huggingface.co/api/datasets/{dataset}")
    result = {"dataset": dataset,
              "url": f"https://huggingface.co/datasets/{dataset}"}
    if not meta["ok"]:
        result["error"] = meta["error"]
        return result
    data = json.loads(meta["body"])
    card = data.get("cardData") or {}
    result.update({
        "downloads": data.get("downloads", 0),
        "likes": data.get("likes", 0),
        "license": card.get("license", "UNKNOWN"),
        "tags": (data.get("tags") or [])[:10],
        "task_categories": card.get("task_categories", []),
    })
    readme = fetch(
        f"https://huggingface.co/datasets/{dataset}/raw/main/README.md",
        accept="text/plain",
    )
    if readme["ok"]:
        result["readme_excerpt"] = readme["body"][:1500]
    return result


def main() -> None:
    results = {"github": [], "huggingface": []}
    for repo in GITHUB_CANDIDATES:
        print(f"GitHub: {repo}")
        details = github_details(repo)
        results["github"].append(details)
        if "error" in details:
            print(f"  ERROR {details['error']}")
        else:
            print(f"  {details['stars']}* [{details['license']}] "
                  f"{details['size_kb']} KB")
    for dataset in HF_CANDIDATES:
        print(f"HF: {dataset}")
        details = hf_details(dataset)
        results["huggingface"].append(details)
        if "error" in details:
            print(f"  ERROR {details['error']}")
        else:
            print(f"  {details['downloads']}dl [{details['license']}]")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
