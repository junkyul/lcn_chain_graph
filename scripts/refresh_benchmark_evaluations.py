#!/usr/bin/env python3

from __future__ import annotations

import argparse
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from lcn_chain_graph.evaluations import build_evaluations_catalog


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect tracked benchmark execution results into benchmarks/evaluations/ grouped by benchmark id."
    )
    parser.add_argument(
        "--results-root",
        default=str(REPO_ROOT / "results"),
        help="root directory containing tracked result run folders",
    )
    parser.add_argument(
        "--benchmarks-root",
        default=str(REPO_ROOT / "benchmarks"),
        help="root directory containing the checked-in benchmark bundles",
    )
    parser.add_argument(
        "--output-dir",
        default=str(REPO_ROOT / "benchmarks" / "evaluations"),
        help="output directory for the grouped evaluation catalog",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    summary = build_evaluations_catalog(
        results_root=Path(args.results_root).expanduser().resolve(),
        benchmarks_root=Path(args.benchmarks_root).expanduser().resolve(),
        output_root=Path(args.output_dir).expanduser().resolve(),
    )
    print(f"Evaluation catalog written to {summary['output_root']}")
    print(f"Benchmarks cataloged: {summary['benchmark_count']}")
    print(f"Runs cataloged: {summary['run_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())