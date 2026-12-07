"""Copy scenario runs into experiments/ with repo-relative paths (no home folder in committed files).

    python -m eval.scenarios.archive experiments/2026-12-07_scenarios_baseline runs/scenarios/*/*-baseline
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from eval.scenarios.run import REPO


def archive(dest: Path, runs: list[Path]) -> list[Path]:
    out = []
    prefix = str(REPO.resolve()) + "/"
    for r in runs:
        r = Path(r)
        target = Path(dest) / r.parent.name            # <dest>/<scenario name>/
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(r, target)
        for f in target.rglob("*"):
            if f.suffix in {".json", ".md"}:
                f.write_text(f.read_text().replace(prefix, ""))
        out.append(target)
    return out


if __name__ == "__main__":
    for t in archive(Path(sys.argv[1]), [Path(p) for p in sys.argv[2:]]):
        print(t)
