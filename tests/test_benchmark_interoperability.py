from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from typing import cast

from lcn_chain_graph.cli import main
from lcn_chain_graph import (
    compare_path_with_downstream_lcn,
    export_bundles_to_lcn_benchmark_layout,
    get_benchmark_family,
    validate_exported_benchmark,
)
from lcn_chain_graph.interoperability import (
    apply_recommended_run_experiment_args,
    recommended_run_experiment_algorithms,
)
from tests.test_supreme_court_converter import _disable_saved_source_gate, _fake_artifacts


FIXTURE_LCN_SOURCE_ROOT = Path(__file__).parent / "fixtures" / "fake_downstream_lcn"


def _build_fake_run_experiment_root(tmp_path: Path) -> Path:
    root = tmp_path / "fake_lcn"
    experiments_dir = root / "experiments"
    experiments_dir.mkdir(parents=True)
    run_experiment = experiments_dir / "run_experiment.py"
    run_experiment.write_text(
        """
import argparse
import json
import os
from pathlib import Path


parser = argparse.ArgumentParser()
parser.add_argument("--input-dir")
parser.add_argument("--output-dir")
parser.add_argument("--benchmark")
parser.add_argument("--algorithms", nargs="+")
args, extra = parser.parse_known_args()

capture_path = Path(os.environ["FAKE_RUN_EXPERIMENT_CAPTURE"])
capture_path.write_text(
    json.dumps(
        {
            "argv": os.sys.argv[1:],
            "input_dir": args.input_dir,
            "output_dir": args.output_dir,
            "benchmark": args.benchmark,
            "algorithms": args.algorithms,
            "extra": extra,
        },
        indent=2,
    )
    + "\\n",
    encoding="utf-8",
)

bench_dir = Path(args.output_dir) / args.benchmark
bench_dir.mkdir(parents=True, exist_ok=True)
for algorithm in args.algorithms or []:
    (bench_dir / f"{algorithm}.jsonl").write_text('{"instance":"fake"}\\n', encoding="utf-8")
""".strip()
        + "\n",
        encoding="utf-8",
    )
    return root


def _build_fake_ipopt_bin(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "fake_bin"
    bin_dir.mkdir(parents=True)
    ipopt = bin_dir / "ipopt"
    ipopt.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    ipopt.chmod(0o755)
    return bin_dir


def test_export_bundles_to_lcn_benchmark_layout_writes_manifest_and_support_files(tmp_path: Path) -> None:
    family = get_benchmark_family("alarm_response")
    bundle = family.instantiate(seed=96)

    benchmark_dir = export_bundles_to_lcn_benchmark_layout(
        bundles=(bundle,),
        output_root=tmp_path,
        benchmark_name="alarm_manifest_export",
    )

    manifest = json.loads((benchmark_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))
    assert manifest["benchmark_name"] == "alarm_manifest_export"
    assert manifest["benchmark_root"] == "."
    assert manifest["export_format"] == {
        "name": "lcn_solver_benchmark_bundle",
        "version": 1,
        "portable": True,
    }
    assert manifest["lcn_input_dir"] == "lcn"
    assert manifest["experiment_input_dir"] == "benchmarks/alarm_manifest_export"
    assert manifest["recommended_run_experiment"]["algorithms"] == ["ariel"]
    assert manifest["entry_points"]["portable_runner"]["path"] == "run_benchmark.py"
    assert manifest["documentation"]["shared_readme"] == "README.md"
    assert manifest["instance_count"] == 1

    instance = manifest["instances"][0]
    assert instance["lcn_file_name"] == "alarm_manifest_export_n5_1.lcn"
    assert instance["source_instance_name"] == "alarm_response_seed0096"
    assert instance["source_family_id"] == "alarm_response"

    lcn_path = benchmark_dir / instance["lcn_relative_path"]
    experiment_input_path = benchmark_dir / instance["experiment_lcn_relative_path"]
    metadata_path = benchmark_dir / instance["metadata_relative_path"]
    scenario_path = benchmark_dir / instance["scenario_relative_path"]
    report_path = benchmark_dir / instance["structural_report_relative_path"]
    runner_path = benchmark_dir / manifest["entry_points"]["portable_runner"]["path"]
    readme_path = benchmark_dir / manifest["documentation"]["shared_readme"]

    assert lcn_path.exists()
    assert experiment_input_path.exists()
    assert metadata_path.exists()
    assert scenario_path.exists()
    assert report_path.exists()
    assert runner_path.exists()
    assert readme_path.exists()
    assert experiment_input_path.read_text(encoding="utf-8") == lcn_path.read_text(encoding="utf-8")
    assert "python run_benchmark.py --lcn-source-root /path/to/LCN" in readme_path.read_text(encoding="utf-8")

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["benchmark_family"] == "alarm_response"
    assert report["is_chain_graph"] is True
    assert report["has_compound_parent_components"] is False
    assert instance["downstream_algorithm_guidance"]["recommended_algorithms"] == ["ariel"]


def test_export_bundles_to_lcn_benchmark_layout_keeps_manifest_root_path_stable(
    tmp_path: Path,
    monkeypatch,
) -> None:
    family = get_benchmark_family("alarm_response")
    bundle = family.instantiate(seed=97)

    monkeypatch.chdir(tmp_path)
    relative_dir = export_bundles_to_lcn_benchmark_layout(
        bundles=(bundle,),
        output_root="relative_export_root",
        benchmark_name="alarm_relative_export",
    )
    absolute_dir = export_bundles_to_lcn_benchmark_layout(
        bundles=(bundle,),
        output_root=tmp_path / "absolute_export_root",
        benchmark_name="alarm_absolute_export",
    )

    relative_manifest = json.loads((relative_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))
    absolute_manifest = json.loads((absolute_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))

    assert relative_manifest["benchmark_root"] == "."
    assert absolute_manifest["benchmark_root"] == "."


def test_cli_export_lcn_benchmark_from_suite_creates_codes_lcn_friendly_layout(tmp_path: Path) -> None:
    output_root = tmp_path / "compat_export"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--suite-id",
                "benchmark_scaling_directions",
                "--output-dir",
                str(output_root),
            ]
        )
        == 0
    )

    benchmark_dir = output_root / "benchmark_scaling_directions"
    manifest = json.loads((benchmark_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))
    lcn_dir = benchmark_dir / "lcn"
    experiment_input_dir = benchmark_dir / "benchmarks" / "benchmark_scaling_directions"

    assert manifest["benchmark_name"] == "benchmark_scaling_directions"
    assert manifest["benchmark_root"] == "."
    assert manifest["instance_count"] == 2
    assert manifest["experiment_input_dir"] == "benchmarks/benchmark_scaling_directions"
    assert manifest["recommended_run_experiment"]["algorithms"] == ["ariel"]
    assert manifest["downstream_algorithm_guidance"]["has_compound_parent_components"] is True
    assert sorted(path.name for path in lcn_dir.iterdir()) == [
        "benchmark_scaling_directions_n24_2.lcn",
        "benchmark_scaling_directions_n32_1.lcn",
    ]
    assert sorted(path.name for path in experiment_input_dir.iterdir()) == [
        "benchmark_scaling_directions_n24_2.lcn",
        "benchmark_scaling_directions_n32_1.lcn",
    ]
    assert [instance["source_family_id"] for instance in manifest["instances"]] == [
        "alarm_cascade",
        "clinic_referral_chain",
    ]
    assert manifest["instances"][1]["downstream_algorithm_guidance"]["recommended_algorithms"] == ["ariel"]


def test_export_lcn_benchmark_deduplicates_repeated_family_ids(tmp_path: Path) -> None:
    output_root = tmp_path / "duplicate_family_export"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--suite-id",
                "maintenance_scaling",
                "--output-dir",
                str(output_root),
            ]
        )
        == 0
    )

    benchmark_dir = output_root / "maintenance_scaling"
    manifest = json.loads((benchmark_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))
    report = validate_exported_benchmark(benchmark_dir)

    assert manifest["family_ids"] == ["maintenance_escalation"]
    assert manifest["instance_count"] == 3
    assert [instance["source_family_id"] for instance in manifest["instances"]] == [
        "maintenance_escalation",
        "maintenance_escalation",
        "maintenance_escalation",
    ]
    assert report["valid"] is True
    assert report["instance_count"] == 3


def test_export_lcn_benchmark_promotes_supreme_court_controls_into_manifest(
    monkeypatch,
    tmp_path: Path,
) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_compat_export"
    assert (
        main(
            [
                "export-lcn-benchmark",
                "--suite-id",
                "supreme_court_judicial_power_source_variants",
                "--output-dir",
                str(output_root),
            ]
        )
        == 0
    )

    benchmark_dir = output_root / "supreme_court_judicial_power_source_variants"
    manifest = json.loads((benchmark_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))
    report = validate_exported_benchmark(benchmark_dir)

    assert manifest["suite_id"] == "supreme_court_judicial_power_source_variants"
    assert manifest["suite_title"] == "Supreme Court Judicial Power Source Variants"
    assert manifest["problem_category"]["track_id"] == "supreme_court_comparison_track"
    assert manifest["problem_category"]["category_id"] == "source_comparison"
    assert manifest["instance_count"] == 2
    assert manifest["instances"][0]["benchmark_controls"]["scope_policy"]["scope_mode"] == "full_nine_justice"
    assert manifest["instances"][0]["benchmark_controls"]["source_policy"]["parameter_source"] == "hiton"
    assert manifest["instances"][1]["benchmark_controls"]["source_policy"]["parameter_source"] == "xmrf"
    assert manifest["instances"][0]["benchmark_controls"]["uncertainty_policy"]["representation"] == (
        "single_source_credal_interval"
    )
    assert manifest["instances"][0]["benchmark_controls"]["uncertainty_policy"]["uncertainty_scale"] == 1.25
    assert report["valid"] is True


def test_export_lcn_benchmark_keeps_supreme_court_release_category_in_manifest(
    monkeypatch,
    tmp_path: Path,
) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_release_category_export"
    assert (
        main(
            [
                "export-lcn-benchmark",
                "--suite-id",
                "supreme_court_judicial_power_release_comparison",
                "--output-dir",
                str(output_root),
            ]
        )
        == 0
    )

    benchmark_dir = output_root / "supreme_court_judicial_power_release_comparison"
    manifest = json.loads((benchmark_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))
    report = validate_exported_benchmark(benchmark_dir)

    assert manifest["suite_id"] == "supreme_court_judicial_power_release_comparison"
    assert manifest["suite_title"] == "Supreme Court Judicial Power Release Comparison"
    assert manifest["problem_category"]["track_id"] == "supreme_court_comparison_track"
    assert manifest["problem_category"]["category_id"] == "release_comparison"
    assert manifest["problem_category"]["display_order"] == 2
    assert manifest["instance_count"] == 3
    assert manifest["instances"][2]["benchmark_controls"]["source_policy"]["source_mode"] == "dual_source"
    assert report["valid"] is True


def test_export_lcn_benchmark_family_accepts_supreme_court_scope_override(
    monkeypatch,
    tmp_path: Path,
) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_family_export"
    assert (
        main(
            [
                "export-lcn-benchmark",
                "--family-id",
                "supreme_court_judicial_power",
                "--output-dir",
                str(output_root),
                "--instance-parameter",
                "variant=point",
                "--instance-parameter",
                "scope_profile=smoke",
                "--instance-parameter",
                "query_profile=smoke_vote_patterns",
            ]
        )
        == 0
    )

    benchmark_dir = output_root / "supreme_court_judicial_power"
    manifest = json.loads((benchmark_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))
    report = validate_exported_benchmark(benchmark_dir)

    assert manifest["instance_count"] == 1
    assert manifest["instances"][0]["source_instance_name"] == "supreme_court_judicial_power_scope_smoke_point_seed0000"
    assert manifest["instances"][0]["instance_parameters"] == {
        "variant": "point",
        "parameter_source": "hiton",
        "scope_profile": "smoke",
        "query_profile": "smoke_vote_patterns",
    }
    assert manifest["instances"][0]["benchmark_controls"]["scope_policy"]["scope_mode"] == (
        "reduced_smoke_three_justice"
    )
    assert manifest["instances"][0]["benchmark_controls"]["query_policy"]["query_family"] == (
        "smoke_vote_patterns"
    )
    assert report["valid"] is True


def test_export_lcn_benchmark_family_accepts_dual_source_supreme_court_scope_override(
    monkeypatch,
    tmp_path: Path,
) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_dual_source_family_export"
    assert (
        main(
            [
                "export-lcn-benchmark",
                "--family-id",
                "supreme_court_judicial_power_dual_source_credal",
                "--output-dir",
                str(output_root),
                "--instance-parameter",
                "scope_profile=smoke",
                "--instance-parameter",
                "query_profile=smoke_vote_patterns",
            ]
        )
        == 0
    )

    benchmark_dir = output_root / "supreme_court_judicial_power_dual_source_credal"
    manifest = json.loads((benchmark_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))
    report = validate_exported_benchmark(benchmark_dir)

    assert manifest["instance_count"] == 1
    assert manifest["instances"][0]["source_instance_name"] == (
        "supreme_court_judicial_power_dual_source_credal_scope_smoke_pooled_seed0000"
    )
    assert manifest["instances"][0]["instance_parameters"] == {
        "graph_policy": "union",
        "interval_policy": "pooled_bootstrap_quantiles",
        "parameter_sources": ["hiton", "xmrf"],
        "scope_profile": "smoke",
        "query_profile": "smoke_vote_patterns",
    }
    assert manifest["instances"][0]["benchmark_controls"]["scope_policy"]["scope_mode"] == (
        "reduced_smoke_three_justice"
    )
    assert manifest["instances"][0]["benchmark_controls"]["source_policy"]["source_mode"] == "dual_source"
    assert manifest["instances"][0]["benchmark_controls"]["query_policy"]["query_family"] == (
        "smoke_vote_patterns"
    )
    assert report["valid"] is True


def test_wrapper_policy_uses_manifest_recommended_algorithms_when_unspecified(tmp_path: Path) -> None:
    output_root = tmp_path / "compat_export"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--suite-id",
                "benchmark_scaling_directions",
                "--output-dir",
                str(output_root),
            ]
        )
        == 0
    )

    input_dir = output_root / "benchmark_scaling_directions" / "benchmarks" / "benchmark_scaling_directions"
    assert recommended_run_experiment_algorithms(input_dir) == ["ariel"]
    assert apply_recommended_run_experiment_args(
        input_dir,
        ["--benchmark", "benchmark_scaling_directions"],
    ) == ["--algorithms", "ariel", "--benchmark", "benchmark_scaling_directions"]


def test_wrapper_policy_preserves_explicit_algorithm_overrides(tmp_path: Path) -> None:
    output_root = tmp_path / "compat_export"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--suite-id",
                "benchmark_scaling_directions",
                "--output-dir",
                str(output_root),
            ]
        )
        == 0
    )

    input_dir = output_root / "benchmark_scaling_directions" / "benchmarks" / "benchmark_scaling_directions"
    assert apply_recommended_run_experiment_args(
        input_dir,
        ["--algorithms", "approxlp", "--benchmark", "benchmark_scaling_directions"],
    ) == ["--algorithms", "approxlp", "--benchmark", "benchmark_scaling_directions"]
    assert apply_recommended_run_experiment_args(
        input_dir,
        ["--algorithms=approxlp", "--benchmark", "benchmark_scaling_directions"],
    ) == ["--algorithms=approxlp", "--benchmark", "benchmark_scaling_directions"]


def test_portable_runner_uses_manifest_defaults_without_lcn_chain_graph_runtime(tmp_path: Path) -> None:
    output_root = tmp_path / "compat_export"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--suite-id",
                "benchmark_scaling_directions",
                "--output-dir",
                str(output_root),
            ]
        )
        == 0
    )

    benchmark_dir = output_root / "benchmark_scaling_directions"
    capture_path = tmp_path / "capture.json"
    fake_lcn_root = _build_fake_run_experiment_root(tmp_path)
    fake_bin_dir = _build_fake_ipopt_bin(tmp_path)
    env = os.environ.copy()
    env["FAKE_RUN_EXPERIMENT_CAPTURE"] = str(capture_path)
    env["PATH"] = str(fake_bin_dir) + os.pathsep + env.get("PATH", "")

    completed = subprocess.run(
        [
            sys.executable,
            str(benchmark_dir / "run_benchmark.py"),
            "--lcn-source-root",
            str(fake_lcn_root),
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )

    assert completed.returncode == 0, completed.stderr
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    assert capture["benchmark"] == "benchmark_scaling_directions"
    assert capture["algorithms"] == ["ariel"]
    assert capture["input_dir"] == str(benchmark_dir / "benchmarks" / "benchmark_scaling_directions")
    assert capture["output_dir"] == str(benchmark_dir / "results")
    assert (benchmark_dir / "results" / "benchmark_scaling_directions" / "ariel.jsonl").exists()


def test_portable_runner_allows_explicit_algorithm_override(tmp_path: Path) -> None:
    output_root = tmp_path / "compat_export"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--family-id",
                "alarm_response",
                "--output-dir",
                str(output_root),
                "--benchmark-name",
                "alarm_portable_runner",
                "--seed",
                "111",
            ]
        )
        == 0
    )

    benchmark_dir = output_root / "alarm_portable_runner"
    capture_path = tmp_path / "capture_override.json"
    fake_lcn_root = _build_fake_run_experiment_root(tmp_path / "override")
    fake_bin_dir = _build_fake_ipopt_bin(tmp_path / "override")
    env = os.environ.copy()
    env["FAKE_RUN_EXPERIMENT_CAPTURE"] = str(capture_path)
    env["PATH"] = str(fake_bin_dir) + os.pathsep + env.get("PATH", "")

    completed = subprocess.run(
        [
            sys.executable,
            str(benchmark_dir / "run_benchmark.py"),
            "--lcn-source-root",
            str(fake_lcn_root),
            "--algorithms",
            "ibp",
            "ccte",
            "--time-limit",
            "90",
            "--verbosity",
            "1",
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )

    assert completed.returncode == 0, completed.stderr
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    assert capture["benchmark"] == "alarm_portable_runner"
    assert capture["algorithms"] == ["ibp", "ccte"]
    assert capture["extra"] == ["--time-limit", "90", "--verbosity", "1"]
    assert (benchmark_dir / "results" / "alarm_portable_runner" / "ibp.jsonl").exists()
    assert (benchmark_dir / "results" / "alarm_portable_runner" / "ccte.jsonl").exists()


def test_compare_path_with_downstream_lcn_matches_local_structure(tmp_path: Path) -> None:
    family = get_benchmark_family("clinic_triage")
    bundle = family.instantiate(seed=97)
    model_path = tmp_path / "clinic_triage.lcn"
    model_path.write_text(bundle.lcn.to_lcn_text(), encoding="utf-8")

    report = compare_path_with_downstream_lcn(
        model_path,
        lcn_source_root=FIXTURE_LCN_SOURCE_ROOT,
        python_executable=sys.executable,
    )

    assert report["compatible"] is True
    assert report["mode"] == "file"
    instance_reports = cast(list[dict[str, object]], report["instance_reports"])
    assert len(instance_reports) == 1
    instance_report = instance_reports[0]
    assert instance_report["compatible"] is True
    assert instance_report["differences"] == []
    local_report = cast(dict[str, object], instance_report["local"])
    downstream_report = cast(dict[str, object], instance_report["downstream"])
    assert local_report["num_atoms"] == 5
    assert downstream_report["is_chain_graph"] is True


def test_compare_path_with_downstream_lcn_detects_structure_mismatch(tmp_path: Path) -> None:
    family = get_benchmark_family("clinic_triage")
    bundle = family.instantiate(seed=98)
    model_path = tmp_path / "clinic_triage.lcn"
    model_path.write_text(bundle.lcn.to_lcn_text(), encoding="utf-8")

    mismatch_root = tmp_path / "fake_downstream_lcn_mismatch"
    model_file = FIXTURE_LCN_SOURCE_ROOT / "lcn" / "core" / "model.py"
    mismatch_model = model_file.read_text(encoding="utf-8").replace("MISMATCH = False", "MISMATCH = True")
    (mismatch_root / "lcn" / "core").mkdir(parents=True)
    (mismatch_root / "lcn" / "__init__.py").write_text("", encoding="utf-8")
    (mismatch_root / "lcn" / "core" / "__init__.py").write_text("", encoding="utf-8")
    (mismatch_root / "lcn" / "core" / "model.py").write_text(mismatch_model, encoding="utf-8")

    report = compare_path_with_downstream_lcn(
        model_path,
        lcn_source_root=mismatch_root,
        python_executable=sys.executable,
    )

    assert report["compatible"] is False
    instance_report = cast(list[dict[str, object]], report["instance_reports"])[0]
    assert instance_report["compatible"] is False
    differences = cast(list[dict[str, object]], instance_report["differences"])
    assert any(difference["field"] == "directed_edges" for difference in differences)


def test_cli_check_lcn_compatibility_reports_success_for_exported_benchmark(tmp_path: Path) -> None:
    output_root = tmp_path / "compat_export"
    compatibility_json = tmp_path / "compatibility.json"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--family-id",
                "alarm_response",
                "--output-dir",
                str(output_root),
                "--benchmark-name",
                "alarm_validation",
                "--seed",
                "101",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "check-lcn-compatibility",
                str(output_root / "alarm_validation"),
                "--lcn-source-root",
                str(FIXTURE_LCN_SOURCE_ROOT),
                "--python-executable",
                sys.executable,
                "--output-json",
                str(compatibility_json),
            ]
        )
        == 0
    )

    report = json.loads(compatibility_json.read_text(encoding="utf-8"))
    assert report["compatible"] is True
    assert report["mode"] == "directory"
    assert len(report["instance_reports"]) == 1
    assert report["instance_reports"][0]["compatible"] is True


def test_validate_exported_benchmark_accepts_paper_scaling_suite(tmp_path: Path) -> None:
    output_root = tmp_path / "paper_export"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--suite-id",
                "paper_scaling_directions",
                "--output-dir",
                str(output_root),
            ]
        )
        == 0
    )

    report = validate_exported_benchmark(output_root / "paper_scaling_directions")

    assert report["valid"] is True
    assert report["benchmark_name"] == "paper_scaling_directions"
    suite_guidance = cast(dict[str, object], report["computed_downstream_algorithm_guidance"])
    assert suite_guidance["recommended_algorithms"] == ["ariel"]
    assert suite_guidance["has_compound_parent_components"] is True

    instance_reports = cast(list[dict[str, object]], report["instance_reports"])
    assert len(instance_reports) == 2
    assert all(instance_report["valid"] is True for instance_report in instance_reports)
    assert all(
        cast(dict[str, object], instance_report["computed_structural_report"])["is_chain_graph"] is True
        for instance_report in instance_reports
    )


def test_cli_validate_benchmark_export_reports_success(tmp_path: Path) -> None:
    output_root = tmp_path / "compat_export"
    validation_json = tmp_path / "validation.json"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--family-id",
                "alarm_response",
                "--output-dir",
                str(output_root),
                "--benchmark-name",
                "alarm_validation",
                "--seed",
                "102",
            ]
        )
        == 0
    )

    assert (
        main(
            [
                "validate-benchmark-export",
                str(output_root / "alarm_validation"),
                "--output-json",
                str(validation_json),
            ]
        )
        == 0
    )

    report = json.loads(validation_json.read_text(encoding="utf-8"))
    assert report["valid"] is True
    assert report["instance_count"] == 1
    assert report["instance_reports"][0]["valid"] is True


def test_validate_exported_benchmark_detects_corrupted_structural_report(tmp_path: Path) -> None:
    output_root = tmp_path / "corrupt_export"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--family-id",
                "alarm_response",
                "--output-dir",
                str(output_root),
                "--benchmark-name",
                "alarm_corrupt",
                "--seed",
                "103",
            ]
        )
        == 0
    )

    report_path = output_root / "alarm_corrupt" / "reports" / "alarm_corrupt_n5_1.structural_report.json"
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    payload["max_family_scope_size"] = -1
    report_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    report = validate_exported_benchmark(output_root / "alarm_corrupt")

    assert report["valid"] is False
    instance_report = cast(list[dict[str, object]], report["instance_reports"])[0]
    assert instance_report["valid"] is False
    assert "Stored structural report does not match the recomputed local structural report." in cast(
        list[str], instance_report["errors"]
    )
