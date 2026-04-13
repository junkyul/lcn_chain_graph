from __future__ import annotations

from lcn_chain_graph.decomposition import LCNDecomposition
from lcn_chain_graph.inference_skeleton import InferenceSkeletonBuilder
from lcn_chain_graph.lcn import LCNModel


def build_structural_report(model: LCNModel) -> dict[str, object]:
    structure = model.derive_structure()
    component_sizes = [len(component) for component in structure.topological_components()] if structure.is_chain_graph() else []
    payload: dict[str, object] = {
        "lcn_name": model.name,
        "benchmark_family": model.narrative.benchmark_family if model.narrative is not None else "",
        "title": model.narrative.title if model.narrative is not None else "",
        "num_atoms": len(model.atoms),
        "num_sentences": len(model.sentences),
        "is_chain_graph": structure.is_chain_graph(),
        "num_components": len(structure.chain_components()),
        "component_sizes": component_sizes,
        "num_families": 0,
        "family_scope_sizes": [],
        "max_family_scope_size": 0,
        "width_proxy": 0,
        "max_child_component_size": max(component_sizes, default=0),
        "max_parent_component_size": 0,
        "max_parent_count": 0,
        "has_compound_parent_components": False,
        "execution_order": [],
        "num_subproblems": 0,
        "num_message_edges": 0,
    }

    if not structure.is_chain_graph():
        return payload

    decomposition = LCNDecomposition.from_lcn(model)
    skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)
    family_scope_sizes = [len(family.scope) for family in decomposition.families]
    child_component_sizes = [len(family.child_component) for family in decomposition.families]
    parent_counts = [len(family.parent_components) for family in decomposition.families]
    parent_component_sizes = [
        len(parent_component)
        for family in decomposition.families
        for parent_component in family.parent_components
    ]

    payload.update(
        {
            "num_families": len(decomposition.families),
            "family_scope_sizes": family_scope_sizes,
            "max_family_scope_size": max(family_scope_sizes, default=0),
            "width_proxy": max(max(family_scope_sizes, default=0) - 1, 0),
            "max_child_component_size": max(child_component_sizes, default=0),
            "max_parent_component_size": max(parent_component_sizes, default=0),
            "max_parent_count": max(parent_counts, default=0),
            "has_compound_parent_components": any(size > 1 for size in parent_component_sizes),
            "execution_order": list(skeleton.execution_order),
            "num_subproblems": len(skeleton.subproblems),
            "num_message_edges": len(skeleton.message_edges),
        }
    )
    return payload