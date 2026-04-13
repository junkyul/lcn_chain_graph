from __future__ import annotations

from dataclasses import dataclass

from lcn_chain_graph.decomposition import LCNDecomposition
from lcn_chain_graph.lcn import LCNModel


def _component_id(component: tuple[str, ...]) -> str:
    return "component:" + "+".join(component)


@dataclass(frozen=True)
class LocalSubproblem:
    identifier: str
    child_component: tuple[str, ...]
    scope: tuple[str, ...]
    sentence_labels: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "identifier": self.identifier,
            "child_component": list(self.child_component),
            "scope": list(self.scope),
            "sentence_labels": list(self.sentence_labels),
        }


@dataclass(frozen=True)
class MessageEdge:
    source: str
    target: str
    message_kind: str
    scope: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "target": self.target,
            "message_kind": self.message_kind,
            "scope": list(self.scope),
        }


@dataclass
class InferenceSkeleton:
    execution_order: tuple[str, ...]
    subproblems: tuple[LocalSubproblem, ...]
    message_edges: tuple[MessageEdge, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "execution_order": list(self.execution_order),
            "subproblems": [subproblem.to_dict() for subproblem in self.subproblems],
            "message_edges": [edge.to_dict() for edge in self.message_edges],
        }


class InferenceSkeletonBuilder:
    @staticmethod
    def from_lcn(lcn: LCNModel) -> InferenceSkeleton:
        decomposition = LCNDecomposition.from_lcn(lcn)
        return InferenceSkeletonBuilder.from_decomposition(decomposition)

    @staticmethod
    def from_decomposition(decomposition: LCNDecomposition) -> InferenceSkeleton:
        execution_order = tuple(_component_id(family.child_component) for family in decomposition.families)
        subproblems: list[LocalSubproblem] = []
        message_edges: list[MessageEdge] = []

        for index, family in enumerate(decomposition.families, start=1):
            factor_id = f"subproblem:{index}"
            child_id = _component_id(family.child_component)
            subproblems.append(
                LocalSubproblem(
                    identifier=factor_id,
                    child_component=family.child_component,
                    scope=family.scope,
                    sentence_labels=family.sentence_labels,
                )
            )
            message_edges.append(
                MessageEdge(
                    source=factor_id,
                    target=child_id,
                    message_kind="factor_to_component",
                    scope=family.child_component,
                )
            )
            message_edges.append(
                MessageEdge(
                    source=child_id,
                    target=factor_id,
                    message_kind="component_to_factor",
                    scope=family.scope,
                )
            )
            for parent_component in family.parent_components:
                parent_id = _component_id(parent_component)
                message_edges.append(
                    MessageEdge(
                        source=parent_id,
                        target=factor_id,
                        message_kind="parent_context",
                        scope=parent_component,
                    )
                )
                message_edges.append(
                    MessageEdge(
                        source=factor_id,
                        target=parent_id,
                        message_kind="feedback_placeholder",
                        scope=family.scope,
                    )
                )

        return InferenceSkeleton(
            execution_order=execution_order,
            subproblems=tuple(subproblems),
            message_edges=tuple(message_edges),
        )
