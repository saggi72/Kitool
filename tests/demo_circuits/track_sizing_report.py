"""Track sizing report for the demo boards (M18).

Calculates the track width every demo net needs and compares it with the
width the router actually used. Writes a JSON log and a Markdown summary to
``output/track_sizing/`` so the numbers can be analysed later.

Run with the project venv:
    python tests/demo_circuits/track_sizing_report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.review.data_analyzer import analyze_pcb  # noqa: E402
from phase1.pcb.track_sizing import (  # noqa: E402
    TrackInfo,
    ViaInfo,
    check_routing_rules,
    summarize,
    width_for_current,
)

DEMOS = ("power_module", "control_module", "signal_module")

# Current each demo net is expected to carry, in A. These are the design
# currents of the demo circuits, not measurements.
NET_CURRENTS = {
    "power_module": {
        "/VIN": 3.0,
        "/VIN_FUSED": 3.0,
        "/SW": 3.0,
        "/+5V": 3.0,
        "GND": 3.0,
        "/LED_A": 0.005,
    },
    "control_module": {
        "+5V": 0.1,
        "GND": 0.1,
        "/RESET": 0.001,
        "/LED_CTRL": 0.005,
        "/LED_A": 0.005,
        "/RELAY_CTRL": 0.005,
        "/Q1_BASE": 0.005,
        "/RELAY_COIL": 0.08,
    },
    "signal_module": {
        "+5V": 0.05,
        "GND": 0.05,
        "/SENSOR_RAW": 0.001,
        "/SENSOR_FILTERED": 0.001,
        "/FB_NODE": 0.001,
        "/AMP_OUT": 0.001,
        "/ADC_FILTERED": 0.001,
        "/OP2_FOLLOWER": 0.001,
    },
}

# Net voltages for the voltage spacing rule.
NET_VOLTAGES = {
    "power_module": {"/VIN": 12.0, "/VIN_FUSED": 12.0, "/SW": 12.0, "/+5V": 5.0},
    "control_module": {"+5V": 5.0},
    "signal_module": {"+5V": 5.0},
}


def _tracks_for(board_path: Path) -> tuple[list[TrackInfo], list[ViaInfo]]:
    model = analyze_pcb(board_path)
    tracks = [
        TrackInfo(
            net=track.net,
            width_mm=track.width_mm,
            length_mm=track.length_mm,
            layer=track.layer,
        )
        for track in model.tracks
    ]
    vias = [
        ViaInfo(net=via.net, drill_mm=via.drill_mm, diameter_mm=via.diameter_mm)
        for via in model.vias
    ]
    return tracks, vias


# Copper weight per demo board. The power module uses 2 oz copper, which is
# the common choice for small power boards; the others use 1 oz.
COPPER_OZ = {
    "power_module": "2oz",
    "control_module": "1oz",
    "signal_module": "1oz",
}


def build_report() -> dict:
    report: dict = {"schema_version": 1, "boards": {}}
    for name in DEMOS:
        board_path = HERE / f"{name}.kicad_pcb"
        routed_path = ROOT / "output" / f"{name}-pcb" / "routed_board.kicad_pcb"
        source = routed_path if routed_path.is_file() else board_path
        tracks, vias = _tracks_for(source)

        currents = NET_CURRENTS.get(name, {})
        copper_oz = COPPER_OZ.get(name, "1oz")
        sizing = {
            net: width_for_current(current, copper_oz=copper_oz).to_dict()
            for net, current in sorted(currents.items())
        }
        results = check_routing_rules(
            tracks,
            vias=vias,
            net_currents=currents,
            net_voltages=NET_VOLTAGES.get(name, {}),
            board_min_width_mm=0.15,
            min_via_drill_mm=0.3,
            copper_oz=copper_oz,
        )
        report["boards"][name] = {
            "source": str(source.relative_to(ROOT)),
            "copper_oz": copper_oz,
            "track_count": len(tracks),
            "via_count": len(vias),
            "widths_used_mm": sorted({round(t.width_mm, 3) for t in tracks}),
            "sizing": sizing,
            "rules": [r.to_dict() for r in results],
            "summary": summarize(results),
        }
    return report


def write_markdown(report: dict, target: Path) -> None:
    lines = [
        "# Track sizing report",
        "",
        "Track width every demo net needs (IPC-2221B, external copper, 10 C",
        "rise) compared with the width the router used. The power module uses",
        "2 oz copper; the others use 1 oz.",
        "",
    ]
    for name, data in report["boards"].items():
        summary = data["summary"]
        lines.append(f"## {name}")
        lines.append("")
        lines.append(f"- Source: `{data['source']}`")
        lines.append(f"- Copper: {data['copper_oz']}")
        lines.append(f"- Tracks: {data['track_count']}, vias: {data['via_count']}")
        lines.append(
            "- Widths used: "
            + ", ".join(f"{w} mm" for w in data["widths_used_mm"])
        )
        lines.append(
            f"- Rules: {summary['pass']} pass, {summary['fail']} fail, "
            f"{summary['not_verified']} not verified -> **{summary['status']}**"
        )
        lines.append("")
        lines.append("| Net | Current | Required width | Capacity |")
        lines.append("|---|---|---|---|")
        for net, sizing in data["sizing"].items():
            lines.append(
                f"| `{net}` | {sizing['current_a']} A "
                f"| {sizing['width_mm']} mm | {sizing['capacity_a']} A |"
            )
        lines.append("")
        failures = [r for r in data["rules"] if r["status"] == "FAIL"]
        if failures:
            lines.append("Failures:")
            lines.append("")
            for failure in failures:
                lines.append(
                    f"- `{failure['rule_id']}` {failure['subject']}: "
                    f"{failure['message']}"
                )
            lines.append("")
    target.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    out = ROOT / "output" / "track_sizing"
    out.mkdir(parents=True, exist_ok=True)
    report = build_report()
    (out / "track_sizing.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_markdown(report, out / "track_sizing.md")
    print(f"wrote {out / 'track_sizing.json'}")
    print(f"wrote {out / 'track_sizing.md'}")
    for name, data in report["boards"].items():
        summary = data["summary"]
        print(
            f"  {name}: {summary['pass']} pass, {summary['fail']} fail, "
            f"{summary['not_verified']} not verified -> {summary['status']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
