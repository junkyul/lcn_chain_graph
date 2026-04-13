from __future__ import annotations

from dataclasses import dataclass

from lcn_chain_graph.chain_graph import ChainGraph, Component
from lcn_chain_graph.lcn import LCNModel


@dataclass(frozen=True)
class DecompositionFamily:
    child_component: Component
    parent_components: tuple[Component, ...]
    scope: tuple[str, ...]
    sentence_labels: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "child_component": list(self.child_component),
            "parent_components": [list(component) for component in self.parent_components],
            "scope": list(self.scope),
            "sentence_labels": list(self.sentence_labels),
        }


@dataclass
class LCNDecomposition:
    lcn: LCNModel
    structure: ChainGraph
    families: tuple[DecompositionFamily, ...]

    @classmethod
    def from_lcn(cls, lcn: LCNModel) -> "LCNDecomposition":
        structure = lcn.derive_structure()
        if not structure.is_chain_graph():
            raise ValueError("Derived LCN structure is not a chain graph.")

        families: list[DecompositionFamily] = []
        for child_component in structure.topological_components():
            parent_components = structure.parent_components(child_component)
            scope = structure.family_scope(child_component)
            scope_set = set(scope)
            sentence_labels = tuple(
                sentence.label
                for sentence in lcn.sentences
                if set(sentence.atoms()).issubset(scope_set)
            )
            families.append(
                DecompositionFamily(
                    child_component=child_component,
                    parent_components=parent_components,
                    scope=scope,
                    sentence_labels=sentence_labels,
                )
            )
        return cls(lcn=lcn, structure=structure, families=tuple(families))

    def to_dict(self) -> dict[str, object]:
        return {
            "lcn_name": self.lcn.name,
            "structure": self.structure.to_dict(),
            "families": [family.to_dict() for family in self.families],
        }
