#!/usr/bin/env python3

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import cast


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from lcn_chain_graph.benchmark_campaign import run_benchmark_campaign


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run exported benchmark bundles through a consistent campaign wrapper and capture structured logs."
        )
    )
    parser.add_argument("export_root", help="benchmark export root or a single exported benchmark directory")
    parser.add_argument(
        "--lcn-source-root",
        default=str(REPO_ROOT / ".." / "codes" / "LCN"),
        help="path to the downstream codes/LCN checkout",
    )
    parser.add_argument(
        "--runner-script",
        default=str(REPO_ROOT / "scripts" / "run_lcn_experiment.sh"),
        help="wrapper script used to launch each benchmark-algorithm replay",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="campaign output directory (default: artifacts/generated/benchmark_campaign/<timestamp>)",
    )
    parser.add_argument(
        "--algorithms",
        nargs="+",
        default=None,
        help="explicit downstream algorithms to run (default: discover all from codes/LCN/experiments/run_algorithm.py)",
    )
    parser.add_argument(
        "--benchmark",
        action="append",
        default=[],
        help="limit the campaign to one or more benchmark names",
    )
    parser.add_argument(
        "--time-limit",
        type=float,
        default=180.0,
        help="per-instance time limit forwarded to the downstream runner (default: 180)",
    )
    parser.add_argument(
        "--verbosity",
        type=int,
        default=1,
        help="verbosity forwarded to the downstream runner (default: 1)",
    )
    parser.add_argument(
        "--exact-threshold",
        type=int,
        default=15,
        help="expected exact-inference threshold used when summarizing skipped large instances (default: 15)",
    )
    parser.add_argument(
        "--allow-resume",
        action="store_true",
        help="allow the downstream wrapper to reuse existing result files intentionally",
    )
    parser.add_argument(
        "--stop-on-error",
        action="store_true",
        help="stop the campaign after the first process failure or incomplete run",
    )
    parser.add_argument(
        "--extra-arg",
        action="append",
        default=[],
        help="additional argument forwarded verbatim to the downstream wrapper (repeat as needed)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    summary = run_benchmark_campaign(
        export_root=args.export_root,
        lcn_source_root=args.lcn_source_root,
        runner_script=args.runner_script,
        output_dir=args.output_dir,
        algorithms=args.algorithms,
        selected_benchmarks=args.benchmark,
        time_limit=args.time_limit,
        verbosity=args.verbosity,
        exact_threshold=args.exact_threshold,
        allow_resume=args.allow_resume,
        stop_on_error=args.stop_on_error,
        extra_args=args.extra_arg,
    )
    output_dir = Path(cast(str, summary["campaign_root"]))
    print(f"Campaign summary written to {output_dir / 'summary.json'}")
    print(f"Campaign markdown summary written to {output_dir / 'summary.md'}")
    aggregate = cast(dict[str, object], summary["aggregate"])
    run_status_counts = cast(dict[str, int], aggregate["run_status_counts"])
    print(f"Run status counts: {run_status_counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())