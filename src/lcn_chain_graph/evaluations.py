from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any


_BENCHMARK_TIERS = ("main_release", "supplemental_reference", "smoke_debug")
_AD_HOC_TIER = "ad_hoc"


def _read_jsonl_entries(file_path: Path) -> list[dict[str, Any]]:
    if not file_path.exists() or file_path.stat().st_size == 0:
        return []

    entries: list[dict[str, Any]] = []
    with file_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            payload = json.loads(stripped)
            if not isinstance(payload, dict):
                raise ValueError(f"Expected JSON object in {file_path}:{line_number}")
            entries.append(payload)
    return entries


def _discover_checked_in_benchmarks(benchmarks_root: Path) -> dict[str, dict[str, str]]:
    benchmark_index: dict[str, dict[str, str]] = {}
    for tier_name in _BENCHMARK_TIERS:
        tier_root = benchmarks_root / tier_name
        if not tier_root.is_dir():
            continue
        for benchmark_dir in sorted(path for path in tier_root.iterdir() if path.is_dir()):
            benchmark_index[benchmark_dir.name] = {
                "tier": tier_name,
                "bundle_path": str(benchmark_dir.relative_to(benchmarks_root)),
            }
    return benchmark_index


def _infer_benchmark_id_from_run_name(run_name: str, known_benchmark_ids: set[str]) -> tuple[str, str]:
    if run_name in known_benchmark_ids:
        return run_name, "run_name"

    for benchmark_id in sorted(known_benchmark_ids, key=len, reverse=True):
        if benchmark_id in run_name:
            return benchmark_id, "run_name_contains"

    heuristics: list[tuple[str, tuple[str, ...]]] = [
        ("supreme_court_judicial_power_credal_source_comparison", ("credal_source_comparison",)),
        ("supreme_court_judicial_power_release_comparison", ("release_comparison",)),
        ("supreme_court_judicial_power_source_variants", ("source_variants",)),
        ("supreme_court_judicial_power_xmrf_smoke", ("xmrf_smoke",)),
        (
            "supreme_court_judicial_power_smoke",
            (
                "smoke_highs_solver",
                "smoke_precision_regression",
                "smoke_verbose",
                "judicial_power_smoke",
                "smoke",
            ),
        ),
        (
            "supreme_court_judicial_power_dual_source_credal",
            ("dual_source",),
        ),
        (
            "supreme_court_judicial_power_variants",
            ("realistic_variants", "point_only", "judicial_power_variants"),
        ),
        ("benchmark_scaling_directions", ("benchmark_scaling_directions",)),
        ("paper_scaling_directions", ("paper_scaling_directions",)),
        ("alarm_all_example", ("alarm_all_example",)),
    ]

    lowered_run_name = run_name.lower()
    for benchmark_id, aliases in heuristics:
        if any(alias in lowered_run_name for alias in aliases):
            return benchmark_id, "heuristic"

    return run_name, "fallback_run_name"


def _infer_benchmark_id(
    *,
    run_name: str,
    algorithm_entries: dict[str, list[dict[str, Any]]],
    known_benchmark_ids: set[str],
) -> tuple[str, str]:
    graph_types = sorted(
        {
            graph_type
            for entries in algorithm_entries.values()
            for entry in entries
            for graph_type in [entry.get("graph_type")]
            if isinstance(graph_type, str) and graph_type
        }
    )
    if len(graph_types) == 1:
        return graph_types[0], "graph_type"
    if len(graph_types) > 1:
        return graph_types[0], "graph_type_multiple"

    return _infer_benchmark_id_from_run_name(run_name, known_benchmark_ids)


def _write_json(file_path: Path, payload: dict[str, Any]) -> None:
    file_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _format_status_counts(status_counts: dict[str, int]) -> str:
    if not status_counts:
        return "no entries"
    return ", ".join(f"{status}={count}" for status, count in sorted(status_counts.items()))


def _build_run_summary(
    *,
    run_dir: Path,
    benchmark_id: str,
    tier: str,
    inferred_from: str,
    benchmark_bundle_path: str | None,
    benchmarks_root: Path,
) -> dict[str, Any]:
    algorithm_files = sorted(path for path in run_dir.glob("*.jsonl") if path.is_file())
    algorithm_entries = {path.stem: _read_jsonl_entries(path) for path in algorithm_files}

    algorithms: list[dict[str, Any]] = []
    combined_status_counts: Counter[str] = Counter()
    total_records = 0
    nonempty_files = 0
    for algorithm_name, entries in algorithm_entries.items():
        status_counts = Counter(
            status
            for entry in entries
            for status in [entry.get("status")]
            if isinstance(status, str) and status
        )
        combined_status_counts.update(status_counts)
        total_records += len(entries)
        if entries:
            nonempty_files += 1
        algorithms.append(
            {
                "algorithm": algorithm_name,
                "entry_count": len(entries),
                "status_counts": dict(sorted(status_counts.items())),
                "source_file": str(run_dir.name + "/" + f"{algorithm_name}.jsonl"),
            }
        )

    run_summary = {
        "run_name": run_dir.name,
        "benchmark_id": benchmark_id,
        "tier": tier,
        "inferred_from": inferred_from,
        "source_run_dir": str(run_dir),
        "benchmark_bundle_path": benchmark_bundle_path,
        "copied_from_results_root": str(run_dir.relative_to(benchmarks_root.parent)),
        "algorithm_count": len(algorithms),
        "nonempty_algorithm_files": nonempty_files,
        "total_records": total_records,
        "status_counts": dict(sorted(combined_status_counts.items())),
        "algorithms": algorithms,
    }
    return run_summary


def _render_top_level_readme(benchmark_summaries: list[dict[str, Any]]) -> str:
    lines = [
        "# Benchmark Evaluations",
        "",
        "This folder groups the tracked algorithm execution outputs under `results/` by benchmark id.",
        "",
        "Layout:",
        "",
        "- `main_release/`, `supplemental_reference/`, `smoke_debug/`: runs for checked-in benchmark bundles.",
        "- `ad_hoc/`: experimental or non-library runs that do not map to a checked-in benchmark bundle.",
        "- Each benchmark folder contains copied `*.jsonl` result files under `runs/<run-name>/` plus JSON and Markdown summaries.",
        "",
        "Refresh this catalog with:",
        "",
        "```bash",
        "bash scripts/refresh_repo_evaluations.sh",
        "```",
        "",
    ]

    grouped: dict[str, list[dict[str, Any]]] = {tier: [] for tier in (*_BENCHMARK_TIERS, _AD_HOC_TIER)}
    for summary in benchmark_summaries:
        grouped.setdefault(summary["tier"], []).append(summary)

    tier_titles = {
        "main_release": "Main Release",
        "supplemental_reference": "Supplemental Reference",
        "smoke_debug": "Smoke Debug",
        "ad_hoc": "Ad Hoc",
    }
    for tier_name in (*_BENCHMARK_TIERS, _AD_HOC_TIER):
        items = grouped.get(tier_name, [])
        if not items:
            continue
        lines.extend(
            [
                f"## {tier_titles[tier_name]}",
                "",
                "| Benchmark | Runs | Algorithms | Status Counts |",
                "| --- | ---: | --- | --- |",
            ]
        )
        for item in sorted(items, key=lambda payload: str(payload["benchmark_id"])):
            algorithms = ", ".join(item["algorithms"]) if item["algorithms"] else "none"
            status_text = _format_status_counts(item["status_counts"])
            lines.append(
                f"| [{item['benchmark_id']}]({tier_name}/{item['benchmark_id']}/README.md) | {item['run_count']} | {algorithms} | {status_text} |"
            )
        lines.append("")

    return "\n".join(lines) + "\n"


def _render_benchmark_readme(summary: dict[str, Any]) -> str:
    bundle_line = (
        f"Checked-in bundle: `../../{summary['benchmark_bundle_path']}`"
        if summary["benchmark_bundle_path"]
        else "Checked-in bundle: none (ad hoc or unresolved run group)"
    )
    lines = [
        f"# {summary['benchmark_id']} Evaluations",
        "",
        bundle_line,
        f"Tier: `{summary['tier']}`",
        "",
        "| Run | Algorithms | Non-empty Files | Records | Status Counts | Inferred From |",
        "| --- | --- | ---: | ---: | --- | --- |",
    ]
    for run in summary["runs"]:
        algorithm_names = ", ".join(algorithm["algorithm"] for algorithm in run["algorithms"]) or "none"
        lines.append(
            f"| [{run['run_name']}](runs/{run['run_name']}/run_summary.json) | {algorithm_names} | {run['nonempty_algorithm_files']} | {run['total_records']} | {_format_status_counts(run['status_counts'])} | {run['inferred_from']} |"
        )
    lines.append("")
    return "\n".join(lines) + "\n"


def build_evaluations_catalog(
    *,
    results_root: Path,
    benchmarks_root: Path,
    output_root: Path,
) -> dict[str, Any]:
    benchmark_index = _discover_checked_in_benchmarks(benchmarks_root)
    known_benchmark_ids = set(benchmark_index)

    if output_root.exists():
        shutil.rmtree(output_root)
    output_root.mkdir(parents=True, exist_ok=True)

    run_summaries_by_benchmark: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for run_dir in sorted(path for path in results_root.iterdir() if path.is_dir()):
        algorithm_files = sorted(path for path in run_dir.glob("*.jsonl") if path.is_file())
        if not algorithm_files:
            continue
        algorithm_entries = {path.stem: _read_jsonl_entries(path) for path in algorithm_files}
        benchmark_id, inferred_from = _infer_benchmark_id(
            run_name=run_dir.name,
            algorithm_entries=algorithm_entries,
            known_benchmark_ids=known_benchmark_ids,
        )
        benchmark_meta = benchmark_index.get(benchmark_id)
        tier = benchmark_meta["tier"] if benchmark_meta else _AD_HOC_TIER
        benchmark_bundle_path = benchmark_meta["bundle_path"] if benchmark_meta else None

        run_summary = _build_run_summary(
            run_dir=run_dir,
            benchmark_id=benchmark_id,
            tier=tier,
            inferred_from=inferred_from,
            benchmark_bundle_path=benchmark_bundle_path,
            benchmarks_root=benchmarks_root,
        )

        run_output_dir = output_root / tier / benchmark_id / "runs" / run_dir.name
        run_output_dir.mkdir(parents=True, exist_ok=True)
        for algorithm_file in algorithm_files:
            shutil.copy2(algorithm_file, run_output_dir / algorithm_file.name)
        _write_json(run_output_dir / "run_summary.json", run_summary)
        run_summaries_by_benchmark.setdefault((tier, benchmark_id), []).append(run_summary)

    benchmark_summaries: list[dict[str, Any]] = []
    for (tier, benchmark_id), runs in sorted(run_summaries_by_benchmark.items()):
        aggregate_algorithms = sorted(
            {
                algorithm["algorithm"]
                for run in runs
                for algorithm in run["algorithms"]
            }
        )
        aggregate_status_counts: Counter[str] = Counter()
        for run in runs:
            aggregate_status_counts.update(run["status_counts"])

        benchmark_meta = benchmark_index.get(benchmark_id)
        summary = {
            "benchmark_id": benchmark_id,
            "tier": tier,
            "benchmark_bundle_path": benchmark_meta["bundle_path"] if benchmark_meta else None,
            "run_count": len(runs),
            "algorithms": aggregate_algorithms,
            "status_counts": dict(sorted(aggregate_status_counts.items())),
            "runs": sorted(runs, key=lambda payload: str(payload["run_name"])),
        }
        benchmark_output_dir = output_root / tier / benchmark_id
        _write_json(benchmark_output_dir / "benchmark_summary.json", summary)
        (benchmark_output_dir / "README.md").write_text(
            _render_benchmark_readme(summary),
            encoding="utf-8",
        )
        benchmark_summaries.append(summary)

    index_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "results_root": str(results_root),
        "benchmarks_root": str(benchmarks_root),
        "output_root": str(output_root),
        "benchmark_count": len(benchmark_summaries),
        "run_count": sum(summary["run_count"] for summary in benchmark_summaries),
        "benchmarks": benchmark_summaries,
    }
    _write_json(output_root / "index.json", index_payload)
    (output_root / "README.md").write_text(
        _render_top_level_readme(benchmark_summaries),
        encoding="utf-8",
    )
    return index_payload