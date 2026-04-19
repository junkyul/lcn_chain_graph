from __future__ import annotations

import json
from pathlib import Path

from lcn_chain_graph.evaluations import build_evaluations_catalog


def _write_jsonl(file_path: Path, payloads: list[dict[str, object]]) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8") as handle:
        for payload in payloads:
            handle.write(json.dumps(payload) + "\n")


def test_build_evaluations_catalog_groups_results_by_benchmark_and_tier(tmp_path: Path) -> None:
    benchmarks_root = tmp_path / "benchmarks"
    (benchmarks_root / "main_release" / "benchmark_scaling_directions").mkdir(parents=True)
    (benchmarks_root / "smoke_debug" / "supreme_court_judicial_power_smoke").mkdir(parents=True)

    results_root = tmp_path / "results"
    _write_jsonl(
        results_root / "benchmark_scaling_directions" / "ariel.jsonl",
        [
            {
                "algorithm": "ariel",
                "status": "ok",
                "graph_type": "benchmark_scaling_directions",
                "benchmark": "benchmark_scaling_directions",
            }
        ],
    )
    _write_jsonl(
        results_root / "smoke_precision_regression" / "ibp.jsonl",
        [
            {
                "algorithm": "ibp",
                "status": "ok",
                "graph_type": "supreme_court_judicial_power_smoke",
                "benchmark": "smoke_precision_regression",
            }
        ],
    )
    (results_root / "alarm_all_example").mkdir(parents=True)
    (results_root / "alarm_all_example" / "approxlp.jsonl").write_text("", encoding="utf-8")

    output_root = benchmarks_root / "evaluations"
    summary = build_evaluations_catalog(
        results_root=results_root,
        benchmarks_root=benchmarks_root,
        output_root=output_root,
    )

    assert summary["benchmark_count"] == 3
    assert summary["run_count"] == 3
    assert (output_root / "README.md").exists()
    assert (output_root / "index.json").exists()

    main_summary = json.loads(
        (output_root / "main_release" / "benchmark_scaling_directions" / "benchmark_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert main_summary["tier"] == "main_release"
    assert main_summary["run_count"] == 1
    assert main_summary["status_counts"] == {"ok": 1}
    assert (output_root / "main_release" / "benchmark_scaling_directions" / "runs" / "benchmark_scaling_directions" / "ariel.jsonl").exists()

    smoke_summary = json.loads(
        (output_root / "smoke_debug" / "supreme_court_judicial_power_smoke" / "benchmark_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert smoke_summary["tier"] == "smoke_debug"
    assert smoke_summary["runs"][0]["inferred_from"] == "graph_type"

    ad_hoc_summary = json.loads(
        (output_root / "ad_hoc" / "alarm_all_example" / "benchmark_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert ad_hoc_summary["tier"] == "ad_hoc"
    assert ad_hoc_summary["runs"][0]["nonempty_algorithm_files"] == 0
    assert ad_hoc_summary["runs"][0]["total_records"] == 0