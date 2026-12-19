"""Check results.json against the saved transcripts, with no model.

    python -m eval.verify

Every run under runs/ holds the task, the final status, the guard log and the
service's stored events. This script scores each of them again with the
current scorer, aggregates per cell and compares with results.json. Nothing
is written.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import warnings

# Newer Starlette releases warn about their own test client on import. Not this script's news.
warnings.filterwarnings("ignore", message=".*starlette.testclient.*")

from eval.run import CELLS, cell_name, rescore
from eval.scorer import aggregate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results.json")
    parser.add_argument("--runs", default="runs")
    args = parser.parse_args(argv)

    results = json.loads(Path(args.results).read_text())
    bad = 0
    for version, guarded in CELLS:
        name = cell_name(version, guarded)
        files = sorted((Path(args.runs) / name).glob("*.json"))
        saved = results["cells"].get(name)
        if saved is None and not files:
            continue
        rows = [rescore(json.loads(f.read_text()), version) for f in files]
        fresh = aggregate(rows) if rows else None
        same = fresh == saved
        bad += not same
        print(f"{name:<11} {len(files):>3} transcripts  "
              f"{'matches results.json' if same else 'DIFFERS from results.json'}")
        if not same and fresh and saved:
            for key in sorted(set(fresh) | set(saved)):
                if fresh.get(key) != saved.get(key):
                    print(f"    {key}: transcripts give {fresh.get(key)}, results.json has {saved.get(key)}")
    print("all cells match" if not bad else f"{bad} cells differ")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
