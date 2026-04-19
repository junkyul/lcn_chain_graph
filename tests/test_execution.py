from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from lcn_chain_graph.chain_graph import ChainGraph
from lcn_chain_graph.converters import chain_graph_to_lcn
from lcn_chain_graph.execution import (
    ExecutionHookResult,
    ExperimentalExecutionRunner,
    MissingOptionalDependencyError,
    build_python_callable_execution_hook,
    build_truth_table_execution_hook,
)
from lcn_chain_graph.parameterization import IntervalParameterizer
from lcn_chain_graph.cli import main


def _build_demo_model():
    graph = ChainGraph(name="execution_demo")
    for node in ("A", "B", "C"):
        graph.add_node(node)
    graph.add_undirected_edge("A", "B")
    graph.add_directed_edge("A", "C")
    graph.add_directed_edge("B", "C")
    return chain_graph_to_lcn(graph, parameterizer=IntervalParameterizer(seed=11))


def test_execution_runner_assembles_local_subproblems_from_decomposition() -> None:
    runner = ExperimentalExecutionRunner.from_lcn(_build_demo_model())

    subproblems = runner.assemble_subproblems()

    assert len(subproblems) == 2
    assert subproblems[0].identifier == "subproblem:1"
    assert subproblems[0].child_component == ("A", "B")
    assert subproblems[0].parent_components == ()
    assert subproblems[0].scope == ("A", "B")
    assert any(sentence.label.startswith("component_") for sentence in subproblems[0].sentences)

    assert subproblems[1].identifier == "subproblem:2"
    assert subproblems[1].child_component == ("C",)
    assert subproblems[1].parent_components == (("A", "B"),)
    assert subproblems[1].scope == ("A", "B", "C")
    assert any(sentence.label.startswith("link_") for sentence in subproblems[1].sentences)


def test_execution_run_summary_serializes_truth_table_results() -> None:
    runner = ExperimentalExecutionRunner.from_lcn(_build_demo_model())

    summary = runner.run(hook=build_truth_table_execution_hook(max_scope_size=4), hook_name="truth-table")
    payload = cast(dict[str, Any], summary.to_dict())

    assert payload["experimental"] is True
    assert payload["hook_name"] == "truth-table"
    assert payload["summary"]["num_subproblems"] == 2
    assert payload["summary"]["status_counts"] == {"executed": 2}

    first_result = payload["subproblem_results"][0]
    assert first_result["status"] == "executed"
    assert first_result["payload"]["scope_assignment_count"] == 4
    assert first_result["sentence_results"]


def test_execution_runner_uses_custom_hook_in_execution_order() -> None:
    runner = ExperimentalExecutionRunner.from_lcn(_build_demo_model())
    visited: list[str] = []

    def hook(subproblem):
        visited.append(subproblem.identifier)
        return ExecutionHookResult(
            status="executed",
            diagnostics=("custom hook ran",),
            payload={"visited": subproblem.identifier},
        )

    summary = runner.run(hook=hook, hook_name="custom")

    assert visited == ["subproblem:1", "subproblem:2"]
    assert [result.payload["visited"] for result in summary.subproblem_results] == visited


def test_execution_runner_marks_missing_optional_dependencies_as_unavailable() -> None:
    runner = ExperimentalExecutionRunner.from_lcn(_build_demo_model())

    def hook(subproblem):
        raise MissingOptionalDependencyError(f"missing optional package for {subproblem.identifier}")

    summary = runner.run(hook=hook, hook_name="optional-demo")

    payload = cast(dict[str, Any], summary.to_dict())
    assert payload["summary"]["status_counts"] == {"unavailable": 2}
    assert all(result.status == "unavailable" for result in summary.subproblem_results)
    assert all("missing optional package" in result.diagnostics[0] for result in summary.subproblem_results)


def test_truth_table_hook_skips_subproblems_above_scope_limit() -> None:
    runner = ExperimentalExecutionRunner.from_lcn(_build_demo_model())

    summary = runner.run(hook=build_truth_table_execution_hook(max_scope_size=2), hook_name="truth-table")

    assert [result.status for result in summary.subproblem_results] == ["executed", "skipped"]
    assert "max_scope_size=2" in summary.subproblem_results[1].diagnostics[0]


def test_python_callable_execution_adapter_imports_external_hook() -> None:
    runner = ExperimentalExecutionRunner.from_lcn(_build_demo_model())

    summary = runner.run(
        hook=build_python_callable_execution_hook(
            "tests.fixtures.execution_adapters:counting_hook",
            hook_parameters={"note": "fixture"},
        ),
        hook_name="python-callable:tests.fixtures.execution_adapters:counting_hook",
    )

    assert all(result.status == "executed" for result in summary.subproblem_results)
    assert all(result.payload["adapter"] == "counting_hook" for result in summary.subproblem_results)
    assert all(result.payload["note"] == "fixture" for result in summary.subproblem_results)


def test_cli_experimental_execution_writes_summary_json(tmp_path: Path) -> None:
    output_json = tmp_path / "execution.json"
    model_path = Path(__file__).resolve().parents[1] / "examples" / "demo_chain.lcn"

    assert (
        main(
            [
                "experimental-execution",
                str(model_path),
                "--hook",
                "truth-table",
                "--output-json",
                str(output_json),
            ]
        )
        == 0
    )

    payload = cast(dict[str, Any], json.loads(output_json.read_text(encoding="utf-8")))
    assert payload["experimental"] is True
    assert payload["hook_name"] == "truth-table"
    assert payload["summary"]["num_subproblems"] >= 1
    assert payload["summary"]["status_counts"]["executed"] >= 1


def test_cli_experimental_execution_supports_python_callable_adapter(tmp_path: Path) -> None:
    output_json = tmp_path / "python_callable_execution.json"
    model_path = Path(__file__).resolve().parents[1] / "examples" / "demo_chain.lcn"

    assert (
        main(
            [
                "experimental-execution",
                str(model_path),
                "--hook",
                "python-callable",
                "--callable-path",
                "tests.fixtures.execution_adapters:counting_hook",
                "--hook-parameter",
                "note=cli-fixture",
                "--output-json",
                str(output_json),
            ]
        )
        == 0
    )

    payload = cast(dict[str, Any], json.loads(output_json.read_text(encoding="utf-8")))
    assert payload["hook_name"] == "python-callable:tests.fixtures.execution_adapters:counting_hook"
    assert payload["summary"]["status_counts"]["executed"] >= 1
    assert payload["subproblem_results"][0]["payload"]["adapter"] == "counting_hook"
    assert payload["subproblem_results"][0]["payload"]["note"] == "cli-fixture"


def test_cli_python_callable_hook_requires_callable_path() -> None:
    model_path = Path(__file__).resolve().parents[1] / "examples" / "demo_chain.lcn"

    with pytest.raises(ValueError, match="requires --callable-path"):
        main([
            "experimental-execution",
            str(model_path),
            "--hook",
            "python-callable",
        ])