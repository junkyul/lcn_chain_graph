from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from lcn_chain_graph.chain_graph import ChainGraph
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.models import FormulaSpec, LCNSentence, NarrativeSpec
from lcn_chain_graph.parameterization import IntervalParameterizer


@dataclass
class FormulaPolicy:
    component_operator: str = "and"
    conditioning_operator: str = "and"
    include_atom_priors: bool = True
    include_component_sentences: bool = True


def _component_formula(component: tuple[str, ...], operator: str) -> FormulaSpec:
    if len(component) == 1:
        return FormulaSpec(component[0])
    return FormulaSpec(f" {operator} ".join(component))


def _clamp_interval(
    lower: float,
    upper: float,
    *,
    upper_ceiling: float | None = None,
    lower_ceiling: float | None = None,
) -> tuple[float, float]:
    if upper_ceiling is not None:
        upper = min(upper, upper_ceiling)
    if lower_ceiling is not None:
        lower = min(lower, lower_ceiling)
    lower = min(lower, upper)
    return round(max(0.0, lower), 3), round(min(1.0, upper), 3)


def _bounds_for_component(
    component: tuple[str, ...],
    *,
    atom_prior_bounds: Mapping[str, tuple[float, float]],
    component_prior_bounds: Mapping[tuple[str, ...], tuple[float, float]],
) -> tuple[float, float] | None:
    if len(component) == 1:
        return atom_prior_bounds.get(component[0])
    return component_prior_bounds.get(component)


def chain_graph_to_lcn(
    graph: ChainGraph,
    *,
    name: str | None = None,
    narrative: NarrativeSpec | None = None,
    formula_policy: FormulaPolicy | None = None,
    parameterizer: IntervalParameterizer | None = None,
) -> LCNModel:
    if not graph.is_chain_graph():
        raise ValueError("Input graph must be a chain graph.")

    formula_policy = formula_policy or FormulaPolicy()
    parameterizer = parameterizer or IntervalParameterizer()
    if narrative is None:
        narrative = NarrativeSpec(
            title=(name or graph.name or "Generated Chain Graph LCN").replace("_", " ").title(),
            summary="Generated from a chain graph scaffold.",
            benchmark_family="generated_chain_graph",
            atom_descriptions={node: graph.node_descriptions.get(node, "") for node in graph.nodes()},
        )

    model = LCNModel(name=name or graph.name or "generated_lcn", narrative=narrative)
    for node in graph.nodes():
        model.add_atom(node, description=graph.node_descriptions.get(node, ""))

    atom_counter = 1
    component_counter = 1
    link_counter = 1
    atom_prior_bounds: dict[str, tuple[float, float]] = {}
    component_prior_bounds: dict[tuple[str, ...], tuple[float, float]] = {}

    if formula_policy.include_atom_priors:
        for node in graph.nodes():
            lower, upper = parameterizer.bounds_for("atom_prior", scope_size=1)
            atom_prior_bounds[node] = (lower, upper)
            model.add_sentence(
                LCNSentence(
                    label=f"prior_{atom_counter}",
                    lower=lower,
                    phi=FormulaSpec(node),
                    upper=upper,
                    description=f"Atom-level prior for {node}.",
                    role="atom_prior",
                )
            )
            atom_counter += 1

    for component in graph.topological_components():
        if formula_policy.include_component_sentences and len(component) > 1:
            lower, upper = parameterizer.bounds_for("component_relation", scope_size=len(component))
            singleton_bounds = [atom_prior_bounds[atom] for atom in component if atom in atom_prior_bounds]
            if singleton_bounds:
                lower, upper = _clamp_interval(
                    lower,
                    upper,
                    upper_ceiling=min(bound[1] for bound in singleton_bounds),
                    lower_ceiling=min(bound[0] for bound in singleton_bounds),
                )
            component_prior_bounds[component] = (lower, upper)
            model.add_sentence(
                LCNSentence(
                    label=f"component_{component_counter}",
                    lower=lower,
                    phi=_component_formula(component, formula_policy.component_operator),
                    upper=upper,
                    description=f"Intra-component logical coupling for {' '.join(component)}.",
                    role="component_relation",
                )
            )
            component_counter += 1

    for child_component in graph.topological_components():
        for parent_component in graph.parent_components(child_component):
            lower, upper = parameterizer.bounds_for(
                "conditional_link",
                scope_size=len(child_component) + len(parent_component),
            )
            child_bounds = _bounds_for_component(
                child_component,
                atom_prior_bounds=atom_prior_bounds,
                component_prior_bounds=component_prior_bounds,
            )
            parent_bounds = _bounds_for_component(
                parent_component,
                atom_prior_bounds=atom_prior_bounds,
                component_prior_bounds=component_prior_bounds,
            )
            if child_bounds is not None and parent_bounds is not None and parent_bounds[0] > 0.0:
                max_feasible_lower = round(min(1.0, child_bounds[1] / parent_bounds[0]), 3)
                lower, upper = _clamp_interval(lower, upper, lower_ceiling=max_feasible_lower)
            model.add_sentence(
                LCNSentence(
                    label=f"link_{link_counter}",
                    lower=lower,
                    phi=_component_formula(child_component, formula_policy.component_operator),
                    upper=upper,
                    given=_component_formula(parent_component, formula_policy.conditioning_operator),
                    description=(
                        f"Directed link from component {' '.join(parent_component)} "
                        f"to {' '.join(child_component)}."
                    ),
                    role="conditional_link",
                )
            )
            link_counter += 1

    return model


def lcn_to_chain_graph(model: LCNModel) -> ChainGraph:
    return model.derive_structure()
