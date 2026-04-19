from __future__ import annotations

import json
import sys
from pathlib import Path


def _parse_args(argv: list[str]) -> tuple[Path, str, Path, str, float, list[str]]:
    if not argv:
        raise SystemExit("Usage: fake_benchmark_runner.py <input-dir> [wrapper args...]")

    input_dir = Path(argv[0])
    lcn_source_root = ""
    output_dir = Path("results")
    benchmark = ""
    time_limit = 1.0
    algorithms: list[str] = []

    index = 1
    while index < len(argv):
        arg = argv[index]
        if arg == "--lcn-source-root":
            lcn_source_root = argv[index + 1]
            index += 2
        elif arg == "--output-dir":
            output_dir = Path(argv[index + 1])
            index += 2
        elif arg == "--benchmark":
            benchmark = argv[index + 1]
            index += 2
        elif arg == "--time-limit":
            time_limit = float(argv[index + 1])
            index += 2
        elif arg == "--algorithms":
            index += 1
            while index < len(argv) and not argv[index].startswith("--"):
                algorithms.append(argv[index])
                index += 1
        elif arg == "--allow-resume":
            index += 1
        else:
            index += 1

    if not benchmark:
        benchmark = input_dir.name
    if not algorithms:
        algorithms = ["ariel"]

    return input_dir, lcn_source_root, output_dir, benchmark, time_limit, algorithms


def main(argv: list[str] | None = None) -> int:
    input_dir, lcn_source_root, output_dir, benchmark, time_limit, algorithms = _parse_args(
        list(sys.argv[1:] if argv is None else argv)
    )

    instances = sorted(str(path) for path in input_dir.rglob("*.lcn") if path.is_file())
    benchmark_dir = output_dir / benchmark
    benchmark_dir.mkdir(parents=True, exist_ok=True)

    for algorithm in algorithms:
        result_path = benchmark_dir / f"{algorithm}.jsonl"
        with result_path.open("w", encoding="utf-8") as handle:
            for instance in instances:
                status = "ok"
                error: str | None = None
                runtime = 0.25
                if algorithm in {"ibp", "ccte", "ccte_e", "ccte_cp", "ccte_cm"}:
                    status = "timeout"
                    error = "synthetic timeout"
                    runtime = time_limit
                elif algorithm == "approxlp":
                    status = "error"
                    error = "synthetic failure"
                    runtime = 0.10

                payload = {
                    "algorithm": algorithm,
                    "build_time": 0.01,
                    "run_time": runtime,
                    "total_time": runtime,
                    "induced_width": 1,
                    "status": status,
                    "marginals": {},
                    "error": error,
                    "instance": instance,
                    "benchmark": benchmark,
                    "graph_type": "fake",
                    "num_vars": 5,
                    "evidence": {},
                }
                handle.write(json.dumps(payload) + "\n")

    print(f"fake runner completed for {benchmark} using {lcn_source_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
