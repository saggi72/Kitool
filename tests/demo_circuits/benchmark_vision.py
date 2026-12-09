"""M24 Phase 10 benchmark: full vision pipeline on the demo renders.

Runs image loading, feature detection, registration, component matching,
region analysis and inspection on the three demo boards, and prints the
metrics: runtime, detections, matches and inspection status.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.pcb_parser import parse_pcb  # noqa: E402
from phase1.vision.component_match import (  # noqa: E402
    FootprintCandidate,
    match_components,
)
from phase1.vision.feature_detection import detect_features  # noqa: E402
from phase1.vision.image_io import load_image  # noqa: E402
from phase1.vision.inspection import run_inspection  # noqa: E402
from phase1.vision.registration import PCBBoardBox, register_board  # noqa: E402

BOARDS = ["power_module", "control_module", "signal_module"]


def benchmark_board(name: str) -> dict:
    render = ROOT / "output" / "renders" / f"{name}-matched.png"
    pcb_file = ROOT / "tests" / "demo_circuits" / f"{name}.kicad_pcb"
    if not render.is_file() or not pcb_file.is_file():
        return {"name": name, "status": "SKIPPED", "reason": "missing file"}

    started = time.perf_counter()

    # 1. Load
    image = load_image(render)
    load_ms = (time.perf_counter() - started) * 1000

    # 2. Detect
    t0 = time.perf_counter()
    detection = detect_features(image)
    detect_ms = (time.perf_counter() - t0) * 1000

    # 3. Parse PCB and register
    t0 = time.perf_counter()
    board = parse_pcb(pcb_file)
    bounds = board.board_bounds()
    pcb_box = PCBBoardBox(
        x_mm=bounds.get("x_mm", 0.0),
        y_mm=bounds.get("y_mm", 0.0),
        width_mm=bounds.get("width_mm", 0.0),
        height_mm=bounds.get("height_mm", 0.0),
    )
    registration = register_board(detection.board, pcb_box)
    register_ms = (time.perf_counter() - t0) * 1000

    # 4. Match
    t0 = time.perf_counter()
    candidates = [
        FootprintCandidate(
            reference=fp.reference,
            footprint=fp.fpid,
            x_mm=fp.x_mm,
            y_mm=fp.y_mm,
            rotation_deg=fp.rotation,
        )
        for fp in board.footprints
        if fp.reference
    ]
    from phase1.vision.models import ComponentDetection

    detections = [
        ComponentDetection(
            detection_id=f.feature_id,
            x_mm=f.x_mm, y_mm=f.y_mm,
            width_mm=f.width_mm, height_mm=f.height_mm,
        )
        for f in detection.features
    ]
    transform = registration.transform if registration.status != "NOT_VERIFIED" else None
    matches = match_components(detections, candidates, transform)
    match_ms = (time.perf_counter() - t0) * 1000

    # 5. Inspect
    t0 = time.perf_counter()
    inspection = run_inspection(
        match_result=matches,
        registration_result=registration,
        board_boundary=detection.board,
    )
    inspect_ms = (time.perf_counter() - t0) * 1000

    total_ms = (time.perf_counter() - started) * 1000
    return {
        "name": name,
        "status": "OK",
        "image": f"{image.metadata.width}x{image.metadata.height}",
        "board_px": (
            f"{detection.board.width_mm:.0f}x{detection.board.height_mm:.0f}"
            if detection.board else "-"
        ),
        "board_mm": f"{pcb_box.width_mm:.1f}x{pcb_box.height_mm:.1f}",
        "detections": len(detection.features),
        "footprints": len(candidates),
        "registration": registration.status,
        "matched": matches.matched_count,
        "ambiguous": matches.ambiguous_count,
        "unmatched": matches.unmatched_count,
        "inspection": inspection.status,
        "load_ms": round(load_ms, 1),
        "detect_ms": round(detect_ms, 1),
        "register_ms": round(register_ms, 1),
        "match_ms": round(match_ms, 1),
        "inspect_ms": round(inspect_ms, 1),
        "total_ms": round(total_ms, 1),
    }


def main() -> None:
    print(f"{'board':<16} {'status':<8} {'image':<12} {'board_px':<14} "
          f"{'board_mm':<14} {'det':>4} {'fp':>4} {'reg':<12} "
          f"{'match':>5} {'amb':>4} {'unm':>4} {'inspect':<12} {'total_ms':>8}")
    results = []
    for name in BOARDS:
        result = benchmark_board(name)
        results.append(result)
        if result["status"] != "OK":
            print(f"{name:<16} {result['status']:<8} {result.get('reason', '')}")
            continue
        print(
            f"{result['name']:<16} {result['status']:<8} {result['image']:<12} "
            f"{result['board_px']:<14} {result['board_mm']:<14} "
            f"{result['detections']:>4} {result['footprints']:>4} "
            f"{result['registration']:<12} {result['matched']:>5} "
            f"{result['ambiguous']:>4} {result['unmatched']:>4} "
            f"{result['inspection']:<12} {result['total_ms']:>8}"
        )
    print()
    ok = [r for r in results if r["status"] == "OK"]
    if ok:
        print(f"Boards: {len(ok)} | "
              f"Mean total: {sum(r['total_ms'] for r in ok) / len(ok):.0f} ms | "
              f"Mean detections: {sum(r['detections'] for r in ok) / len(ok):.1f}")


if __name__ == "__main__":
    main()
