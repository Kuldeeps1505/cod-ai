"""Command-line entry point for the planned CoD AI study analysis."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from study_analysis import analyze_study


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", required=True, type=Path)
    parser.add_argument("--ratings", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--bootstrap", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    result = analyze_study(
        pd.read_csv(args.trials),
        pd.read_csv(args.ratings),
        n_bootstrap=args.bootstrap,
        seed=args.seed,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Analysis written to {args.output}")


if __name__ == "__main__":
    main()
