#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys


APPROX_ALGORITHMS = ("ariel", "ibp", "ccte", "ccte_e", "approxlp")


def _load_manifest(benchmark_root: Path) -> dict[str, object]:
    manifest_path = benchmark_root / "benchmark_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing benchmark manifest: {manifest_path}")
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("benchmark_manifest.json must contain a JSON object.")
    return payload


def _default_lcn_source_root(benchmark_root: Path) -> Path | None:
    env_value = os.environ.get("LCN_SOURCE_ROOT")
    if env_value:
        candidate = Path(env_value).expanduser()
        if candidate.exists():
            return candidate

    candidates = (
        benchmark_root.parent / "LCN",
        benchmark_root.parent / "codes" / "LCN",
        benchmark_root / "LCN",
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _resolve_output_dir(benchmark_root: Path, output_dir: str) -> Path:
    candidate = Path(output_dir).expanduser()
    if candidate.is_absolute():
        return candidate
    return benchmark_root / candidate


def _derive_benchmark_output_dir(output_dir: Path, benchmark_name: str) -> Path:
    return output_dir / benchmark_name


def _has_existing_result_records(benchmark_output_dir: Path) -> bool:
    if not benchmark_output_dir.is_dir():
        return False
    return any(path.is_file() and path.stat().st_size > 0 for path in benchmark_output_dir.glob("*.jsonl"))


def _build_command(
    *,
    benchmark_root: Path,
    manifest: dict[str, object],
    lcn_source_root: Path,
    python_executable: str,
    output_dir: Path,
    benchmark_name: str,
    algorithms: list[str],
    passthrough_args: list[str],
) -> list[str]:
    experiment_input_dir = manifest.get("experiment_input_dir")
    if not isinstance(experiment_input_dir, str) or not experiment_input_dir:
        raise ValueError("Manifest experiment_input_dir is missing or invalid.")

    run_experiment_path = lcn_source_root / "experiments" / "run_experiment.py"
    if not run_experiment_path.exists():
        raise FileNotFoundError(f"Missing downstream experiment entry point: {run_experiment_path}")

    command = [
        python_executable,
        str(run_experiment_path),
        "--input-dir",
        str(benchmark_root / experiment_input_dir),
        "--output-dir",
        str(output_dir),
        "--benchmark",
        benchmark_name,
    ]
    if algorithms:
        command.extend(["--algorithms", *algorithms])
    command.extend(passthrough_args)
    return command


def _warn_on_manifest_guidance(manifest: dict[str, object], algorithms: list[str]) -> None:
    guidance = manifest.get("downstream_algorithm_guidance")
    if not isinstance(guidance, dict):
        return
    unsupported = guidance.get("unsupported_algorithms", [])
    if not isinstance(unsupported, list):
        return
    selected_unsupported = [algorithm for algorithm in algorithms if algorithm in unsupported]
    if not selected_unsupported:
        return
    print(
        "Warning: selected algorithms are outside the manifest's recommended boundary: "
        + ", ".join(selected_unsupported),
        file=sys.stderr,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run a shareable exported LCN benchmark bundle against a codes/LCN checkout.",
    )
    parser.add_argument(
        "--benchmark-root",
        default=None,
        help="exported benchmark directory containing benchmark_manifest.json (default: script directory)",
    )
    parser.add_argument(
        "--lcn-source-root",
        default=None,
        help="path to a codes/LCN checkout (default: LCN_SOURCE_ROOT or nearby LCN directories)",
    )
    parser.add_argument(
        "--python-executable",
        default=sys.executable,
        help="Python executable to use for codes/LCN/experiments/run_experiment.py",
    )
    parser.add_argument(
        "--output-dir",
        default="results",
        help="results root (relative paths are resolved from the benchmark export root)",
    )
    parser.add_argument(
        "--benchmark",
        default=None,
        help="benchmark name for the output subdirectory (default: manifest benchmark_name)",
    )
    parser.add_argument(
        "--algorithms",
        nargs="+",
        choices=APPROX_ALGORITHMS,
        default=None,
        help="algorithms to run (default: manifest recommended algorithms)",
    )
    parser.add_argument(
        "--allow-resume",
        action="store_true",
        help="allow reuse of existing non-empty result JSONL files",
    )
    parser.add_argument(
        "--print-command",
        action="store_true",
        help="print the resolved downstream command before execution",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="resolve the command and exit without executing it",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args, passthrough_args = parser.parse_known_args(argv)

    script_path = Path(__file__).resolve()
    benchmark_root = Path(args.benchmark_root).expanduser().resolve() if args.benchmark_root else script_path.parent
    manifest = _load_manifest(benchmark_root)

    benchmark_name = args.benchmark
    if benchmark_name is None:
        manifest_benchmark_name = manifest.get("benchmark_name")
        if not isinstance(manifest_benchmark_name, str) or not manifest_benchmark_name:
            raise ValueError("Manifest benchmark_name is missing or invalid.")
        benchmark_name = manifest_benchmark_name

    if args.algorithms is None:
        recommended = manifest.get("recommended_run_experiment", {})
        if not isinstance(recommended, dict):
            raise ValueError("Manifest recommended_run_experiment block is missing or invalid.")
        recommended_algorithms = recommended.get("algorithms", [])
        if not isinstance(recommended_algorithms, list) or not all(
            isinstance(algorithm, str) and algorithm for algorithm in recommended_algorithms
        ):
            raise ValueError("Manifest recommended_run_experiment.algorithms must be a non-empty list of strings.")
        algorithms = [str(algorithm) for algorithm in recommended_algorithms]
    else:
        algorithms = list(args.algorithms)

    lcn_source_root = (
        Path(args.lcn_source_root).expanduser().resolve()
        if args.lcn_source_root is not None
        else _default_lcn_source_root(benchmark_root)
    )
    if lcn_source_root is None or not lcn_source_root.exists():
        raise FileNotFoundError(
            "Missing codes/LCN source root. Pass --lcn-source-root or set LCN_SOURCE_ROOT."
        )

    if shutil.which("ipopt") is None:
        raise RuntimeError("Missing required solver executable: ipopt")

    output_dir = _resolve_output_dir(benchmark_root, args.output_dir)
    benchmark_output_dir = _derive_benchmark_output_dir(output_dir, benchmark_name)
    if not args.allow_resume and _has_existing_result_records(benchmark_output_dir):
        raise RuntimeError(
            f"Refusing to reuse existing non-empty result files under {benchmark_output_dir}. "
            "Choose a fresh --benchmark, remove old results, or pass --allow-resume."
        )

    _warn_on_manifest_guidance(manifest, algorithms)
    command = _build_command(
        benchmark_root=benchmark_root,
        manifest=manifest,
        lcn_source_root=lcn_source_root,
        python_executable=args.python_executable,
        output_dir=output_dir,
        benchmark_name=benchmark_name,
        algorithms=algorithms,
        passthrough_args=passthrough_args,
    )

    if args.print_command or args.dry_run:
        print(shlex.join(command))
    if args.dry_run:
        return 0

    completed = subprocess.run(command, check=False)
    return int(completed.returncode)


if __name__ == "__main__":
    raise SystemExit(main())