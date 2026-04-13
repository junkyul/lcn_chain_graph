from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from typing import cast

from lcn_chain_graph.chain_graph import ChainGraph, Component
from lcn_chain_graph.decomposition import LCNDecomposition
from lcn_chain_graph.execution import ExecutionSubproblem, build_truth_table_execution_hook
from lcn_chain_graph.inference_skeleton import InferenceSkeletonBuilder
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.models import LCNSentence
from lcn_chain_graph.reports import build_structural_report


@dataclass(frozen=True)
class VerificationFamily:
    identifier: str
    child_component: Component
    parent_components: tuple[Component, ...]
    scope: tuple[str, ...]
    sentence_labels: tuple[str, ...]
    source: str

    def to_dict(self) -> dict[str, object]:
        return {
            "identifier": self.identifier,
            "child_component": list(self.child_component),
            "parent_components": [list(component) for component in self.parent_components],
            "scope": list(self.scope),
            "sentence_labels": list(self.sentence_labels),
            "source": self.source,
        }


def _component_identifier(component: Component) -> str:
    return "component:" + "+".join(component)


def _family_identifier(index: int) -> str:
    return f"family:{index}"


def _component_edge_payloads(
    components: tuple[Component, ...],
    component_edges: set[tuple[int, int]],
) -> list[dict[str, object]]:
    return [
        {
            "source": list(components[source_index]),
            "target": list(components[target_index]),
        }
        for source_index, target_index in sorted(component_edges)
    ]


def _component_graph_details(
    structure: ChainGraph,
) -> tuple[
    tuple[Component, ...],
    set[tuple[int, int]],
    tuple[tuple[str, str], ...],
]:
    components = structure.chain_components()
    component_index = structure.component_index()
    component_edges: set[tuple[int, int]] = set()
    internal_directed_edges: list[tuple[str, str]] = []

    for source, target in sorted(structure.directed_edges):
        source_index = component_index[source]
        target_index = component_index[target]
        if source_index == target_index:
            internal_directed_edges.append((source, target))
            continue
        component_edges.add((source_index, target_index))

    return components, component_edges, tuple(internal_directed_edges)


def _ordered_component_indexes(
    components: tuple[Component, ...],
    component_edges: set[tuple[int, int]],
) -> tuple[list[int], bool, list[int]]:
    indegree: defaultdict[int, int] = defaultdict(int)
    adjacency: defaultdict[int, set[int]] = defaultdict(set)
    for source_index, target_index in component_edges:
        if target_index not in adjacency[source_index]:
            adjacency[source_index].add(target_index)
            indegree[target_index] += 1

    queue = deque(sorted(index for index in range(len(components)) if indegree[index] == 0))
    ordered_indexes: list[int] = []
    visited: set[int] = set()
    while queue:
        current = queue.popleft()
        ordered_indexes.append(current)
        visited.add(current)
        for neighbor in sorted(adjacency[current]):
            indegree[neighbor] -= 1
            if indegree[neighbor] == 0:
                queue.append(neighbor)

    remaining = [index for index in range(len(components)) if index not in visited]
    ordered_indexes.extend(remaining)
    return ordered_indexes, len(remaining) == 0, remaining


def _build_fallback_families(model: LCNModel, structure: ChainGraph) -> dict[str, object]:
    components, component_edges, internal_directed_edges = _component_graph_details(structure)
    ordered_indexes, is_complete_topological_order, cyclic_indexes = _ordered_component_indexes(
        components,
        component_edges,
    )
    ordered_components = tuple(components[index] for index in ordered_indexes)
    order_positions = {component_index: position for position, component_index in enumerate(ordered_indexes)}
    cyclic_index_set = set(cyclic_indexes)
    sentence_labels_by_scope: list[VerificationFamily] = []

    for family_index, component_index in enumerate(ordered_indexes, start=1):
        child_component = components[component_index]
        parent_indexes = {
            source_index
            for source_index, target_index in component_edges
            if target_index == component_index and source_index != component_index
        }
        parent_components = tuple(
            ordered_component
            for ordered_component_index, ordered_component in zip(ordered_indexes, ordered_components, strict=True)
            if ordered_component_index in parent_indexes
        )
        scope = tuple(sorted({atom for component in (child_component,) + parent_components for atom in component}))
        scope_set = set(scope)
        sentence_labels = tuple(
            sentence.label
            for sentence in model.sentences
            if set(sentence.atoms()).issubset(scope_set)
        )
        sentence_labels_by_scope.append(
            VerificationFamily(
                identifier=_family_identifier(family_index),
                child_component=child_component,
                parent_components=parent_components,
                scope=scope,
                sentence_labels=sentence_labels,
                source="heuristic_component_order",
            )
        )

    cyclic_component_edges = [
        {
            "source": list(components[source_index]),
            "target": list(components[target_index]),
        }
        for source_index, target_index in sorted(component_edges)
        if source_index in cyclic_index_set and target_index in cyclic_index_set
    ]
    ordering_respects_parent_edges = all(
        order_positions[source_index] < order_positions[target_index]
        for source_index, target_index in component_edges
    )

    return {
        "strategy": "heuristic_component_order",
        "ordered_components": ordered_components,
        "execution_order": tuple(_component_identifier(component) for component in ordered_components),
        "families": tuple(sentence_labels_by_scope),
        "structure_validation": {
            "is_chain_graph": False,
            "chain_components": [list(component) for component in components],
            "ordered_components": [list(component) for component in ordered_components],
            "component_edges": _component_edge_payloads(components, component_edges),
            "internal_directed_edges": [list(edge) for edge in internal_directed_edges],
            "cyclic_component_edges": cyclic_component_edges,
            "used_fallback_order": True,
            "is_complete_topological_order": is_complete_topological_order,
            "ordering_respects_parent_edges": ordering_respects_parent_edges,
        },
    }


def _build_chain_graph_families(model: LCNModel, structure: ChainGraph) -> dict[str, object]:
    decomposition = LCNDecomposition.from_lcn(model)
    skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)
    families = tuple(
        VerificationFamily(
            identifier=_family_identifier(index),
            child_component=family.child_component,
            parent_components=family.parent_components,
            scope=family.scope,
            sentence_labels=family.sentence_labels,
            source="chain_graph_decomposition",
        )
        for index, family in enumerate(decomposition.families, start=1)
    )
    ordered_components = structure.topological_components()
    components, component_edges, internal_directed_edges = _component_graph_details(structure)

    return {
        "strategy": "chain_graph_decomposition",
        "ordered_components": ordered_components,
        "execution_order": skeleton.execution_order,
        "families": families,
        "structure_validation": {
            "is_chain_graph": True,
            "chain_components": [list(component) for component in components],
            "ordered_components": [list(component) for component in ordered_components],
            "component_edges": _component_edge_payloads(components, component_edges),
            "internal_directed_edges": [list(edge) for edge in internal_directed_edges],
            "cyclic_component_edges": [],
            "used_fallback_order": False,
            "is_complete_topological_order": True,
            "ordering_respects_parent_edges": True,
        },
    }


def _build_sentence_assignment_report(
    model: LCNModel,
    families: tuple[VerificationFamily, ...],
) -> dict[str, object]:
    family_scope_lookup = {family.identifier: set(family.scope) for family in families}
    actual_assignments: defaultdict[str, list[str]] = defaultdict(list)
    for family in families:
        for sentence_label in family.sentence_labels:
            actual_assignments[sentence_label].append(family.identifier)

    sentence_reports: list[dict[str, object]] = []
    all_sentences_assigned = True
    all_assignments_match_expected_rule = True
    all_assigned_scopes_cover_sentence_atoms = True

    for sentence in model.sentences:
        atoms = tuple(sentence.atoms())
        atom_set = set(atoms)
        expected_family_ids = [
            family.identifier
            for family in families
            if atom_set.issubset(set(family.scope))
        ]
        actual_family_ids = actual_assignments.get(sentence.label, [])
        has_assignment = len(actual_family_ids) > 0
        scopes_cover_sentence_atoms = all(
            atom_set.issubset(family_scope_lookup[family_id])
            for family_id in actual_family_ids
        )
        matches_expected_rule = actual_family_ids == expected_family_ids

        all_sentences_assigned = all_sentences_assigned and has_assignment
        all_assignments_match_expected_rule = all_assignments_match_expected_rule and matches_expected_rule
        all_assigned_scopes_cover_sentence_atoms = (
            all_assigned_scopes_cover_sentence_atoms and scopes_cover_sentence_atoms
        )
        sentence_reports.append(
            {
                "label": sentence.label,
                "role": sentence.role,
                "atoms": list(atoms),
                "expected_family_ids": expected_family_ids,
                "actual_family_ids": actual_family_ids,
                "assignment_count": len(actual_family_ids),
                "has_assignment": has_assignment,
                "scopes_cover_sentence_atoms": scopes_cover_sentence_atoms,
                "matches_expected_rule": matches_expected_rule,
            }
        )

    return {
        "assignment_rule": "inclusive_scope_cover",
        "all_sentences_assigned": all_sentences_assigned,
        "all_assignments_match_expected_rule": all_assignments_match_expected_rule,
        "all_assigned_scopes_cover_sentence_atoms": all_assigned_scopes_cover_sentence_atoms,
        "all_sentence_assignments_valid": (
            all_sentences_assigned
            and all_assignments_match_expected_rule
            and all_assigned_scopes_cover_sentence_atoms
        ),
        "sentences": sentence_reports,
    }


def _build_problem_statistics(
    model: LCNModel,
    families: tuple[VerificationFamily, ...],
) -> dict[str, object]:
    sentence_statistics: list[dict[str, object]] = []
    phi_atom_counts: list[int] = []
    given_atom_counts: list[int] = []
    total_atom_counts: list[int] = []

    for sentence in model.sentences:
        phi_atom_count = len(sentence.phi.atoms())
        given_atom_count = len(sentence.given.atoms()) if sentence.given is not None else 0
        total_atom_count = len(sentence.atoms())
        phi_atom_counts.append(phi_atom_count)
        given_atom_counts.append(given_atom_count)
        total_atom_counts.append(total_atom_count)
        sentence_statistics.append(
            {
                "label": sentence.label,
                "role": sentence.role,
                "phi_atom_count": phi_atom_count,
                "given_atom_count": given_atom_count,
                "total_atom_count": total_atom_count,
            }
        )

    family_scope_sizes = [len(family.scope) for family in families]
    component_sizes = [len(family.child_component) for family in families]
    parent_counts = [len(family.parent_components) for family in families]
    return {
        "num_nodes": len(model.atoms),
        "num_functions": len(model.sentences),
        "max_domain_size": 2 if model.atoms else 0,
        "max_phi_variable_count": max(phi_atom_counts, default=0),
        "max_given_variable_count": max(given_atom_counts, default=0),
        "max_formula_variable_count": max(total_atom_counts, default=0),
        "average_formula_variable_count": round(sum(total_atom_counts) / len(total_atom_counts), 3)
        if total_atom_counts
        else 0.0,
        "family_scope_sizes": family_scope_sizes,
        "component_sizes": component_sizes,
        "parent_counts": parent_counts,
        "decomposition_width": max((size - 1 for size in family_scope_sizes), default=0),
        "sentences": sentence_statistics,
    }


def _build_execution_subproblem(
    family: VerificationFamily,
    sentence_lookup: dict[str, LCNSentence],
) -> ExecutionSubproblem:
    return ExecutionSubproblem(
        identifier=family.identifier,
        child_component=family.child_component,
        parent_components=family.parent_components,
        scope=family.scope,
        sentence_labels=family.sentence_labels,
        sentences=tuple(sentence_lookup[label] for label in family.sentence_labels),
    )


def _build_exact_validation(
    model: LCNModel,
    families: tuple[VerificationFamily, ...],
    *,
    exact_max_atoms: int,
    tolerance: float,
) -> dict[str, object]:
    if exact_max_atoms < 1:
        raise ValueError("exact_max_atoms must be at least 1")
    if len(model.atoms) > exact_max_atoms:
        return {
            "status": "skipped",
            "reason": (
                f"Skipped exact truth-table validation because num_atoms={len(model.atoms)} exceeds "
                f"exact_max_atoms={exact_max_atoms}."
            ),
            "comparison_target": "sentence truth-table fractions",
            "full_model_scope": list(sorted(model.atoms)),
            "num_sentence_comparisons": 0,
            "max_abs_difference": 0.0,
            "all_sentence_fractions_match": False,
            "mismatches": [],
        }

    sentence_lookup = {sentence.label: sentence for sentence in model.sentences}
    truth_table_hook = build_truth_table_execution_hook(max_scope_size=exact_max_atoms)
    global_subproblem = ExecutionSubproblem(
        identifier="exact:global",
        child_component=tuple(sorted(model.atoms)),
        parent_components=(),
        scope=tuple(sorted(model.atoms)),
        sentence_labels=tuple(sentence.label for sentence in model.sentences),
        sentences=tuple(model.sentences),
    )
    global_result = truth_table_hook(global_subproblem)
    local_results = [
        (family, truth_table_hook(_build_execution_subproblem(family, sentence_lookup)))
        for family in families
    ]
    status_counts = Counter(result.status for _, result in local_results)
    if global_result.status != "executed" or any(result.status != "executed" for _, result in local_results):
        return {
            "status": "failed",
            "reason": "Exact truth-table validation did not execute successfully for every comparison scope.",
            "comparison_target": "sentence truth-table fractions",
            "full_model_scope": list(sorted(model.atoms)),
            "global_status": global_result.status,
            "subproblem_status_counts": {status: status_counts[status] for status in sorted(status_counts)},
            "num_sentence_comparisons": 0,
            "max_abs_difference": 0.0,
            "all_sentence_fractions_match": False,
            "mismatches": [],
        }

    global_sentence_results = {
        str(result["label"]): result
        for result in global_result.sentence_results
    }
    mismatches: list[dict[str, object]] = []
    max_abs_difference = 0.0
    comparison_count = 0
    for family, local_result in local_results:
        for sentence_result in local_result.sentence_results:
            comparison_count += 1
            label = str(sentence_result["label"])
            global_sentence_result = global_sentence_results[label]
            local_phi = cast(float, sentence_result["phi_satisfaction_fraction"])
            global_phi = cast(float, global_sentence_result["phi_satisfaction_fraction"])
            phi_difference = abs(
                local_phi - global_phi
            )
            local_conditional = sentence_result.get("conditional_satisfaction_fraction")
            global_conditional = global_sentence_result.get("conditional_satisfaction_fraction")
            conditional_difference = 0.0
            conditional_mismatch = local_conditional != global_conditional
            if local_conditional is not None and global_conditional is not None:
                conditional_difference = abs(
                    cast(float, local_conditional) - cast(float, global_conditional)
                )
                conditional_mismatch = conditional_difference > tolerance

            sentence_max_difference = max(phi_difference, conditional_difference)
            max_abs_difference = max(max_abs_difference, sentence_max_difference)
            if phi_difference > tolerance or conditional_mismatch:
                mismatches.append(
                    {
                        "family_identifier": family.identifier,
                        "sentence_label": label,
                        "phi_difference": round(phi_difference, 12),
                        "conditional_difference": round(conditional_difference, 12),
                        "local_phi_satisfaction_fraction": sentence_result["phi_satisfaction_fraction"],
                        "exact_phi_satisfaction_fraction": global_sentence_result["phi_satisfaction_fraction"],
                        "local_conditional_satisfaction_fraction": local_conditional,
                        "exact_conditional_satisfaction_fraction": global_conditional,
                    }
                )

    return {
        "status": "executed",
        "reason": (
            "Exact validation compares each decomposition-scope truth-table fraction against a full-model truth-table"
            " baseline over the same sentences. This is a structural correctness check, not credal inference."
        ),
        "comparison_target": "sentence truth-table fractions",
        "full_model_scope": list(sorted(model.atoms)),
        "global_scope_assignment_count": global_result.payload.get("scope_assignment_count", 0),
        "subproblem_status_counts": {status: status_counts[status] for status in sorted(status_counts)},
        "num_sentence_comparisons": comparison_count,
        "max_abs_difference": round(max_abs_difference, 12),
        "all_sentence_fractions_match": len(mismatches) == 0,
        "mismatches": mismatches,
    }


def build_problem_verification_report(
    model: LCNModel,
    *,
    exact_max_atoms: int = 10,
    tolerance: float = 1e-9,
) -> dict[str, object]:
    structure = model.derive_structure()
    planning_payload: dict[str, object] = (
        _build_chain_graph_families(model, structure)
        if structure.is_chain_graph()
        else _build_fallback_families(model, structure)
    )
    families = cast(tuple[VerificationFamily, ...], planning_payload["families"])
    execution_order = cast(tuple[str, ...], planning_payload["execution_order"])
    assignment_report = _build_sentence_assignment_report(model, families)
    problem_statistics = _build_problem_statistics(model, families)
    exact_validation = _build_exact_validation(
        model,
        families,
        exact_max_atoms=exact_max_atoms,
        tolerance=tolerance,
    )

    return {
        "lcn_name": model.name,
        "benchmark_family": model.narrative.benchmark_family if model.narrative is not None else "",
        "title": model.narrative.title if model.narrative is not None else "",
        "structural_report": build_structural_report(model),
        "structure": structure.to_dict(),
        "structure_validation": planning_payload["structure_validation"],
        "decomposition_plan": {
            "strategy": planning_payload["strategy"],
            "execution_order": list(execution_order),
            "families": [family.to_dict() for family in families],
        },
        "assignment_verification": assignment_report,
        "problem_statistics": problem_statistics,
        "exact_validation": exact_validation,
    }


__all__ = ["build_problem_verification_report"]