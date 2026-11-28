from __future__ import annotations

import json
from pathlib import Path

from lcn_chain_graph.artifacts import export_benchmark_bundle
from lcn_chain_graph.benchmark_family import get_benchmark_family, list_benchmark_family_ids
from lcn_chain_graph.cli import main
from lcn_chain_graph.lcn import LCNModel


def _instance_directories(path: Path) -> list[Path]:
    return sorted((child for child in path.iterdir() if child.is_dir()), key=lambda item: item.name)


def test_benchmark_family_instantiates_complete_bundle() -> None:
    family = get_benchmark_family("alarm_response")
    bundle = family.instantiate(seed=31)

    assert "alarm_response" in list_benchmark_family_ids()
    assert bundle.family_id == "alarm_response"
    assert bundle.instance_name == "alarm_response_seed0031"
    assert bundle.lcn.narrative is not None
    assert bundle.lcn.narrative.benchmark_family == "alarm_response"
    assert bundle.decomposition.families
    assert bundle.skeleton.subproblems
    assert bundle.queries
    assert bundle.scenario_markdown.startswith("# Alarm Response Benchmark")


def test_export_benchmark_bundle_writes_complete_instance_layout(tmp_path: Path) -> None:
    family = get_benchmark_family("alarm_response")
    bundle = family.instantiate(seed=44)

    instance_dir = export_benchmark_bundle(bundle, tmp_path)

    expected_files = {
        "decomposition.json",
        "graph.json",
        "metadata.json",
        "model.lcn",
        "scenario.md",
        "skeleton.json",
    }
    assert {child.name for child in instance_dir.iterdir()} == expected_files

    model = LCNModel.from_text((instance_dir / "model.lcn").read_text(encoding="utf-8"), name="exported_model")
    assert model.narrative is not None
    assert model.narrative.benchmark_family == "alarm_response"

    metadata = json.loads((instance_dir / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["family_id"] == "alarm_response"
    assert metadata["instance_name"] == "alarm_response_seed0044"
    assert metadata["queries"][0]["label"] == "alarm_given_causes"


def test_cli_generate_family_creates_complete_instance_directory(tmp_path: Path) -> None:
    output_root = tmp_path / "single_family"

    assert main(["generate-family", "alarm_response", "--output-dir", str(output_root), "--seed", "50"]) == 0

    instance_dirs = _instance_directories(output_root)
    assert [path.name for path in instance_dirs] == ["alarm_response_seed0050"]
    assert (instance_dirs[0] / "scenario.md").exists()
    assert (instance_dirs[0] / "metadata.json").exists()


def test_cli_generate_family_batch_is_deterministic(tmp_path: Path) -> None:
    output_one = tmp_path / "batch_one"
    output_two = tmp_path / "batch_two"

    command = [
        "generate-family",
        "alarm_response",
        "--output-dir",
        str(output_one),
        "--count",
        "2",
        "--seed",
        "60",
    ]
    assert main(command) == 0

    command[3] = str(output_two)
    assert main(command) == 0

    names_one = [path.name for path in _instance_directories(output_one)]
    names_two = [path.name for path in _instance_directories(output_two)]
    assert names_one == ["alarm_response_seed0060", "alarm_response_seed0061"]
    assert names_one == names_two

    for name in names_one:
        assert (output_one / name / "metadata.json").read_text(encoding="utf-8") == (
            output_two / name / "metadata.json"
        ).read_text(encoding="utf-8")
        assert (output_one / name / "scenario.md").read_text(encoding="utf-8") == (
            output_two / name / "scenario.md"
        ).read_text(encoding="utf-8")

def test_supreme_court_num_justices_scope_is_nested() -> None:
    from lcn_chain_graph import supreme_court as sc
    from lcn_chain_graph.benchmark_family import get_benchmark_family
    assert sc.supreme_court_scope_codes(3) == sc.SMOKE_TEST_JUSTICE_CODES
    for k in range(3, 9):
        assert sc.supreme_court_scope_codes(k + 1)[:k] == sc.supreme_court_scope_codes(k)
    family = get_benchmark_family("supreme_court_judicial_power")
    params = family.resolve_instance_parameters({"num_justices": 5})
    assert params["num_justices"] == 5
    assert "_j5_" in family.default_instance_name(1, {"num_justices": 5})
    assert len(family.build_queries(params)) == 6
    full = family.resolve_instance_parameters({"num_justices": 9})
    assert "num_justices" not in full                 # 9 = the full court


def test_structure_knobs_add_dependence_and_keep_a_chain_graph() -> None:
    from lcn_chain_graph.benchmark_family import get_benchmark_family
    family = get_benchmark_family("wildfire_evacuation_chain")
    base = family.instantiate(seed=3, instance_parameters={"num_zones": 6})
    for knob in ({"exogenous_every": 2}, {"shared_cause_stride": 2},
                 {"cross_link_prob": 1.0, "max_cross_parents": 2}):
        bundle = family.instantiate(seed=3, instance_parameters={"num_zones": 6, **knob})
        assert bundle.graph.is_chain_graph()
        assert len(bundle.graph.directed_edges) > len(base.graph.directed_edges)
        assert bundle.instance_name != base.instance_name
    sc = family.instantiate(seed=3, instance_parameters={"num_zones": 6, "shared_cause_stride": 2})
    assert "Shared_Cause" in sc.graph.nodes()
