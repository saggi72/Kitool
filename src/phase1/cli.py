import argparse
import json
import sys
from pathlib import Path
from .pipeline import analyze
from .kicad import KiCadError
from .pin_logic import PinLogicError

def main():
    parser = argparse.ArgumentParser(prog="phase1", description="KiCad Phase 1 Circuit Intelligence Engine")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("analyze", help="Analyze a KiCad schematic")
    p.add_argument("schematic", type=Path)
    p.add_argument("--out", type=Path, default=Path("phase1_output"))
    p.add_argument("--pin-logic", type=Path)
    p.add_argument("--kicad-cli")
    p.add_argument("--config-dir", type=Path)
    args = parser.parse_args()
    try:
        result = analyze(args.schematic, args.out, args.pin_logic, args.kicad_cli, args.config_dir)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["validation"]["status"] != "ERROR" else 2
    except (KiCadError, PinLogicError, FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
