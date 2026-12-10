"""Kitool entry point — run the desktop application directly.

Usage:
    python main.py            # open the GUI
    python main.py --cli ...  # run the CLI instead

This file works from any working directory: it adds ``src`` to the import
path, so it can be double-clicked or run with the venv Python.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Make the package importable when this file is run directly.
SRC = Path(__file__).resolve().parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--cli":
        from phase1.cli import main as cli_main

        return cli_main(argv[1:])
    from phase1.gui.app import run

    return run([sys.argv[0]])


if __name__ == "__main__":
    raise SystemExit(main())
