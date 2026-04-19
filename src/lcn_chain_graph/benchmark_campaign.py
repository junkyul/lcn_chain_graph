from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
from typing import Sequence, cast

from lcn_chain_graph.interoperability import validate_exported_benchmark


_INSTANCE_SIZE_PATTERN = re.compile(r"_n(\d+)_\d+\.lcn$")


@dataclass(frozen=True)
class ExportedBenchmark:
    root: Path
    benchmark_name: str
    experiment_input_dir: Path
    instance_paths: tuple[Path, ...]
    manifest: dict[str, object]


def _sanitize_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", name.strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        raise ValueError("Names must contain at least one alphanumeric character.")
    return cleaned


def _iso_timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_json_dict(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return cast(dict[str, object], payload)


def discover_downstream_algorithms(lcn_source_root: str | Path) -> list[str]:
    root = Path(lcn_source_root).resolve()
    run_algorithm_path = root / "experiments" / "run_algorithm.py"
    if not run_algorithm_path.exists():
        raise FileNotFoundError(f"Missing downstream algorithm registry: {run_algorithm_path}")

    module = ast.parse(run_algorithm_path.read_text(encoding="utf-8"), filename=str(run_algorithm_path))
    for node in module.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "ALGORITHMS":
                literal = ast.literal_eval(node.value)
                if not isinstance(literal, (list, tuple)) or not all(isinstance(item, str) for item in literal):
                    raise ValueError(f"Downstream ALGORITHMS must be a literal string list in {run_algorithm_path}")
                return [str(item) for item in literal]

    raise ValueError(f"Could not find ALGORITHMS in {run_algorithm_path}")


def discover_exported_benchmarks(export_root: str | Path) -> list[ExportedBenchmark]:
    root = Path(export_root).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Missing export root: {root}")

    manifest_dirs: list[Path]
    if (root / "benchmark_manifest.json").exists():
        manifest_dirs = [root]
    else:
        manifest_dirs = sorted({path.parent.resolve() for path in root.glob("*/benchmark_manifest.json")})
        if not manifest_dirs:
            manifest_dirs = sorted({path.parent.resolve() for path in root.rglob("benchmark_manifest.json")})

    if not manifest_dirs:
        raise ValueError(f"Could not find any exported benchmark manifests under {root}")

    benchmarks: list[ExportedBenchmark] = []
    for benchmark_dir in manifest_dirs:
        manifest = _load_json_dict(benchmark_dir / "benchmark_manifest.json")
        benchmark_name = manifest.get("benchmark_name")
        experiment_input_dir = manifest.get("experiment_input_dir")
        instances = manifest.get("instances")
        if not isinstance(benchmark_name, str) or not benchmark_name:
            raise ValueError(f"Missing benchmark_name in {benchmark_dir / 'benchmark_manifest.json'}")
        if not isinstance(experiment_input_dir, str) or not experiment_input_dir:
            raise ValueError(f"Missing experiment_input_dir in {benchmark_dir / 'benchmark_manifest.json'}")
        if not isinstance(instances, list):
            raise ValueError(f"Missing instances list in {benchmark_dir / 'benchmark_manifest.json'}")

        instance_paths: list[Path] = []
        for instance in instances:
            if not isinstance(instance, dict):
                raise ValueError(f"All manifest instances must be objects in {benchmark_dir / 'benchmark_manifest.json'}")
            relative_path = instance.get("experiment_lcn_relative_path")
            if not isinstance(relative_path, str) or not relative_path:
                raise ValueError(
                    f"Missing experiment_lcn_relative_path in {benchmark_dir / 'benchmark_manifest.json'}"
                )
            instance_paths.append((benchmark_dir / relative_path).resolve())

        benchmarks.append(
            ExportedBenchmark(
                root=benchmark_dir,
                benchmark_name=benchmark_name,
                experiment_input_dir=(benchmark_dir / experiment_input_dir).resolve(),
                instance_paths=tuple(instance_paths),
                manifest=manifest,
            )
        )

    return sorted(benchmarks, key=lambda item: item.benchmark_name)


def _parse_instance_size(path: Path) -> int | None:
    match = _INSTANCE_SIZE_PATTERN.search(path.name)
    if match is None:
        return None
    return int(match.group(1))


def _runner_command_prefix(runner_path: Path) -> list[str]:
    if runner_path.suffix == '.py':
        return [sys.executable, str(runner_path)]
    return ['bash', str(runner_path)]


def _eligible_instance_paths(
    *,
    instance_paths: Sequence[Path],
    algorithm: str,
    exact_threshold: int,
) -> tuple[Path, ...]:
    if algorithm != "exact":
        return tuple(instance_paths)

    eligible: list[Path] = []
    for path in instance_paths:
        size = _parse_instance_size(path)
        if size is None or size <= exact_threshold:
            eligible.append(path)
    return tuple(eligible)


def _load_result_records(path: Path) -> tuple[list[dict[str, object]], list[str]]:
    if not path.exists() or path.stat().st_size == 0:
        return [], []

    records: list[dict[str, object]] = []
    errors: list[str] = []
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw_line.strip():
            continue
        try:
            payload = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            errors.append(f"Line {line_number}: invalid JSON ({exc})")
            continue
        if not isinstance(payload, dict):
            errors.append(f"Line {line_number}: expected a JSON object")
            continue
        records.append(cast(dict[str, object], payload))
    return records, errors


def summarize_result_file(
    *,
    result_file: Path,
    instance_paths: Sequence[Path],
    algorithm: str,
    exact_threshold: int,
) -> dict[str, object]:
    eligible_instance_paths = _eligible_instance_paths(
        instance_paths=instance_paths,
        algorithm=algorithm,
        exact_threshold=exact_threshold,
    )
    records, parse_errors = _load_result_records(result_file)
    completed_instances: list[str] = []
    status_counts: Counter[str] = Counter()
    for record in records:
        instance = record.get("instance")
        if isinstance(instance, str):
            completed_instances.append(instance)
        status = record.get("status", "unknown")
        status_counts[str(status)] += 1

    expected_instances = {str(path) for path in eligible_instance_paths}
    completed_instance_set = set(completed_instances)
    missing_instances = sorted(expected_instances - completed_instance_set)
    skipped_by_exact_threshold = sorted({str(path) for path in instance_paths} - expected_instances)

    return {
        "result_file": str(result_file),
        "result_file_exists": result_file.exists(),
        "result_file_nonempty": result_file.exists() and result_file.stat().st_size > 0,
        "record_count": len(records),
        "expected_instance_count": len(instance_paths),
        "eligible_instance_count": len(eligible_instance_paths),
        "completed_instance_count": len(completed_instance_set),
        "missing_instance_count": len(missing_instances),
        "missing_instances": missing_instances,
        "skipped_by_exact_threshold": skipped_by_exact_threshold,
        "status_counts": dict(sorted(status_counts.items())),
        "parse_errors": parse_errors,
    }


def _overall_run_status(run_summary: dict[str, object], *, exit_code: int, validation_valid: bool) -> str:
    if not validation_valid:
        return "skipped_invalid_export"
    if exit_code != 0:
        return "process_failed"

    eligible_instance_count = cast(int, run_summary["eligible_instance_count"])
    completed_instance_count = cast(int, run_summary["completed_instance_count"])
    status_counts = cast(dict[str, int], run_summary["status_counts"])
    parse_errors = cast(list[str], run_summary["parse_errors"])

    if parse_errors:
        return "result_parse_error"
    if eligible_instance_count == 0:
        return "skipped_by_threshold"
    if completed_instance_count < eligible_instance_count:
        return "incomplete"
    if status_counts.get("error", 0) > 0 or status_counts.get("failed", 0) > 0:
        return "completed_with_errors"
    if status_counts.get("timeout", 0) > 0:
        return "completed_with_timeouts"
    return "completed"


def _default_output_dir(repo_root: Path) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return repo_root / "artifacts" / "generated" / "benchmark_campaign" / stamp


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _relative_to(root: Path, path: Path) -> str:
    return str(path.resolve().relative_to(root.resolve()))


def render_campaign_markdown(summary: dict[str, object]) -> str:
    aggregate = cast(dict[str, object], summary["aggregate"])
    run_status_counts = cast(dict[str, int], aggregate["run_status_counts"])
    result_status_counts = cast(dict[str, int], aggregate["result_status_counts"])
    lines = [
        "# Benchmark Campaign Summary",
        "",
        f"- Export root: `{summary['export_root']}`",
        f"- Downstream source root: `{summary['lcn_source_root']}`",
        f"- Runner script: `{summary['runner_script']}`",
        f"- Algorithms: `{', '.join(cast(list[str], summary['algorithms']))}`",
        f"- Started: `{summary['started_at']}`",
        f"- Finished: `{summary['finished_at']}`",
        f"- Duration (s): `{summary['duration_seconds']}`",
        "",
        "## Aggregate",
        "",
        f"- Benchmarks discovered: `{summary['benchmark_count']}`",
        f"- Runs attempted: `{summary['run_count']}`",
        f"- Run status counts: `{json.dumps(run_status_counts, sort_keys=True)}`",
        f"- Result status counts: `{json.dumps(result_status_counts, sort_keys=True)}`",
        "",
        "## Runs",
        "",
        "| Benchmark | Algorithm | Run Status | Exit | Eligible | Completed | Missing | Result Status Counts | Summary |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]

    for benchmark in cast(list[dict[str, object]], summary["benchmarks"]):
        for run in cast(list[dict[str, object]], benchmark["runs"]):
            result_summary = cast(dict[str, object], run["result_summary"])
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(benchmark["benchmark_name"]),
                        str(run["algorithm"]),
                        str(run["run_status"]),
                        str(run["exit_code"]),
                        str(result_summary["eligible_instance_count"]),
                        str(result_summary["completed_instance_count"]),
                        str(result_summary["missing_instance_count"]),
                        "`" + json.dumps(cast(dict[str, int], result_summary["status_counts"]), sort_keys=True) + "`",
                        f"`{run['summary_path']}`",
                    ]
                )
                + " |"
            )

    lines.append("")
    return "\n".join(lines)


def run_benchmark_campaign(
    *,
    export_root: str | Path,
    lcn_source_root: str | Path,
    runner_script: str | Path,
    output_dir: str | Path | None = None,
    algorithms: Sequence[str] | None = None,
    selected_benchmarks: Sequence[str] | None = None,
    time_limit: float | None = 180.0,
    verbosity: int = 1,
    exact_threshold: int = 15,
    allow_resume: bool = False,
    stop_on_error: bool = False,
    extra_args: Sequence[str] = (),
) -> dict[str, object]:
    repo_root = Path(__file__).resolve().parents[2]
    campaign_root = Path(output_dir).resolve() if output_dir is not None else _default_output_dir(repo_root)
    validations_root = campaign_root / "validation"
    logs_root = campaign_root / "logs"
    results_root = campaign_root / "results"
    for directory in (campaign_root, validations_root, logs_root, results_root):
        directory.mkdir(parents=True, exist_ok=True)

    reserved_args = {"--algorithms", "--benchmark", "--output-dir", "--lcn-source-root", "--allow-resume"}
    for item in extra_args:
        key = item.split("=", 1)[0]
        if key in reserved_args:
            raise ValueError(f"{key} is managed by run_benchmark_campaign and cannot be passed through via extra_args")

    runner_path = Path(runner_script).resolve()
    if not runner_path.exists():
        raise FileNotFoundError(f"Missing runner script: {runner_path}")

    downstream_root = Path(lcn_source_root).resolve()
    if not downstream_root.exists():
        raise FileNotFoundError(f"Missing downstream source root: {downstream_root}")

    discovered_benchmarks = discover_exported_benchmarks(export_root)
    if selected_benchmarks:
        selected = set(selected_benchmarks)
        discovered_benchmarks = [benchmark for benchmark in discovered_benchmarks if benchmark.benchmark_name in selected]
    if not discovered_benchmarks:
        raise ValueError("No exported benchmarks matched the requested selection.")

    selected_algorithms = list(algorithms) if algorithms is not None else discover_downstream_algorithms(downstream_root)
    if not selected_algorithms:
        raise ValueError("No downstream algorithms were selected.")

    started_at = _iso_timestamp()
    campaign_start = time.perf_counter()

    bench_reports: list[dict[str, object]] = []
    aggregate_run_status_counts: Counter[str] = Counter()
    aggregate_result_status_counts: Counter[str] = Counter()
    aggregate_exit_code_counts: Counter[str] = Counter()

    for benchmark in discovered_benchmarks:
        validation_report = validate_exported_benchmark(benchmark.root)
        validation_path = validations_root / f"{benchmark.benchmark_name}.validation.json"
        _write_json(validation_path, validation_report)
        validation_valid = bool(validation_report["valid"])

        benchmark_log_root = logs_root / benchmark.benchmark_name
        benchmark_log_root.mkdir(parents=True, exist_ok=True)

        runs: list[dict[str, object]] = []
        for algorithm in selected_algorithms:
            benchmark_alias = _sanitize_name(f"{benchmark.benchmark_name}__{algorithm}")
            stdout_path = benchmark_log_root / f"{algorithm}.stdout.log"
            stderr_path = benchmark_log_root / f"{algorithm}.stderr.log"
            command_path = benchmark_log_root / f"{algorithm}.command.json"
            summary_path = benchmark_log_root / f"{algorithm}.summary.json"

            command = [
                *_runner_command_prefix(runner_path),
                str(benchmark.experiment_input_dir),
                "--lcn-source-root",
                str(downstream_root),
                "--output-dir",
                str(results_root),
                "--benchmark",
                benchmark_alias,
                "--algorithms",
                algorithm,
                "--verbosity",
                str(verbosity),
            ]
            if time_limit is not None:
                command.extend(["--time-limit", str(time_limit)])
            if allow_resume:
                command.append("--allow-resume")
            command.extend(extra_args)

            _write_json(
                command_path,
                {
                    "benchmark_name": benchmark.benchmark_name,
                    "benchmark_alias": benchmark_alias,
                    "algorithm": algorithm,
                    "command": command,
                    "shell_command": shlex.join(command),
                },
            )

            exit_code = 0
            duration_seconds = 0.0
            if validation_valid:
                run_start = time.perf_counter()
                with stdout_path.open("w", encoding="utf-8") as stdout_handle, stderr_path.open(
                    "w", encoding="utf-8"
                ) as stderr_handle:
                    completed = subprocess.run(
                        command,
                        check=False,
                        stdout=stdout_handle,
                        stderr=stderr_handle,
                        text=True,
                    )
                exit_code = int(completed.returncode)
                duration_seconds = round(time.perf_counter() - run_start, 4)
            else:
                stdout_path.write_text("", encoding="utf-8")
                stderr_path.write_text("Skipped because export validation failed.\n", encoding="utf-8")

            result_file = results_root / benchmark_alias / f"{algorithm}.jsonl"
            result_summary = summarize_result_file(
                result_file=result_file,
                instance_paths=benchmark.instance_paths,
                algorithm=algorithm,
                exact_threshold=exact_threshold,
            )
            run_status = _overall_run_status(result_summary, exit_code=exit_code, validation_valid=validation_valid)

            run_report = {
                "benchmark_name": benchmark.benchmark_name,
                "benchmark_alias": benchmark_alias,
                "algorithm": algorithm,
                "exit_code": exit_code,
                "duration_seconds": duration_seconds,
                "run_status": run_status,
                "command_path": _relative_to(campaign_root, command_path),
                "stdout_log": _relative_to(campaign_root, stdout_path),
                "stderr_log": _relative_to(campaign_root, stderr_path),
                "summary_path": _relative_to(campaign_root, summary_path),
                "result_summary": result_summary,
            }
            _write_json(summary_path, run_report)
            runs.append(run_report)

            aggregate_run_status_counts[run_status] += 1
            aggregate_exit_code_counts[str(exit_code)] += 1
            for status, count in cast(dict[str, int], result_summary["status_counts"]).items():
                aggregate_result_status_counts[status] += count

            if stop_on_error and (exit_code != 0 or run_status not in {"completed", "completed_with_timeouts", "skipped_by_threshold"}):
                break

        bench_reports.append(
            {
                "benchmark_name": benchmark.benchmark_name,
                "benchmark_root": str(benchmark.root),
                "experiment_input_dir": str(benchmark.experiment_input_dir),
                "instance_count": len(benchmark.instance_paths),
                "validation_path": _relative_to(campaign_root, validation_path),
                "validation_valid": validation_valid,
                "runs": runs,
            }
        )
        if stop_on_error and runs:
            last_run = runs[-1]
            if cast(int, last_run["exit_code"]) != 0 or str(last_run["run_status"]) not in {
                "completed",
                "completed_with_timeouts",
                "skipped_by_threshold",
            }:
                break

    duration_seconds = round(time.perf_counter() - campaign_start, 4)
    summary = {
        "campaign_root": str(campaign_root),
        "export_root": str(Path(export_root).resolve()),
        "lcn_source_root": str(downstream_root),
        "runner_script": str(runner_path),
        "algorithms": selected_algorithms,
        "benchmark_selection": list(selected_benchmarks or []),
        "time_limit": time_limit,
        "verbosity": verbosity,
        "exact_threshold": exact_threshold,
        "allow_resume": allow_resume,
        "started_at": started_at,
        "finished_at": _iso_timestamp(),
        "duration_seconds": duration_seconds,
        "benchmark_count": len(bench_reports),
        "run_count": sum(len(cast(list[dict[str, object]], benchmark["runs"])) for benchmark in bench_reports),
        "aggregate": {
            "run_status_counts": dict(sorted(aggregate_run_status_counts.items())),
            "result_status_counts": dict(sorted(aggregate_result_status_counts.items())),
            "exit_code_counts": dict(sorted(aggregate_exit_code_counts.items())),
        },
        "benchmarks": bench_reports,
    }
    typed_summary = cast(dict[str, object], summary)
    _write_json(campaign_root / "summary.json", typed_summary)
    (campaign_root / "summary.md").write_text(render_campaign_markdown(typed_summary) + "\n", encoding="utf-8")
    return typed_summary


__all__ = [
    "ExportedBenchmark",
    "discover_downstream_algorithms",
    "discover_exported_benchmarks",
    "render_campaign_markdown",
    "run_benchmark_campaign",
    "summarize_result_file",
]