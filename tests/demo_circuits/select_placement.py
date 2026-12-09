"""Pick the placement variant that routes best (M17).

Runs with the project venv (it needs the phase1 package):

    python tests/demo_circuits/select_placement.py

For each demo it routes every ``<name>_v<gap>_<row>.kicad_pcb`` variant
written by ``generate_pcbs.py --variants``, keeps the best one and copies it
over ``<name>.kicad_pcb``.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.autorouting import run_routing  # noqa: E402

KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
DEMOS = ("power_module", "control_module", "signal_module")


def score(board: Path, work: Path) -> tuple[int, float]:
    """Route one board and return (routed nets, completion percent)."""
    output = work / (board.stem + "_probe.kicad_pcb")
    run = run_routing(
        board,
        output_pcb=output,
        kicad_cli=str(KICAD_CLI),
        step_mm=0.25,
        time_limit_s=120,
        validate=False,
    )
    try:
        output.unlink()
    except OSError:
        pass
    return len(run.result.routed_nets), run.result.completion_pct


def main() -> int:
    work = HERE / "_select_work"
    work.mkdir(exist_ok=True)
    for name in DEMOS:
        target = HERE / f"{name}.kicad_pcb"
        variants = sorted(HERE.glob(f"{name}_v*.kicad_pcb"))
        if not variants:
            print(f"{name}: no variants, run generate_pcbs.py --variants")
            continue
        print(f"=== {name} ===")
        best: tuple[int, float, Path] | None = None
        for variant in variants:
            routed, pct = score(variant, work)
            print(f"  {variant.name}: {routed} nets, {pct}%")
            if best is None or (routed, pct) > (best[0], best[1]):
                best = (routed, pct, variant)
        assert best is not None
        routed, pct, variant = best
        shutil.copyfile(variant, target)
        # Copy the variant's project file too: it holds the net classes.
        variant_pro = variant.with_suffix(".kicad_pro")
        if variant_pro.is_file():
            shutil.copyfile(variant_pro, target.with_suffix(".kicad_pro"))
        print(f"  best: {variant.name} ({routed} nets, {pct}%) -> {target.name}")
        for variant in variants:
            variant.unlink()
            variant_pro = variant.with_suffix(".kicad_pro")
            if variant_pro.is_file():
                variant_pro.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
