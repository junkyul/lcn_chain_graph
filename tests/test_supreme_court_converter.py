from __future__ import annotations

import json
import os
from pathlib import Path
from typing import cast

import pytest

from lcn_chain_graph.benchmark_family import get_benchmark_family
from lcn_chain_graph.cli import main
from lcn_chain_graph.supreme_court import (
    DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
    ISSUE_ATOM,
    SMOKE_TEST_JUSTICE_CODES,
    SupremeCourtJudicialPowerArtifacts,
    build_supreme_court_exactly_k_formula,
    build_supreme_court_unanimous_formula,
)
from tests.test_supreme_court_source_verification import _write_hiton_placeholders, _write_longdata_csv


FAKE_SUPREME_COURT_EDGES = (
    ("WHRehnquist", "SDOConnor"),
    ("WHRehnquist", "AScalia"),
    ("WHRehnquist", "AMKennedy"),
    ("WHRehnquist", "CThomas"),
    ("JPStevens", "DHSouter"),
    ("JPStevens", "RBGinsburg"),
    ("JPStevens", "SGBreyer"),
    ("SDOConnor", "AMKennedy"),
    ("SDOConnor", "DHSouter"),
    ("SDOConnor", "SGBreyer"),
    ("AScalia", "AMKennedy"),
    ("AScalia", "CThomas"),
    ("AMKennedy", "DHSouter"),
    ("AMKennedy", "CThomas"),
    ("AMKennedy", "RBGinsburg"),
    ("DHSouter", "RBGinsburg"),
    ("DHSouter", "SGBreyer"),
    ("RBGinsburg", "SGBreyer"),
)


def _fake_fit_vector() -> dict[str, float]:
    return _fake_shifted_fit_vector(0.0)


def _fake_shifted_fit_vector(shift: float) -> dict[str, float]:
    values: dict[str, float] = {}
    for index in range(1, 10):
        values[f"h_Y{index}"] = (index - 5) * 0.08 + shift
        values[f"gamma_Y{index}"] = (index - 5) * 0.02 - shift / 2.0

    for left_code, right_code in FAKE_SUPREME_COURT_EDGES:
        left_index = _justice_index(left_code)
        right_index = _justice_index(right_code)
        values[f"k_Y{left_index}.Y{right_index}"] = 0.11 + 0.01 * left_index + 0.005 * right_index + shift
    return values


def _fake_bootstrap_vectors(shift: float = 0.0) -> tuple[dict[str, float], ...]:
    base = _fake_shifted_fit_vector(shift)
    offsets = (-0.03, 0.0, 0.03)
    samples = []
    for offset in offsets:
        sample = {}
        for name, value in base.items():
            sample[name] = value + offset
        samples.append(sample)
    return tuple(samples)


def _fake_artifacts(parameter_source: str = "hiton") -> SupremeCourtJudicialPowerArtifacts:
    shift = 0.0 if parameter_source == "hiton" else 0.02
    edges: tuple[tuple[str, str], ...] = FAKE_SUPREME_COURT_EDGES
    if parameter_source == "xmrf":
        edges = FAKE_SUPREME_COURT_EDGES + (("JPStevens", "SDOConnor"),)
    return SupremeCourtJudicialPowerArtifacts(
        edges=edges,
        fit=_fake_shifted_fit_vector(shift),
        bootstrap=_fake_bootstrap_vectors(shift),
        parameter_source=parameter_source,
    )


def _justice_index(code: str) -> int:
    order = {
        "WHRehnquist": 1,
        "JPStevens": 2,
        "SDOConnor": 3,
        "AScalia": 4,
        "AMKennedy": 5,
        "DHSouter": 6,
        "CThomas": 7,
        "RBGinsburg": 8,
        "SGBreyer": 9,
    }
    return order[code]


def _disable_saved_source_gate(monkeypatch) -> None:
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.ensure_verified_supreme_court_source_snapshot",
        lambda *args, **kwargs: {"ready": True},
    )


def _write_source_verification_snapshot(
    path: Path,
    *,
    parameter_source: str,
    data_dir: Path,
    artifact_dir: Path | None = None,
    valid: bool = True,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "parameter_source": parameter_source,
        "paths": {
            "data_dir": str(data_dir),
            "artifact_dir": None if artifact_dir is None else str(artifact_dir),
        },
        "valid": valid,
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _benchmark_controls(bundle) -> dict[str, dict[str, object]]:
    return cast(dict[str, dict[str, object]], bundle.metadata_dict()["benchmark_controls"])


def test_supreme_court_query_formulas_and_variants(monkeypatch) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    family = get_benchmark_family("supreme_court_judicial_power")
    point_bundle = family.instantiate(instance_parameters={"variant": "point"})
    bootstrap_bundle = family.instantiate(instance_parameters={"variant": "bootstrap"})
    credal_bundle = family.instantiate(
        instance_parameters={
            "variant": "credal",
            "uncertainty_scale": DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
        }
    )

    assert point_bundle.instance_name == "supreme_court_judicial_power_point_seed0000"
    assert bootstrap_bundle.instance_name == "supreme_court_judicial_power_bootstrap_seed0000"
    assert credal_bundle.instance_name == "supreme_court_judicial_power_credal_s1p25_seed0000"
    assert point_bundle.instance_parameters == {"variant": "point", "parameter_source": "hiton"}
    assert bootstrap_bundle.instance_parameters == {"variant": "bootstrap", "parameter_source": "hiton"}
    assert credal_bundle.instance_parameters == {
        "variant": "credal",
        "parameter_source": "hiton",
        "uncertainty_scale": DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
    }
    point_controls = _benchmark_controls(point_bundle)
    bootstrap_controls = _benchmark_controls(bootstrap_bundle)
    credal_controls = _benchmark_controls(credal_bundle)
    assert point_controls["scope_policy"]["scope_mode"] == "full_nine_justice"
    assert point_controls["source_policy"]["parameter_source"] == "hiton"
    assert point_controls["uncertainty_policy"]["representation"] == "point_estimate"
    assert bootstrap_controls["uncertainty_policy"]["representation"] == "bootstrap_interval"
    assert credal_controls["uncertainty_policy"]["representation"] == "single_source_credal_interval"
    assert credal_controls["uncertainty_policy"]["uncertainty_scale"] == DEFAULT_SINGLE_SOURCE_CREDAL_SCALE
    assert bootstrap_controls["query_policy"]["max_formula_atoms"] == 9
    assert "## Benchmark Controls" in point_bundle.scenario_markdown
    assert "- scope_mode: full_nine_justice" in point_bundle.scenario_markdown
    assert "- representation: bootstrap_interval" in bootstrap_bundle.scenario_markdown
    assert "- representation: single_source_credal_interval" in credal_bundle.scenario_markdown
    assert len(point_bundle.graph.undirected_edges) == 18
    assert len(point_bundle.graph.directed_edges) == 9
    assert all(source == ISSUE_ATOM for source, _ in point_bundle.graph.directed_edges)
    assert len(point_bundle.lcn.sentences) == 369
    assert len(bootstrap_bundle.lcn.sentences) == 369
    assert len(credal_bundle.lcn.sentences) == 369
    assert len(point_bundle.queries) == 8
    assert point_bundle.queries[0].label == "unanimous_liberal_given_judicial_power"
    assert point_bundle.queries[-1].label == "exactly_four_liberal_given_other_issues"

    local_sentences = point_bundle.lcn.sentences[1:]
    assert all(sentence.lower == sentence.upper for sentence in local_sentences)
    assert any(sentence.lower < sentence.upper for sentence in bootstrap_bundle.lcn.sentences[1:])
    credal_local_sentences = credal_bundle.lcn.sentences[1:]
    assert any(sentence.lower < sentence.upper for sentence in credal_local_sentences)
    first_point = point_bundle.lcn.sentences[1]
    first_bootstrap = bootstrap_bundle.lcn.sentences[1]
    first_credal = credal_bundle.lcn.sentences[1]
    assert first_credal.lower <= first_bootstrap.lower <= first_point.lower
    assert first_point.upper <= first_bootstrap.upper <= first_credal.upper

    unanimous_liberal = build_supreme_court_unanimous_formula(liberal=True)
    unanimous_conservative = build_supreme_court_unanimous_formula(liberal=False)
    exact_five = build_supreme_court_exactly_k_formula(5)
    exact_four = build_supreme_court_exactly_k_formula(4)

    assert unanimous_liberal.count(" and ") == 8
    assert unanimous_conservative.count("not ") == 9
    assert exact_five.count(" or ") == 125
    assert exact_four.count(" or ") == 125


def test_supreme_court_family_allows_scope_and_query_override(monkeypatch) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    family = get_benchmark_family("supreme_court_judicial_power")
    bundle = family.instantiate(
        instance_parameters={
            "variant": "point",
            "scope_profile": "smoke",
            "query_profile": "smoke_vote_patterns",
        }
    )
    controls = _benchmark_controls(bundle)

    assert bundle.instance_name == "supreme_court_judicial_power_scope_smoke_point_seed0000"
    assert bundle.instance_parameters == {
        "variant": "point",
        "parameter_source": "hiton",
        "scope_profile": "smoke",
        "query_profile": "smoke_vote_patterns",
    }
    assert controls["scope_policy"]["scope_mode"] == "reduced_smoke_three_justice"
    assert controls["scope_policy"]["scope_profile"] == "smoke"
    assert controls["query_policy"]["query_family"] == "smoke_vote_patterns"
    assert len(bundle.graph.directed_edges) == 3
    assert len(bundle.graph.undirected_edges) == 3
    assert len(bundle.lcn.atoms) == 4
    assert len(bundle.lcn.sentences) == 25
    assert len(bundle.queries) == 8
    assert bundle.queries[0].label == "unanimous_liberal_given_judicial_power"
    assert bundle.queries[2].label == "exactly_two_liberal_given_judicial_power"
    assert bundle.queries[-1].label == "exactly_one_liberal_given_other_issues"


def test_cli_generate_supreme_court_variant_suite(monkeypatch, tmp_path: Path) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_suite"
    assert main(["generate-suite", "supreme_court_judicial_power_variants", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "supreme_court_judicial_power_variants"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_dirs = sorted(path.name for path in suite_dir.iterdir() if path.is_dir())

    assert manifest["family_ids"] == ["supreme_court_judicial_power"]
    assert instance_dirs == [
        "supreme_court_judicial_power_bootstrap_seed0000",
        "supreme_court_judicial_power_point_seed0000",
    ]
    assert manifest["instances"][0]["instance_parameters"] == {"variant": "point", "parameter_source": "hiton"}
    assert manifest["instances"][1]["instance_parameters"] == {
        "variant": "bootstrap",
        "parameter_source": "hiton",
    }
    assert manifest["instances"][0]["benchmark_controls"]["source_policy"]["source_mode"] == "single_source"
    assert manifest["instances"][1]["benchmark_controls"]["uncertainty_policy"]["representation"] == (
        "bootstrap_interval"
    )
    assert manifest["instances"][0]["queries"][0]["label"] == "unanimous_liberal_given_judicial_power"
    assert (suite_dir / "supreme_court_judicial_power_point_seed0000" / "model.lcn").exists()
    assert (suite_dir / "supreme_court_judicial_power_bootstrap_seed0000" / "model.lcn").exists()


def test_cli_generate_supreme_court_source_variant_suite(monkeypatch, tmp_path: Path) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_source_suite"
    assert main(["generate-suite", "supreme_court_judicial_power_source_variants", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "supreme_court_judicial_power_source_variants"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_dirs = sorted(path.name for path in suite_dir.iterdir() if path.is_dir())

    assert manifest["family_ids"] == ["supreme_court_judicial_power"]
    assert manifest["problem_category"]["track_id"] == "supreme_court_comparison_track"
    assert manifest["problem_category"]["category_id"] == "source_comparison"
    assert manifest["problem_category"]["display_order"] == 1
    assert instance_dirs == [
        "supreme_court_judicial_power_credal_s1p25_seed0000",
        "supreme_court_judicial_power_xmrf_credal_s1p25_seed0000",
    ]
    assert manifest["instances"][0]["instance_parameters"] == {
        "variant": "credal",
        "parameter_source": "hiton",
        "uncertainty_scale": DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
    }
    assert manifest["instances"][1]["instance_parameters"] == {
        "variant": "credal",
        "parameter_source": "xmrf",
        "uncertainty_scale": DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
    }
    assert manifest["instances"][1]["benchmark_controls"]["source_policy"]["parameter_source"] == "xmrf"
    assert manifest["instances"][0]["benchmark_controls"]["uncertainty_policy"]["representation"] == (
        "single_source_credal_interval"
    )
    assert (suite_dir / "supreme_court_judicial_power_xmrf_credal_s1p25_seed0000" / "model.lcn").exists()


def test_cli_generate_supreme_court_release_comparison_suite(monkeypatch, tmp_path: Path) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_release_comparison_suite"
    assert main(["generate-suite", "supreme_court_judicial_power_release_comparison", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "supreme_court_judicial_power_release_comparison"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_dirs = sorted(path.name for path in suite_dir.iterdir() if path.is_dir())

    assert manifest["family_ids"] == [
        "supreme_court_judicial_power",
        "supreme_court_judicial_power_dual_source_credal",
    ]
    assert manifest["problem_category"]["track_id"] == "supreme_court_comparison_track"
    assert manifest["problem_category"]["category_id"] == "release_comparison"
    assert manifest["problem_category"]["display_order"] == 2
    assert "heavy Ariel runtime boundary" in manifest["problem_category"]["downstream_note"]
    assert instance_dirs == [
        "supreme_court_judicial_power_bootstrap_seed0000",
        "supreme_court_judicial_power_credal_s1p25_seed0000",
        "supreme_court_judicial_power_dual_source_credal_pooled_seed0000",
    ]
    assert manifest["instances"][0]["instance_parameters"] == {
        "variant": "credal",
        "parameter_source": "hiton",
        "uncertainty_scale": DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
    }
    assert manifest["instances"][1]["instance_parameters"] == {
        "variant": "bootstrap",
        "parameter_source": "hiton",
    }
    assert manifest["instances"][2]["instance_parameters"] == {
        "graph_policy": "union",
        "interval_policy": "pooled_bootstrap_quantiles",
        "parameter_sources": ["hiton", "xmrf"],
    }
    assert manifest["instances"][0]["benchmark_controls"]["uncertainty_policy"]["representation"] == (
        "single_source_credal_interval"
    )
    assert manifest["instances"][1]["benchmark_controls"]["uncertainty_policy"]["representation"] == (
        "bootstrap_interval"
    )
    assert manifest["instances"][2]["benchmark_controls"]["uncertainty_policy"]["representation"] == (
        "pooled_bootstrap_interval"
    )


def test_cli_generate_supreme_court_credal_source_comparison_suite(monkeypatch, tmp_path: Path) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_credal_source_comparison_suite"
    assert (
        main(["generate-suite", "supreme_court_judicial_power_credal_source_comparison", "--output-dir", str(output_root)])
        == 0
    )

    suite_dir = output_root / "supreme_court_judicial_power_credal_source_comparison"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_dirs = sorted(path.name for path in suite_dir.iterdir() if path.is_dir())

    assert manifest["family_ids"] == [
        "supreme_court_judicial_power",
        "supreme_court_judicial_power_dual_source_credal",
    ]
    assert manifest["problem_category"]["track_id"] == "supreme_court_comparison_track"
    assert manifest["problem_category"]["category_id"] == "credal_source_comparison"
    assert manifest["problem_category"]["display_order"] == 3
    assert "heavy Ariel runtime boundary" in manifest["problem_category"]["downstream_note"]
    assert instance_dirs == [
        "supreme_court_judicial_power_bootstrap_seed0000",
        "supreme_court_judicial_power_dual_source_credal_pooled_seed0000",
        "supreme_court_judicial_power_xmrf_bootstrap_seed0000",
    ]
    assert manifest["instances"][0]["instance_parameters"] == {
        "variant": "bootstrap",
        "parameter_source": "hiton",
    }
    assert manifest["instances"][1]["instance_parameters"] == {
        "variant": "bootstrap",
        "parameter_source": "xmrf",
    }
    assert manifest["instances"][2]["instance_parameters"] == {
        "graph_policy": "union",
        "interval_policy": "pooled_bootstrap_quantiles",
        "parameter_sources": ["hiton", "xmrf"],
    }
    assert manifest["instances"][0]["benchmark_controls"]["source_policy"]["parameter_source"] == "hiton"
    assert manifest["instances"][1]["benchmark_controls"]["source_policy"]["parameter_source"] == "xmrf"
    assert manifest["instances"][2]["benchmark_controls"]["source_policy"]["source_mode"] == "dual_source"


def test_cli_generate_supreme_court_family_accepts_scope_and_query_parameters(monkeypatch, tmp_path: Path) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_family"
    assert (
        main(
            [
                "generate-family",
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

    instance_dir = output_root / "supreme_court_judicial_power_scope_smoke_point_seed0000"
    metadata = json.loads((instance_dir / "metadata.json").read_text(encoding="utf-8"))
    scenario = (instance_dir / "scenario.md").read_text(encoding="utf-8")

    assert instance_dir.exists()
    assert metadata["instance_parameters"] == {
        "variant": "point",
        "parameter_source": "hiton",
        "scope_profile": "smoke",
        "query_profile": "smoke_vote_patterns",
    }
    assert metadata["benchmark_controls"]["scope_policy"]["scope_mode"] == "reduced_smoke_three_justice"
    assert metadata["benchmark_controls"]["query_policy"]["query_family"] == "smoke_vote_patterns"
    assert "- scope_profile: smoke" in scenario
    assert "- query_family: smoke_vote_patterns" in scenario


def test_supreme_court_smoke_family_uses_reduced_triangle(monkeypatch) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    family = get_benchmark_family("supreme_court_judicial_power_smoke")
    bundle = family.instantiate()
    controls = _benchmark_controls(bundle)

    assert bundle.instance_name == "supreme_court_judicial_power_smoke_point_seed0000"
    assert bundle.instance_parameters == {"variant": "point", "parameter_source": "hiton"}
    assert controls["scope_policy"]["scope_mode"] == "reduced_smoke_three_justice"
    assert controls["query_policy"]["max_formula_atoms"] == 3
    assert len(bundle.graph.directed_edges) == 3
    assert len(bundle.graph.undirected_edges) == 3
    assert all(source == ISSUE_ATOM for source, _ in bundle.graph.directed_edges)
    assert len(bundle.lcn.atoms) == 4
    assert len(bundle.lcn.sentences) == 25
    assert len(bundle.queries) == 8
    assert bundle.queries[2].label == "exactly_two_liberal_given_judicial_power"
    assert bundle.queries[-1].label == "exactly_one_liberal_given_other_issues"

    unanimous_liberal = build_supreme_court_unanimous_formula(
        liberal=True,
        justice_codes=SMOKE_TEST_JUSTICE_CODES,
    )
    exact_two = build_supreme_court_exactly_k_formula(2, justice_codes=SMOKE_TEST_JUSTICE_CODES)
    assert unanimous_liberal.count(" and ") == 2
    assert exact_two.count(" or ") == 2


def test_supreme_court_dual_source_credal_family_uses_union_graph_and_pooled_intervals(monkeypatch) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    family = get_benchmark_family("supreme_court_judicial_power_dual_source_credal")
    bundle = family.instantiate()
    controls = _benchmark_controls(bundle)

    assert bundle.instance_name == "supreme_court_judicial_power_dual_source_credal_pooled_seed0000"
    assert bundle.instance_parameters == {
        "graph_policy": "union",
        "interval_policy": "pooled_bootstrap_quantiles",
        "parameter_sources": ["hiton", "xmrf"],
    }
    assert controls["source_policy"]["source_mode"] == "dual_source"
    assert controls["source_policy"]["graph_policy"] == "union"
    assert controls["uncertainty_policy"]["representation"] == "pooled_bootstrap_interval"
    assert "- source_mode: dual_source" in bundle.scenario_markdown
    assert len(bundle.graph.undirected_edges) == 19
    assert frozenset(("lib_stevens", "lib_oconnor")) in bundle.graph.undirected_edges
    assert len(bundle.lcn.sentences) > 369
    assert any(sentence.lower < sentence.upper for sentence in bundle.lcn.sentences[1:])
    assert bundle.queries[0].label == "unanimous_liberal_given_judicial_power"


def test_supreme_court_dual_source_credal_family_accepts_scope_and_query_override(monkeypatch) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    family = get_benchmark_family("supreme_court_judicial_power_dual_source_credal")
    bundle = family.instantiate(
        instance_parameters={
            "scope_profile": "smoke",
            "query_profile": "smoke_vote_patterns",
        }
    )
    controls = _benchmark_controls(bundle)

    assert bundle.instance_name == "supreme_court_judicial_power_dual_source_credal_scope_smoke_pooled_seed0000"
    assert bundle.instance_parameters == {
        "graph_policy": "union",
        "interval_policy": "pooled_bootstrap_quantiles",
        "parameter_sources": ["hiton", "xmrf"],
        "scope_profile": "smoke",
        "query_profile": "smoke_vote_patterns",
    }
    assert controls["scope_policy"]["scope_mode"] == "reduced_smoke_three_justice"
    assert controls["scope_policy"]["scope_profile"] == "smoke"
    assert controls["source_policy"]["source_mode"] == "dual_source"
    assert controls["query_policy"]["query_family"] == "smoke_vote_patterns"
    assert len(bundle.graph.directed_edges) == 3
    assert len(bundle.graph.undirected_edges) == 3
    assert len(bundle.lcn.atoms) == 4
    assert len(bundle.lcn.sentences) == 25
    assert len(bundle.queries) == 8
    assert bundle.queries[2].label == "exactly_two_liberal_given_judicial_power"
    assert bundle.queries[-1].label == "exactly_one_liberal_given_other_issues"


def test_cli_generate_supreme_court_dual_source_credal_suite(monkeypatch, tmp_path: Path) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_dual_source_suite"
    assert main(["generate-suite", "supreme_court_judicial_power_dual_source_credal", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "supreme_court_judicial_power_dual_source_credal"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_dirs = sorted(path.name for path in suite_dir.iterdir() if path.is_dir())

    assert manifest["family_ids"] == ["supreme_court_judicial_power_dual_source_credal"]
    assert instance_dirs == ["supreme_court_judicial_power_dual_source_credal_pooled_seed0000"]
    assert manifest["instances"][0]["instance_parameters"] == {
        "graph_policy": "union",
        "interval_policy": "pooled_bootstrap_quantiles",
        "parameter_sources": ["hiton", "xmrf"],
    }
    assert manifest["instances"][0]["benchmark_controls"]["source_policy"]["source_mode"] == "dual_source"
    assert (suite_dir / "supreme_court_judicial_power_dual_source_credal_pooled_seed0000" / "model.lcn").exists()


def test_cli_generate_dual_source_supreme_court_family_accepts_scope_and_query_parameters(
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

    output_root = tmp_path / "supreme_dual_source_family"
    assert (
        main(
            [
                "generate-family",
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

    instance_dir = output_root / "supreme_court_judicial_power_dual_source_credal_scope_smoke_pooled_seed0000"
    metadata = json.loads((instance_dir / "metadata.json").read_text(encoding="utf-8"))
    scenario = (instance_dir / "scenario.md").read_text(encoding="utf-8")

    assert instance_dir.exists()
    assert metadata["instance_parameters"] == {
        "graph_policy": "union",
        "interval_policy": "pooled_bootstrap_quantiles",
        "parameter_sources": ["hiton", "xmrf"],
        "scope_profile": "smoke",
        "query_profile": "smoke_vote_patterns",
    }
    assert metadata["benchmark_controls"]["scope_policy"]["scope_mode"] == "reduced_smoke_three_justice"
    assert metadata["benchmark_controls"]["query_policy"]["query_family"] == "smoke_vote_patterns"
    assert "- scope_profile: smoke" in scenario
    assert "- query_family: smoke_vote_patterns" in scenario


def test_cli_generate_supreme_court_smoke_suite(monkeypatch, tmp_path: Path) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_smoke_suite"
    assert main(["generate-suite", "supreme_court_judicial_power_smoke", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "supreme_court_judicial_power_smoke"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_dirs = sorted(path.name for path in suite_dir.iterdir() if path.is_dir())

    assert manifest["family_ids"] == ["supreme_court_judicial_power_smoke"]
    assert instance_dirs == ["supreme_court_judicial_power_smoke_point_seed0000"]
    assert manifest["instances"][0]["instance_parameters"] == {"variant": "point", "parameter_source": "hiton"}
    assert manifest["instances"][0]["benchmark_controls"]["scope_policy"]["scope_mode"] == (
        "reduced_smoke_three_justice"
    )
    assert manifest["instances"][0]["queries"][2]["label"] == "exactly_two_liberal_given_judicial_power"
    assert (suite_dir / "supreme_court_judicial_power_smoke_point_seed0000" / "model.lcn").exists()


def test_cli_generate_supreme_court_xmrf_smoke_suite(monkeypatch, tmp_path: Path) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    output_root = tmp_path / "supreme_xmrf_smoke_suite"
    assert main(["generate-suite", "supreme_court_judicial_power_xmrf_smoke", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "supreme_court_judicial_power_xmrf_smoke"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_dirs = sorted(path.name for path in suite_dir.iterdir() if path.is_dir())

    assert manifest["family_ids"] == ["supreme_court_judicial_power_smoke"]
    assert instance_dirs == ["supreme_court_judicial_power_smoke_xmrf_point_seed0000"]
    assert manifest["instances"][0]["instance_parameters"] == {"variant": "point", "parameter_source": "xmrf"}
    assert manifest["instances"][0]["benchmark_controls"]["source_policy"]["parameter_source"] == "xmrf"
    assert (suite_dir / "supreme_court_judicial_power_smoke_xmrf_point_seed0000" / "model.lcn").exists()


def test_supreme_court_family_requires_saved_source_verification_snapshot(monkeypatch, tmp_path: Path) -> None:
    data_dir = tmp_path / "Data"
    resolved_data_dir = data_dir
    resolved_verification_dir = tmp_path / "verification"
    data_dir.mkdir()
    _write_longdata_csv(data_dir / "longdata.csv")
    _write_hiton_placeholders(data_dir)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.resolve_supreme_court_data_dir",
        lambda data_dir=None: resolved_data_dir,
    )
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.resolve_supreme_court_verification_dir",
        lambda verification_dir=None: resolved_verification_dir,
    )
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source=parameter_source or "hiton"
        ),
    )

    family = get_benchmark_family("supreme_court_judicial_power")
    with pytest.raises(FileNotFoundError) as exc_info:
        family.instantiate(instance_parameters={"variant": "point", "parameter_source": "hiton"})
    message = str(exc_info.value)

    assert "verify-supreme-court-source" in message
    assert "hiton_source_verification.json" in message


def test_supreme_court_family_rejects_stale_source_verification_snapshot(monkeypatch, tmp_path: Path) -> None:
    data_dir = tmp_path / "Data"
    resolved_data_dir = data_dir
    resolved_verification_dir = tmp_path / "verification"
    data_dir.mkdir()
    _write_longdata_csv(data_dir / "longdata.csv")
    _write_hiton_placeholders(data_dir)
    snapshot_path = resolved_verification_dir / "hiton_source_verification.json"
    _write_source_verification_snapshot(
        snapshot_path,
        parameter_source="hiton",
        data_dir=data_dir,
    )
    old_time = 1_000_000.0
    new_time = 1_000_100.0
    os.utime(snapshot_path, (old_time, old_time))
    os.utime(data_dir / "longdata.csv", (new_time, new_time))
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.resolve_supreme_court_data_dir",
        lambda data_dir=None: resolved_data_dir,
    )
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.resolve_supreme_court_verification_dir",
        lambda verification_dir=None: resolved_verification_dir,
    )
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source=parameter_source or "hiton"
        ),
    )

    family = get_benchmark_family("supreme_court_judicial_power")
    with pytest.raises(RuntimeError) as exc_info:
        family.instantiate(instance_parameters={"variant": "point", "parameter_source": "hiton"})
    message = str(exc_info.value)

    assert "stale" in message
    assert "longdata" in message


def test_supreme_court_family_accepts_fresh_saved_source_verification_snapshot(monkeypatch, tmp_path: Path) -> None:
    data_dir = tmp_path / "Data"
    resolved_data_dir = data_dir
    resolved_verification_dir = tmp_path / "verification"
    data_dir.mkdir()
    _write_longdata_csv(data_dir / "longdata.csv")
    _write_hiton_placeholders(data_dir)
    snapshot_path = resolved_verification_dir / "hiton_source_verification.json"
    _write_source_verification_snapshot(
        snapshot_path,
        parameter_source="hiton",
        data_dir=data_dir,
    )
    old_time = 1_000_000.0
    new_time = 1_000_100.0
    os.utime(data_dir / "longdata.csv", (old_time, old_time))
    os.utime(data_dir / "supreme_hiton_adj.csv", (old_time, old_time))
    os.utime(data_dir / "supreme_hiton_fit9.RData", (old_time, old_time))
    os.utime(data_dir / "supreme_hiton_boot9.RData", (old_time, old_time))
    os.utime(snapshot_path, (new_time, new_time))
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.resolve_supreme_court_data_dir",
        lambda data_dir=None: resolved_data_dir,
    )
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.resolve_supreme_court_verification_dir",
        lambda verification_dir=None: resolved_verification_dir,
    )
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source=parameter_source or "hiton"
        ),
    )

    family = get_benchmark_family("supreme_court_judicial_power")
    bundle = family.instantiate(instance_parameters={"variant": "point", "parameter_source": "hiton"})

    assert bundle.instance_name == "supreme_court_judicial_power_point_seed0000"


def test_supreme_court_credal_variant_accepts_uncertainty_scale_override(monkeypatch) -> None:
    _disable_saved_source_gate(monkeypatch)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source or "hiton"
        ),
    )

    family = get_benchmark_family("supreme_court_judicial_power")
    bundle = family.instantiate(
        instance_parameters={
            "variant": "credal",
            "parameter_source": "xmrf",
            "uncertainty_scale": 1.5,
        }
    )

    assert bundle.instance_name == "supreme_court_judicial_power_xmrf_credal_s1p5_seed0000"
    assert bundle.instance_parameters == {
        "variant": "credal",
        "parameter_source": "xmrf",
        "uncertainty_scale": 1.5,
    }
    assert _benchmark_controls(bundle)["uncertainty_policy"]["uncertainty_scale"] == 1.5
