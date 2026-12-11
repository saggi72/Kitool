"""Search GitHub and Hugging Face APIs for real PCB datasets.

Writes data/catalog/api_search_results.json with the actual API results.
Only repositories and datasets that the APIs return are recorded.
"""
import json
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "catalog" / "api_search_results.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; Kitool-research/1.0)",
    "Accept": "application/vnd.github+json",
}

GITHUB_QUERIES = [
    "pcb component detection dataset",
    "pcb defect detection dataset",
    "pcb component segmentation",
    "printed circuit board object detection",
    "pcb assembly inspection dataset",
    "pcb yolo dataset",
]

HF_QUERIES = [
    "pcb",
    "pcb defect",
    "pcb component",
    "printed circuit board",
]


def github_search(query: str, limit: int = 10) -> list[dict]:
    url = (
        "https://api.github.com/search/repositories?q="
        + urllib.parse.quote(query)
        + f"&sort=stars&order=desc&per_page={limit}"
    )
    request = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        return [{"error": f"{type(exc).__name__}: {str(exc)[:120]}"}]
    return [
        {
            "name": item["full_name"],
            "url": item["html_url"],
            "stars": item["stargazers_count"],
            "description": (item.get("description") or "")[:160],
            "license": (
                item["license"]["spdx_id"]
                if item.get("license") else "NONE"
            ),
            "updated": item.get("updated_at", ""),
        }
        for item in data.get("items", [])
    ]


def hf_search(query: str, limit: int = 10) -> list[dict]:
    url = (
        "https://huggingface.co/api/datasets?search="
        + urllib.parse.quote(query)
        + f"&limit={limit}&full=true"
    )
    request = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        return [{"error": f"{type(exc).__name__}: {str(exc)[:120]}"}]
    results = []
    for item in data:
        card = item.get("cardData") or {}
        results.append({
            "name": item.get("id", ""),
            "url": f"https://huggingface.co/datasets/{item.get('id', '')}",
            "downloads": item.get("downloads", 0),
            "likes": item.get("likes", 0),
            "license": card.get("license", "UNKNOWN"),
            "tags": (item.get("tags") or [])[:8],
        })
    return results


def main() -> None:
    results = {"github": {}, "huggingface": {}}
    for query in GITHUB_QUERIES:
        print(f"GitHub: {query}")
        results["github"][query] = github_search(query)
        for item in results["github"][query]:
            if "error" in item:
                print(f"  ERROR {item['error']}")
            else:
                print(f"  {item['stars']:>5}* {item['name']} "
                      f"[{item['license']}]")
    for query in HF_QUERIES:
        print(f"HF: {query}")
        results["huggingface"][query] = hf_search(query)
        for item in results["huggingface"][query]:
            if "error" in item:
                print(f"  ERROR {item['error']}")
            else:
                print(f"  {item['downloads']:>6}dl {item['name']} "
                      f"[{item['license']}]")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
