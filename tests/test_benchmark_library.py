from __future__ import annotations

import json
from pathlib import Path

from lcn_chain_graph import (
    BenchmarkFamilySpec,
    ChainGraph,
    FormulaPolicy,
    get_benchmark_family,
    list_benchmark_family_summaries,
    list_benchmark_suite_ids,
)
from lcn_chain_graph.artifacts import export_benchmark_bundle
from lcn_chain_graph.cli import main
from lcn_chain_graph.lcn import LCNModel


def _instance_directories(path: Path) -> list[Path]:
    return sorted((child for child in path.iterdir() if child.is_dir()), key=lambda item: item.name)


def _max_scope_size(family_bundle) -> int:
    return max(len(item.scope) for item in family_bundle.decomposition.families)


def test_family_registry_exposes_multiple_families_with_metadata() -> None:
    summaries = {summary.family_id: summary for summary in list_benchmark_family_summaries()}

    assert {
        "alarm_response",
        "alarm_cascade",
        "clinic_referral_chain",
        "clinic_triage",
        "maintenance_escalation",
        "specialist_board_chain",
        "wildfire_evacuation_chain",
    }.issubset(summaries)
    assert summaries["clinic_triage"].title == "Clinic Triage"
    assert summaries["clinic_triage"].structural_property
    assert summaries["maintenance_escalation"].default_instance_parameters == {"num_stages": 3}
    assert summaries["alarm_cascade"].default_instance_parameters == {"num_sites": 3}
    assert summaries["clinic_referral_chain"].default_instance_parameters == {"num_stages": 3, "team_size": 2}
    assert summaries["wildfire_evacuation_chain"].default_instance_parameters == {"num_zones": 3}
    assert summaries["specialist_board_chain"].default_instance_parameters == {"num_stages": 3, "board_size": 3}


def test_alarm_cascade_scales_problem_size_while_bounding_width() -> None:
    family = get_benchmark_family("alarm_cascade")
    small_bundle = family.instantiate(seed=61, instance_parameters={"num_sites": 3})
    large_bundle = family.instantiate(seed=61, instance_parameters={"num_sites": 12})

    assert small_bundle.instance_name == "alarm_cascade_sites3_seed0061"
    assert large_bundle.instance_name == "alarm_cascade_sites12_seed0061"
    assert len(large_bundle.graph.nodes()) > len(small_bundle.graph.nodes())
    assert _max_scope_size(small_bundle) == 3
    assert _max_scope_size(large_bundle) == 3
    assert large_bundle.queries[0].target == "Alarm_12"
    assert large_bundle.queries[1].target == "Call_12 and Concern_12"


def test_clinic_referral_chain_scales_width_with_team_size() -> None:
    family = get_benchmark_family("clinic_referral_chain")
    narrow_bundle = family.instantiate(seed=62, instance_parameters={"num_stages": 4, "team_size": 2})
    wide_bundle = family.instantiate(seed=62, instance_parameters={"num_stages": 4, "team_size": 5})

    assert narrow_bundle.instance_name == "clinic_referral_chain_stages4_team2_seed0062"
    assert wide_bundle.instance_name == "clinic_referral_chain_stages4_team5_seed0062"
    assert len(wide_bundle.graph.nodes()) > len(narrow_bundle.graph.nodes())
    assert _max_scope_size(wide_bundle) > _max_scope_size(narrow_bundle)
    assert wide_bundle.queries[0].target == "Decision_4"
    assert "Review_4_5" in wide_bundle.queries[1].target


def test_wildfire_evacuation_chain_scales_problem_size_while_bounding_width() -> None:
    family = get_benchmark_family("wildfire_evacuation_chain")
    small_bundle = family.instantiate(seed=63, instance_parameters={"num_zones": 3})
    large_bundle = family.instantiate(seed=63, instance_parameters={"num_zones": 15})

    assert small_bundle.instance_name == "wildfire_evacuation_chain_zones3_seed0063"
    assert large_bundle.instance_name == "wildfire_evacuation_chain_zones15_seed0063"
    assert len(large_bundle.graph.nodes()) > len(small_bundle.graph.nodes())
    assert _max_scope_size(small_bundle) == 3
    assert _max_scope_size(large_bundle) == 3
    assert large_bundle.queries[0].target == "Evacuation_15"
    assert large_bundle.queries[1].target == "Shelter_15 and Patrol_15"


def test_specialist_board_chain_scales_width_with_board_size() -> None:
    family = get_benchmark_family("specialist_board_chain")
    narrow_bundle = family.instantiate(seed=64, instance_parameters={"num_stages": 4, "board_size": 3})
    wide_bundle = family.instantiate(seed=64, instance_parameters={"num_stages": 4, "board_size": 6})

    assert narrow_bundle.instance_name == "specialist_board_chain_stages4_board3_seed0064"
    assert wide_bundle.instance_name == "specialist_board_chain_stages4_board6_seed0064"
    assert len(wide_bundle.graph.nodes()) > len(narrow_bundle.graph.nodes())
    assert _max_scope_size(wide_bundle) > _max_scope_size(narrow_bundle)
    assert wide_bundle.queries[0].target == "Decision_4"
    assert "Board_4_6" in wide_bundle.queries[1].target


def test_scalable_family_parameters_flow_into_queries_and_scenario() -> None:
    family = get_benchmark_family("maintenance_escalation")
    bundle = family.instantiate(seed=71, instance_parameters={"num_stages": 4})

    assert bundle.instance_name == "maintenance_escalation_stages4_seed0071"
    assert bundle.instance_parameters["num_stages"] == 4
    assert "Signal_4" in bundle.graph.nodes()
    assert bundle.queries[0].target == "Repair_4"
    assert "## Structural Property" in bundle.scenario_markdown
    assert "- num_stages: 4" in bundle.scenario_markdown


def test_family_formula_policy_customization_is_reflected_in_generated_sentences() -> None:
    def build_custom_graph(name: str, instance_parameters: dict[str, object]) -> ChainGraph:
        del instance_parameters
        graph = ChainGraph(name=name)
        graph.add_undirected_edge("SourceA", "SourceB")
        graph.add_undirected_edge("TargetA", "TargetB")
        for source in ("SourceA", "SourceB"):
            graph.add_directed_edge(source, "TargetA")
            graph.add_directed_edge(source, "TargetB")
        return graph

    family = BenchmarkFamilySpec(
        family_id="policy_demo",
        title="Policy Demo",
        narrative="A family used to verify formula-policy customization.",
        structural_property="Two undirected components are connected by directed links.",
        atom_descriptions={},
        graph_builder=build_custom_graph,
        default_formula_policy=FormulaPolicy(
            component_operator="or",
            conditioning_operator="or",
            include_atom_priors=False,
        ),
    )

    bundle = family.instantiate(seed=17)
    sentence_lines = [sentence.to_lcn_line() for sentence in bundle.lcn.sentences]

    assert any("P(SourceA or SourceB)" in line for line in sentence_lines)
    assert any("P(TargetA or TargetB)" in line for line in sentence_lines)
    assert any("P(TargetA or TargetB | SourceA or SourceB)" in line for line in sentence_lines)


def test_exported_artifacts_preserve_narrative_metadata_and_readability(tmp_path: Path) -> None:
    family = get_benchmark_family("clinic_triage")
    bundle = family.instantiate(seed=44)

    instance_dir = export_benchmark_bundle(bundle, tmp_path)
    metadata = json.loads((instance_dir / "metadata.json").read_text(encoding="utf-8"))
    scenario_text = (instance_dir / "scenario.md").read_text(encoding="utf-8")
    model = LCNModel.from_text((instance_dir / "model.lcn").read_text(encoding="utf-8"), name="clinic_export")

    assert metadata["benchmark_family"] == "clinic_triage"
    assert metadata["structural_property"]
    assert metadata["queries"][0]["label"] == "test_order_given_triage"
    assert scenario_text.startswith("# Clinic Triage Benchmark\n")
    assert "## Structural Property" in scenario_text
    assert "## Queries" in scenario_text
    assert model.narrative is not None
    assert model.narrative.title == "Clinic Triage"
    assert model.narrative.benchmark_family == "clinic_triage"


def test_cli_list_families_reports_family_metadata(capsys) -> None:
    assert main(["list-families"]) == 0

    payload = json.loads(capsys.readouterr().out)
    families = {entry["family_id"]: entry for entry in payload["families"]}
    assert families["alarm_response"]["query_count"] == 2
    assert families["clinic_triage"]["structural_property"]
    assert families["maintenance_escalation"]["default_instance_parameters"] == {"num_stages": 3}


def test_cli_generate_suite_creates_paper_ready_suite(tmp_path: Path) -> None:
    output_root = tmp_path / "suite_output"

    assert {"paper_ready_small", "maintenance_scaling", "benchmark_scaling_directions"}.issubset(
        list_benchmark_suite_ids()
    )
    assert main(["generate-suite", "paper_ready_small", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "paper_ready_small"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_dirs = _instance_directories(suite_dir)

    assert manifest["suite_id"] == "paper_ready_small"
    assert manifest["family_ids"] == ["alarm_response", "clinic_triage", "maintenance_escalation"]
    assert [path.name for path in instance_dirs] == [
        "alarm_response_seed0042",
        "clinic_triage_seed0048",
        "maintenance_escalation_stages4_seed0055",
    ]
    assert manifest["instances"][2]["instance_parameters"] == {"num_stages": 4}
    assert manifest["instances"][2]["queries"][0]["target"] == "Repair_4"
    assert (suite_dir / "maintenance_escalation_stages4_seed0055" / "scenario.md").exists()


def test_cli_generate_family_accepts_instance_parameters(tmp_path: Path) -> None:
    output_root = tmp_path / "param_family"

    assert (
        main(
            [
                "generate-family",
                "maintenance_escalation",
                "--output-dir",
                str(output_root),
                "--seed",
                "80",
                "--instance-parameter",
                "num_stages=5",
            ]
        )
        == 0
    )

    instance_dir = output_root / "maintenance_escalation_stages5_seed0080"
    metadata = json.loads((instance_dir / "metadata.json").read_text(encoding="utf-8"))
    assert instance_dir.exists()
    assert metadata["instance_parameters"] == {"num_stages": 5}
    assert metadata["queries"][0]["target"] == "Repair_5"


def test_cli_generate_suite_across_sizes_remains_decomposable_and_complete(tmp_path: Path) -> None:
    output_root = tmp_path / "scaling_suite"

    assert main(["generate-suite", "maintenance_scaling", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "maintenance_scaling"
    expected_instances = [
        "maintenance_escalation_stages2_seed0064",
        "maintenance_escalation_stages3_seed0064",
        "maintenance_escalation_stages4_seed0064",
    ]
    assert [path.name for path in _instance_directories(suite_dir)] == expected_instances

    for instance_name in expected_instances:
        instance_dir = suite_dir / instance_name
        assert {child.name for child in instance_dir.iterdir()} == {
            "decomposition.json",
            "graph.json",
            "metadata.json",
            "model.lcn",
            "scenario.md",
            "skeleton.json",
        }
        decomposition = json.loads((instance_dir / "decomposition.json").read_text(encoding="utf-8"))
        scenario = (instance_dir / "scenario.md").read_text(encoding="utf-8")
        model_text = (instance_dir / "model.lcn").read_text(encoding="utf-8")
        assert decomposition["families"]
        assert scenario.startswith("# Maintenance Escalation Benchmark\n")
        assert "# Title: Maintenance Escalation" in model_text


def test_cli_generate_new_scaling_direction_suite(tmp_path: Path) -> None:
    output_root = tmp_path / "direction_suite"

    assert main(["generate-suite", "benchmark_scaling_directions", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "benchmark_scaling_directions"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_names = [path.name for path in _instance_directories(suite_dir)]

    assert manifest["family_ids"] == ["alarm_cascade", "clinic_referral_chain"]
    assert instance_names == [
        "alarm_cascade_sites8_seed0072",
        "clinic_referral_chain_stages4_team4_seed0073",
    ]
    assert manifest["instances"][0]["instance_parameters"] == {"num_sites": 8}
    assert manifest["instances"][1]["instance_parameters"] == {"num_stages": 4, "team_size": 4}


def test_cli_generate_paper_scaling_direction_suite(tmp_path: Path) -> None:
    output_root = tmp_path / "paper_direction_suite"

    assert main(["generate-suite", "paper_scaling_directions", "--output-dir", str(output_root)]) == 0

    suite_dir = output_root / "paper_scaling_directions"
    manifest = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
    instance_names = [path.name for path in _instance_directories(suite_dir)]

    assert manifest["family_ids"] == ["wildfire_evacuation_chain", "specialist_board_chain"]
    assert instance_names == [
        "specialist_board_chain_stages5_board5_seed0075",
        "wildfire_evacuation_chain_zones10_seed0074",
    ]
    assert manifest["instances"][0]["instance_parameters"] == {"num_zones": 10}
    assert manifest["instances"][1]["instance_parameters"] == {"num_stages": 5, "board_size": 5}


def test_cli_generate_family_supports_alarm_cascade_and_referral_chain_parameters(tmp_path: Path) -> None:
    output_root = tmp_path / "new_families"

    assert (
        main(
            [
                "generate-family",
                "alarm_cascade",
                "--output-dir",
                str(output_root),
                "--seed",
                "81",
                "--instance-parameter",
                "num_sites=6",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "generate-family",
                "clinic_referral_chain",
                "--output-dir",
                str(output_root),
                "--seed",
                "82",
                "--instance-parameter",
                "num_stages=4",
                "--instance-parameter",
                "team_size=3",
            ]
        )
        == 0
    )

    alarm_metadata = json.loads(
        (output_root / "alarm_cascade_sites6_seed0081" / "metadata.json").read_text(encoding="utf-8")
    )
    clinic_metadata = json.loads(
        (output_root / "clinic_referral_chain_stages4_team3_seed0082" / "metadata.json").read_text(
            encoding="utf-8"
        )
    )

    assert alarm_metadata["instance_parameters"] == {"num_sites": 6}
    assert clinic_metadata["instance_parameters"] == {"num_stages": 4, "team_size": 3}
    assert clinic_metadata["queries"][0]["target"] == "Decision_4"


def test_cli_generate_family_supports_paper_scaling_family_parameters(tmp_path: Path) -> None:
    output_root = tmp_path / "paper_families"

    assert (
        main(
            [
                "generate-family",
                "wildfire_evacuation_chain",
                "--output-dir",
                str(output_root),
                "--seed",
                "83",
                "--instance-parameter",
                "num_zones=9",
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "generate-family",
                "specialist_board_chain",
                "--output-dir",
                str(output_root),
                "--seed",
                "84",
                "--instance-parameter",
                "num_stages=4",
                "--instance-parameter",
                "board_size=5",
            ]
        )
        == 0
    )

    wildfire_metadata = json.loads(
        (output_root / "wildfire_evacuation_chain_zones9_seed0083" / "metadata.json").read_text(encoding="utf-8")
    )
    board_metadata = json.loads(
        (output_root / "specialist_board_chain_stages4_board5_seed0084" / "metadata.json").read_text(
            encoding="utf-8"
        )
    )

    assert wildfire_metadata["instance_parameters"] == {"num_zones": 9}
    assert board_metadata["instance_parameters"] == {"num_stages": 4, "board_size": 5}
    assert board_metadata["queries"][0]["target"] == "Decision_4"


def test_cli_structural_report_emits_width_and_scope_summary(tmp_path: Path) -> None:
    output_root = tmp_path / "report_family"

    assert (
        main(
            [
                "generate-family",
                "specialist_board_chain",
                "--output-dir",
                str(output_root),
                "--seed",
                "85",
                "--instance-parameter",
                "num_stages=4",
                "--instance-parameter",
                "board_size=5",
            ]
        )
        == 0
    )

    model_path = output_root / "specialist_board_chain_stages4_board5_seed0085" / "model.lcn"
    report_path = tmp_path / "structural_report.json"
    assert main(["structural-report", str(model_path), "--output-json", str(report_path)]) == 0

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["benchmark_family"] == "specialist_board_chain"
    assert report["is_chain_graph"] is True
    assert report["num_families"] == 12
    assert report["max_family_scope_size"] == 6
    assert report["width_proxy"] == 5
    assert max(report["family_scope_sizes"]) == 6


def test_parameterized_family_batch_generation_is_deterministic(tmp_path: Path) -> None:
    output_one = tmp_path / "batch_one"
    output_two = tmp_path / "batch_two"

    command = [
        "generate-family",
        "maintenance_escalation",
        "--output-dir",
        str(output_one),
        "--count",
        "2",
        "--seed",
        "90",
        "--instance-parameter",
        "num_stages=4",
    ]
    assert main(command) == 0

    command[3] = str(output_two)
    assert main(command) == 0

    names_one = [path.name for path in _instance_directories(output_one)]
    names_two = [path.name for path in _instance_directories(output_two)]
    assert names_one == [
        "maintenance_escalation_stages4_seed0090",
        "maintenance_escalation_stages4_seed0091",
    ]
    assert names_one == names_two

    for name in names_one:
        assert (output_one / name / "metadata.json").read_text(encoding="utf-8") == (
            output_two / name / "metadata.json"
        ).read_text(encoding="utf-8")
        assert (output_one / name / "scenario.md").read_text(encoding="utf-8") == (
            output_two / name / "scenario.md"
        ).read_text(encoding="utf-8")