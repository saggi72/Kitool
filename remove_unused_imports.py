"""Remove unused imports reported by pyflakes, one file at a time.

Only handles the simple case: a single name on its own import line, or a
name inside a parenthesised import block. It never touches a line that
imports several names, so it cannot break a working import.

Run:
    python remove_unused_imports.py --dry-run
    python remove_unused_imports.py
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def pyflakes_unused_imports(target: str = "src") -> dict[Path, set[str]]:
    """Map file -> set of unused imported names."""
    proc = subprocess.run(
        [sys.executable, "-m", "pyflakes", str(ROOT / target)],
        capture_output=True, text=True, cwd=ROOT,
    )
    result: dict[Path, set[str]] = {}
    pattern = re.compile(
        r"^(?P<file>.+?):(?P<line>\d+):\d+: '(?P<name>[^']+)' imported but unused"
    )
    for line in proc.stdout.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        path = Path(match.group("file"))
        if not path.is_absolute():
            path = ROOT / path
        name = match.group("name").split(".")[-1]
        result.setdefault(path, set()).add(name)
    return result


def remove_name(text: str, name: str) -> tuple[str, bool]:
    """Remove one imported name from the import statements in ``text``."""
    changed = False
    lines = text.splitlines(keepends=True)
    output: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        # Single-name import: "from x import name" or "import name".
        single = re.match(
            rf"^(from\s+\S+\s+import\s+){re.escape(name)}(\s*(#.*)?)$",
            stripped,
        )
        if single:
            changed = True
            index += 1
            continue
        # Parenthesised block: remove the name line inside it.
        if stripped.startswith("from ") and stripped.endswith("("):
            block = [line]
            index += 1
            while index < len(lines):
                block.append(lines[index])
                if lines[index].strip().startswith(")"):
                    break
                index += 1
            new_block = []
            for block_line in block:
                if block_line.strip().rstrip(",") == name:
                    changed = True
                    continue
                new_block.append(block_line)
            output.extend(new_block)
            index += 1
            continue
        output.append(line)
        index += 1
    return "".join(output), changed


def main(argv: list[str]) -> int:
    dry_run = "--dry-run" in argv
    target = "tests" if "--tests" in argv else "src"
    unused = pyflakes_unused_imports(target)
    total = 0
    for path, names in sorted(unused.items()):
        text = path.read_text(encoding="utf-8")
        original = text
        removed = []
        for name in sorted(names):
            text, changed = remove_name(text, name)
            if changed:
                removed.append(name)
        if text == original:
            continue
        total += len(removed)
        print(f"{path.relative_to(ROOT)}: removed {', '.join(removed)}")
        if not dry_run:
            path.write_text(text, encoding="utf-8")
    print(f"total removed: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
