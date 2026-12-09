"""Plot a routed board to SVG (copper layers) for visual inspection.

Runs inside KiCad's own Python interpreter:
    "C:/Program Files/KiCad/10.0/bin/python.exe" \
        tests/demo_circuits/plot_board.py output/power_module-pcb/routed_board.kicad_pcb output/renders/power_module-copper.svg
"""
from __future__ import annotations

import sys
from pathlib import Path

import pcbnew


def plot(source: Path, target: Path) -> None:
    board = pcbnew.LoadBoard(str(source))
    target.parent.mkdir(parents=True, exist_ok=True)
    controller = pcbnew.PLOT_CONTROLLER(board)
    options = controller.GetPlotOptions()
    options.SetOutputDirectory(str(target.parent))
    options.SetPlotFrameRef(False)
    options.SetPlotValue(True)
    options.SetPlotReference(True)
    options.SetSvgFitPageToBoard(True)

    controller.SetLayer(pcbnew.F_Cu)
    controller.OpenPlotfile(
        target.stem, pcbnew.PLOT_FORMAT_SVG, "F.Cu", pcbnew.F_Cu
    )
    controller.PlotLayer()
    controller.ClosePlot()
    print(f"wrote {target}")


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print("usage: plot_board.py <board.kicad_pcb> <out.svg>")
        return 1
    plot(Path(argv[1]), Path(argv[2]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
