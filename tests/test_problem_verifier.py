from __future__ import annotations

import json
from pathlib import Path
from typing import cast

from lcn_chain_graph.cli import main
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.models import FormulaSpec, LCNSentence
from lcn_chain_graph.problem_verifier import build_problem_verification_report


def test_cli_verify_problem_reports_chain_graph_and_exact_validation(tmp_path: Path) -> None:
    model_path = Path(__file__).resolve().parents[1] / "examples" / "demo_chain.lcn"
    output_json = tmp_path / "verification.json"

    assert main(["verify-problem", str(model_path), "--output-json", str(output_json)]) == 0

    payload = json.loads(output_json.read_text(encoding="utf-8"))
    assert payload["structure_validation"]["is_chain_graph"] is True
    assert payload["decomposition_plan"]["strategy"] == "chain_graph_decomposition"
    assert payload["assignment_verification"]["all_sentence_assignments_valid"] is True
    assert payload["exact_validation"]["status"] == "executed"
    assert payload["exact_validation"]["all_sentence_fractions_match"] is True
    assert payload["problem_statistics"]["num_nodes"] == 5
    assert payload["problem_statistics"]["num_functions"] == 6
    assert payload["problem_statistics"]["max_domain_size"] == 2
    assert payload["problem_statistics"]["decomposition_width"] == 2


def test_problem_verifier_falls_back_for_non_chain_graphs() -> None:
    model = LCNModel(name="non_chain_graph_demo")
    model.add_sentence(
        LCNSentence(
            label="m1",
            lower=0.2,
            phi=FormulaSpec("A and B"),
            upper=0.5,
        )
    )
    model.add_sentence(
        LCNSentence(
            label="c1",
            lower=0.3,
            phi=FormulaSpec("B"),
            upper=0.6,
            given=FormulaSpec("A"),
        )
    )

    report = build_problem_verification_report(model, exact_max_atoms=4)
    structure_validation = cast(dict[str, object], report["structure_validation"])
    decomposition_plan = cast(dict[str, object], report["decomposition_plan"])
    assignment_verification = cast(dict[str, object], report["assignment_verification"])
    exact_validation = cast(dict[str, object], report["exact_validation"])
    problem_statistics = cast(dict[str, object], report["problem_statistics"])

    assert structure_validation["is_chain_graph"] is False
    assert decomposition_plan["strategy"] == "heuristic_component_order"
    assert structure_validation["internal_directed_edges"] == [["A", "B"]]
    assert assignment_verification["all_sentence_assignments_valid"] is True
    assert exact_validation["status"] == "executed"
    assert exact_validation["all_sentence_fractions_match"] is True
    assert problem_statistics["num_nodes"] == 2
    assert problem_statistics["num_functions"] == 2
    assert problem_statistics["decomposition_width"] == 1