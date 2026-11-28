from __future__ import annotations

import pytest

from lcn_chain_graph.decomposition import LCNDecomposition
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.models import FormulaSpec, LCNSentence, NarrativeSpec


def test_lcn_roundtrip_preserves_narrative_metadata_and_atom_descriptions() -> None:
    model = LCNModel(
        name="roundtrip_comments",
        narrative=NarrativeSpec(
            title="Alarm Scenario",
            summary="A simple alarm network for comment parsing.",
            benchmark_family="alarm_roundtrip_fixture",
            atom_descriptions={
                "Alarm": "Alarm is triggered.",
                "Burglary": "Burglary occurs.",
            },
        ),
    )
    model.add_sentence(
        LCNSentence(
            label="s1",
            lower=0.2,
            phi=FormulaSpec("Alarm"),
            upper=0.4,
            given=FormulaSpec("Burglary"),
        )
    )

    text = model.to_lcn_text()
    parsed = LCNModel.from_text(text, name="parsed_roundtrip")

    assert parsed.narrative is not None
    assert parsed.narrative.title == "Alarm Scenario"
    assert parsed.narrative.summary == "A simple alarm network for comment parsing."
    assert parsed.narrative.benchmark_family == "alarm_roundtrip_fixture"
    assert parsed.atoms["Alarm"].description == "Alarm is triggered."
    assert parsed.atoms["Burglary"].description == "Burglary occurs."
    assert parsed.to_lcn_text() == text


def test_structure_derivation_uses_marginal_and_conditional_sentences() -> None:
    model = LCNModel(name="structure_demo")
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
            phi=FormulaSpec("C"),
            upper=0.6,
            given=FormulaSpec("A and D"),
        )
    )

    structure = model.derive_structure()

    assert frozenset(("A", "B")) in structure.undirected_edges
    assert structure.directed_edges == {("A", "C"), ("D", "C")}
    assert structure.is_chain_graph()


def test_decomposition_rejects_non_chain_graph_lcn() -> None:
    model = LCNModel(name="invalid_decomposition")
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

    with pytest.raises(ValueError, match="not a chain graph"):
        LCNDecomposition.from_lcn(model)

def test_tau_flag_is_written_and_parsed() -> None:
    from lcn_chain_graph.lcn import LCNModel
    text = (
        "a: 0.1 <= P(X and Y) <= 0.3\n"
        "b: 0.2 <= P(Z | X) <= 0.6\n"
        "c: 0.1 <= P(U or V) <= 0.4 ; False\n"
    )
    model = LCNModel.from_text(text)
    lines = [s.to_lcn_line() for s in model.sentences]
    assert lines[0].endswith("; True")       # implicit multi-atom phi
    assert not lines[1].endswith("True")     # single-atom phi: no flag
    assert lines[2].endswith("; False")      # explicit False is kept
    graph = model.derive_structure()
    assert frozenset(("X", "Y")) in graph.undirected_edges
    assert frozenset(("U", "V")) not in graph.undirected_edges
    again = LCNModel.from_text("\n".join(lines) + "\n")
    assert [s.to_lcn_line() for s in again.sentences] == lines
