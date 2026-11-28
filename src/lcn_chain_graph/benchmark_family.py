from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, cast

from lcn_chain_graph.chain_graph import ChainGraph
from lcn_chain_graph.converters import FormulaPolicy, chain_graph_to_lcn
from lcn_chain_graph.decomposition import LCNDecomposition
from lcn_chain_graph.inference_skeleton import InferenceSkeleton, InferenceSkeletonBuilder
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.models import NarrativeSpec
from lcn_chain_graph.parameterization import IntervalParameterizer
import lcn_chain_graph.supreme_court as supreme_court
import lcn_chain_graph.synthetic_court as synthetic_court


GraphBuilder = Callable[[str, dict[str, object]], ChainGraph]
QueryBuilder = Callable[[dict[str, object]], tuple["BenchmarkQuery", ...]]
InstanceNameBuilder = Callable[[dict[str, object]], str]
BundleBuilder = Callable[["BenchmarkFamilySpec", str, int, dict[str, object]], "BenchmarkArtifactBundle"]


@dataclass(frozen=True)
class BenchmarkQuery:
    label: str
    target: str
    evidence: str = ""
    description: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "label": self.label,
            "target": self.target,
            "evidence": self.evidence,
            "description": self.description,
        }


@dataclass
class BenchmarkArtifactBundle:
    family_id: str
    title: str
    narrative: str
    structural_property: str
    instance_name: str
    seed: int
    graph: ChainGraph
    lcn: LCNModel
    decomposition: LCNDecomposition
    skeleton: InferenceSkeleton
    queries: tuple[BenchmarkQuery, ...]
    scenario_markdown: str
    instance_parameters: dict[str, object] = field(default_factory=dict)
    benchmark_controls: dict[str, object] = field(default_factory=dict)

    def metadata_dict(self) -> dict[str, object]:
        atom_descriptions: dict[str, str] = {}
        if self.lcn.narrative is not None:
            atom_descriptions = dict(self.lcn.narrative.atom_descriptions)
        metadata = {
            "family_id": self.family_id,
            "title": self.title,
            "instance_name": self.instance_name,
            "seed": self.seed,
            "benchmark_family": self.family_id,
            "narrative": self.narrative,
            "structural_property": self.structural_property,
            "instance_parameters": dict(self.instance_parameters),
            "queries": [query.to_dict() for query in self.queries],
            "atom_descriptions": atom_descriptions,
        }
        if self.benchmark_controls:
            metadata["benchmark_controls"] = dict(self.benchmark_controls)
        return metadata


@dataclass(frozen=True)
class BenchmarkFamilySummary:
    family_id: str
    title: str
    structural_property: str
    default_instance_parameters: dict[str, object] = field(default_factory=dict)
    query_count: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "family_id": self.family_id,
            "title": self.title,
            "structural_property": self.structural_property,
            "default_instance_parameters": dict(self.default_instance_parameters),
            "query_count": self.query_count,
        }


@dataclass(frozen=True)
class BenchmarkSuiteInstance:
    family_id: str
    seed: int | None = None
    instance_name: str | None = None
    instance_parameters: dict[str, object] = field(default_factory=dict)


@dataclass
class BenchmarkSuiteSpec:
    suite_id: str
    title: str
    description: str
    instances: tuple[BenchmarkSuiteInstance, ...]
    problem_category: dict[str, object] = field(default_factory=dict)

    def instantiate(self) -> tuple[BenchmarkArtifactBundle, ...]:
        bundles: list[BenchmarkArtifactBundle] = []
        for instance in self.instances:
            family = get_benchmark_family(instance.family_id)
            bundles.append(
                family.instantiate(
                    seed=instance.seed,
                    instance_name=instance.instance_name,
                    instance_parameters=instance.instance_parameters,
                )
            )
        return tuple(bundles)

    def family_ids(self) -> tuple[str, ...]:
        ordered: list[str] = []
        for instance in self.instances:
            if instance.family_id not in ordered:
                ordered.append(instance.family_id)
        return tuple(ordered)


@dataclass
class BenchmarkFamilySpec:
    family_id: str
    title: str
    narrative: str
    structural_property: str
    atom_descriptions: dict[str, str]
    graph_builder: GraphBuilder
    queries: tuple[BenchmarkQuery, ...] = ()
    query_builder: QueryBuilder | None = None
    default_formula_policy: FormulaPolicy = field(default_factory=FormulaPolicy)
    default_seed: int = 42
    default_instance_parameters: dict[str, object] = field(default_factory=dict)
    parameter_resolver: Callable[[dict[str, object]], dict[str, object]] | None = None
    instance_name_builder: InstanceNameBuilder | None = None
    bundle_builder: BundleBuilder | None = None

    def resolve_instance_parameters(
        self,
        instance_parameters: dict[str, object] | None = None,
    ) -> dict[str, object]:
        resolved_parameters = dict(self.default_instance_parameters)
        resolved_parameters.update(instance_parameters or {})
        knobs = _split_structure_knobs(resolved_parameters)
        if self.parameter_resolver is not None:
            resolved_parameters = self.parameter_resolver(resolved_parameters)
        resolved_parameters.update(knobs)
        return resolved_parameters

    def build_queries(self, instance_parameters: dict[str, object]) -> tuple[BenchmarkQuery, ...]:
        if self.query_builder is not None:
            return self.query_builder(instance_parameters)
        return self.queries

    def summary(self) -> BenchmarkFamilySummary:
        resolved_parameters = self.resolve_instance_parameters()
        return BenchmarkFamilySummary(
            family_id=self.family_id,
            title=self.title,
            structural_property=self.structural_property,
            default_instance_parameters=resolved_parameters,
            query_count=len(self.build_queries(resolved_parameters)),
        )

    def instantiate(
        self,
        *,
        seed: int | None = None,
        instance_name: str | None = None,
        instance_parameters: dict[str, object] | None = None,
    ) -> BenchmarkArtifactBundle:
        resolved_seed = self.default_seed if seed is None else seed
        resolved_parameters = self.resolve_instance_parameters(instance_parameters)
        resolved_name = instance_name or self.default_instance_name(resolved_seed, resolved_parameters)

        if self.bundle_builder is not None:
            return self.bundle_builder(self, resolved_name, resolved_seed, resolved_parameters)

        graph = self.graph_builder(resolved_name, resolved_parameters)
        for atom, description in self.atom_descriptions.items():
            graph.add_node(atom, description=description)
        apply_structure_knobs(graph, resolved_parameters, seed=resolved_seed)
        resolved_atom_descriptions = {node: graph.node_descriptions.get(node, "") for node in graph.nodes()}
        queries = self.build_queries(resolved_parameters)

        narrative = NarrativeSpec(
            title=self.title,
            summary=self.narrative,
            benchmark_family=self.family_id,
            atom_descriptions=resolved_atom_descriptions,
        )
        model = chain_graph_to_lcn(
            graph,
            name=resolved_name,
            narrative=narrative,
            formula_policy=self.default_formula_policy,
            parameterizer=IntervalParameterizer(seed=resolved_seed),
        )
        decomposition = LCNDecomposition.from_lcn(model)
        skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)

        return BenchmarkArtifactBundle(
            family_id=self.family_id,
            title=self.title,
            narrative=self.narrative,
            structural_property=self.structural_property,
            instance_name=resolved_name,
            seed=resolved_seed,
            graph=graph,
            lcn=model,
            decomposition=decomposition,
            skeleton=skeleton,
            queries=queries,
            scenario_markdown=self.render_scenario_markdown(
                resolved_name,
                resolved_seed,
                resolved_parameters,
                queries,
                resolved_atom_descriptions,
            ),
            instance_parameters=resolved_parameters,
        )

    def instantiate_batch(
        self,
        *,
        count: int,
        seed: int | None = None,
        name_prefix: str | None = None,
        instance_parameters: dict[str, object] | None = None,
    ) -> tuple[BenchmarkArtifactBundle, ...]:
        if count < 1:
            raise ValueError("Batch count must be at least one.")

        base_seed = self.default_seed if seed is None else seed
        base_parameters = self.resolve_instance_parameters(instance_parameters)
        bundles: list[BenchmarkArtifactBundle] = []
        for index in range(count):
            current_seed = base_seed + index
            current_name = (
                f"{name_prefix}_seed{current_seed:04d}"
                if name_prefix is not None
                else self.default_instance_name(current_seed, base_parameters)
            )
            current_parameters = dict(base_parameters)
            current_parameters["batch_index"] = index
            bundles.append(
                self.instantiate(
                    seed=current_seed,
                    instance_name=current_name,
                    instance_parameters=current_parameters,
                )
            )
        return tuple(bundles)

    def default_instance_name(self, seed: int, instance_parameters: dict[str, object] | None = None) -> str:
        name_parts = [self.family_id]
        if self.instance_name_builder is not None:
            label = self.instance_name_builder(self.resolve_instance_parameters(instance_parameters))
            if label:
                name_parts.append(label)
        knob_label = _structure_knob_label(self.resolve_instance_parameters(instance_parameters))
        if knob_label:
            name_parts.append(knob_label)
        name_parts.append(f"seed{seed:04d}")
        return "_".join(name_parts)

    def render_scenario_markdown(
        self,
        instance_name: str,
        seed: int,
        instance_parameters: dict[str, object],
        queries: tuple[BenchmarkQuery, ...],
        atom_descriptions: dict[str, str],
        benchmark_controls: dict[str, object] | None = None,
    ) -> str:
        lines = [
            f"# {self.title} Benchmark",
            "",
            f"Family ID: {self.family_id}",
            f"Instance Name: {instance_name}",
            f"Seed: {seed}",
            "",
            "## Narrative",
            "",
            self.narrative,
            "",
            "## Structural Property",
            "",
            self.structural_property,
            "",
            "## Instance Parameters",
            "",
        ]
        if instance_parameters:
            for key, value in sorted(instance_parameters.items()):
                lines.append(f"- {key}: {value}")
        else:
            lines.append("- none")
        if benchmark_controls:
            lines.extend(["", "## Benchmark Controls", ""])
            for section_key in (
                "scope_policy",
                "source_policy",
                "uncertainty_policy",
                "query_policy",
            ):
                section_value = benchmark_controls.get(section_key)
                if not isinstance(section_value, dict) or not section_value:
                    continue
                lines.append(f"### {_benchmark_control_section_title(section_key)}")
                lines.append("")
                for key, value in section_value.items():
                    lines.append(f"- {key}: {_format_benchmark_control_value(value)}")
        lines.extend(["", "## Propositions", ""])
        for atom in sorted(atom_descriptions):
            lines.append(f"- {atom}: {atom_descriptions[atom]}")
        lines.extend(["", "## Queries", ""])
        for query in queries:
            if query.evidence:
                query_text = f"P({query.target} | {query.evidence})"
            else:
                query_text = f"P({query.target})"
            lines.append(f"- {query.label}: {query_text}")
            if query.description:
                lines.append(f"  {query.description}")
        return "\n".join(lines).rstrip() + "\n"


def _format_benchmark_control_value(value: object) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) if value else "none"
    return str(value)


def _benchmark_control_section_title(section_key: str) -> str:
    titles = {
        "scope_policy": "Scope Policy",
        "source_policy": "Source Policy",
        "uncertainty_policy": "Uncertainty Policy",
        "query_policy": "Query Policy",
    }
    return titles.get(section_key, section_key.replace("_", " ").title())


def _build_problem_category(
    *,
    track_id: str,
    category_id: str,
    title: str,
    description: str,
    comparison_axis: str,
    display_order: int,
    downstream_note: str,
) -> dict[str, object]:
    return {
        "track_id": track_id,
        "category_id": category_id,
        "title": title,
        "description": description,
        "comparison_axis": comparison_axis,
        "display_order": display_order,
        "downstream_note": downstream_note,
    }


def _build_alarm_response_graph(name: str, instance_parameters: dict[str, object]) -> ChainGraph:
    del instance_parameters
    graph = ChainGraph(name=name)
    graph.add_node("Burglary", description="A burglary occurs.")
    graph.add_node("Earthquake", description="An earthquake occurs.")
    graph.add_node("Alarm", description="The alarm is triggered.")
    graph.add_node("Call", description="A resident calls to report the alarm.")
    graph.add_node("Concern", description="A resident becomes concerned.")

    graph.add_directed_edge("Burglary", "Alarm")
    graph.add_directed_edge("Earthquake", "Alarm")
    graph.add_directed_edge("Alarm", "Call")
    graph.add_directed_edge("Alarm", "Concern")
    graph.add_undirected_edge("Call", "Concern")
    return graph


def _build_clinic_triage_graph(name: str, instance_parameters: dict[str, object]) -> ChainGraph:
    del instance_parameters
    graph = ChainGraph(name=name)
    graph.add_node("Symptoms", description="A patient presents with concerning symptoms.")
    graph.add_node("Triage", description="The clinic triages the patient.")
    graph.add_node("TestOrder", description="The clinician orders a diagnostic test.")
    graph.add_node("Callback", description="The clinic calls the patient with next-step guidance.")
    graph.add_node("FollowUp", description="A follow-up visit is arranged.")

    graph.add_directed_edge("Symptoms", "Triage")
    graph.add_directed_edge("Triage", "TestOrder")
    graph.add_directed_edge("Triage", "Callback")
    graph.add_directed_edge("TestOrder", "FollowUp")
    graph.add_undirected_edge("Callback", "FollowUp")
    return graph


# ----------------------------------------------------------------------
# Structure knobs (any graph-built family): add dependence that a plain chain
# of components lacks, so that the LCN's independence assertions are no longer
# all implied by a junction tree of the chain (the CJT program then has
# bilinear rows). Each knob only adds directed edges from an EARLIER to a LATER
# chain component (in topological order), so the result is still a chain graph.
#
#   shared_cause_stride=s   one root "Shared_Cause" is a parent of every s-th
#                           component (long-range dependence through a common
#                           cause);
#   exogenous_every=k       every k-th component also gets its own independent
#                           root "Factor_<i>" (a V-structure: two independent
#                           parent components);
#   cross_link_prob=p       each component gets an extra parent from a
#                           non-adjacent earlier component with probability p,
#                           at most max_cross_parents of them (default 1).
# ----------------------------------------------------------------------
STRUCTURE_KNOBS = ("shared_cause_stride", "exogenous_every", "cross_link_prob",
                   "max_cross_parents")


def _split_structure_knobs(parameters: dict[str, object]) -> dict[str, object]:
    """Remove the structure knobs from ``parameters`` (so family resolvers see
    only their own keys) and return them, validated."""
    knobs = {k: parameters.pop(k) for k in STRUCTURE_KNOBS if k in parameters}
    for key in ("shared_cause_stride", "exogenous_every", "max_cross_parents"):
        if key in knobs:
            value = knobs[key]
            if not isinstance(value, int) or value < 1:
                raise ValueError(f"Parameter '{key}' must be a positive integer.")
    if "cross_link_prob" in knobs:
        value = knobs["cross_link_prob"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 <= value <= 1.0:
            raise ValueError("Parameter 'cross_link_prob' must be in [0, 1].")
        knobs["cross_link_prob"] = float(value)
    if "max_cross_parents" in knobs and "cross_link_prob" not in knobs:
        raise ValueError("Parameter 'max_cross_parents' needs 'cross_link_prob'.")
    return knobs


def _structure_knob_label(parameters: dict[str, object]) -> str:
    parts = []
    if "shared_cause_stride" in parameters:
        parts.append(f"sc{parameters['shared_cause_stride']}")
    if "exogenous_every" in parameters:
        parts.append(f"ex{parameters['exogenous_every']}")
    if "cross_link_prob" in parameters:
        parts.append(f"xl{round(100 * float(parameters['cross_link_prob']))}")
        if parameters.get("max_cross_parents", 1) != 1:
            parts.append(f"mx{parameters['max_cross_parents']}")
    return "_".join(parts)


def apply_structure_knobs(graph: ChainGraph, parameters: dict[str, object], *, seed: int) -> None:
    """Add the knob edges to ``graph`` in place (see STRUCTURE_KNOBS)."""
    import random

    if not any(key in parameters for key in STRUCTURE_KNOBS):
        return
    # Knob edges attach to single-atom components only: a new parent of a
    # compound component would give it a non-parent predecessor, whose block
    # independence the LCN's atom-wise Markov condition implies only through
    # the intersection property (which needs positivity). CJT could then not
    # stay exact on its ordered tree.
    components = [c for c in graph.topological_components() if len(c) == 1]
    entry = [component[0] for component in components]
    stride = parameters.get("shared_cause_stride")
    if stride is not None:
        graph.add_node("Shared_Cause", description="A common external condition that affects several stages.")
        for index in range(1, len(components), int(stride)):
            graph.add_directed_edge("Shared_Cause", entry[index])
    every = parameters.get("exogenous_every")
    if every is not None:
        for index in range(1, len(components)):
            if index % int(every) == 0:
                factor = f"Factor_{index}"
                graph.add_node(factor, description=f"An independent external factor acting on component {index}.")
                graph.add_directed_edge(factor, entry[index])
    prob = parameters.get("cross_link_prob")
    if prob is not None:
        rng = random.Random(f"cross:{seed}")
        cap = int(parameters.get("max_cross_parents", 1))
        for index in range(2, len(components)):
            sources = list(range(index - 1))
            rng.shuffle(sources)
            added = 0
            for source in sources:
                if added >= cap:
                    break
                if rng.random() < float(prob):
                    graph.add_directed_edge(entry[source], entry[index])
                    added += 1
    if not graph.is_chain_graph():
        raise RuntimeError("structure knobs produced a graph that is not a chain graph")


def _require_int_parameter(parameters: dict[str, object], key: str, minimum: int) -> int:
    value = parameters.get(key)
    if not isinstance(value, int):
        raise ValueError(f"Parameter '{key}' must be an integer.")
    if value < minimum:
        raise ValueError(f"Parameter '{key}' must be at least {minimum}.")
    return value


def _resolve_maintenance_parameters(parameters: dict[str, object]) -> dict[str, object]:
    num_stages = _require_int_parameter(parameters, "num_stages", minimum=2)
    return {"num_stages": num_stages}


def _resolve_alarm_cascade_parameters(parameters: dict[str, object]) -> dict[str, object]:
    num_sites = _require_int_parameter(parameters, "num_sites", minimum=2)
    return {"num_sites": num_sites}


def _resolve_clinic_referral_chain_parameters(parameters: dict[str, object]) -> dict[str, object]:
    num_stages = _require_int_parameter(parameters, "num_stages", minimum=2)
    team_size = _require_int_parameter(parameters, "team_size", minimum=2)
    return {"num_stages": num_stages, "team_size": team_size}


def _resolve_wildfire_evacuation_chain_parameters(parameters: dict[str, object]) -> dict[str, object]:
    num_zones = _require_int_parameter(parameters, "num_zones", minimum=2)
    return {"num_zones": num_zones}


def _resolve_specialist_board_chain_parameters(parameters: dict[str, object]) -> dict[str, object]:
    num_stages = _require_int_parameter(parameters, "num_stages", minimum=2)
    board_size = _require_int_parameter(parameters, "board_size", minimum=2)
    return {"num_stages": num_stages, "board_size": board_size}


def _build_maintenance_escalation_graph(name: str, instance_parameters: dict[str, object]) -> ChainGraph:
    num_stages = _require_int_parameter(instance_parameters, "num_stages", minimum=2)
    graph = ChainGraph(name=name)

    for stage in range(1, num_stages + 1):
        signal = f"Signal_{stage}"
        review = f"Review_{stage}"
        repair = f"Repair_{stage}"
        graph.add_node(signal, description=f"An issue signal is detected at maintenance stage {stage}.")
        graph.add_node(review, description=f"Operators review the signal at maintenance stage {stage}.")
        graph.add_node(repair, description=f"Operators coordinate a repair action at maintenance stage {stage}.")

        graph.add_directed_edge(signal, review)
        graph.add_directed_edge(signal, repair)
        graph.add_undirected_edge(review, repair)
        if stage < num_stages:
            graph.add_directed_edge(repair, f"Signal_{stage + 1}")

    return graph


def _build_alarm_cascade_graph(name: str, instance_parameters: dict[str, object]) -> ChainGraph:
    num_sites = _require_int_parameter(instance_parameters, "num_sites", minimum=2)
    graph = ChainGraph(name=name)

    for site in range(1, num_sites + 1):
        sensor = f"Sensor_{site}"
        alarm = f"Alarm_{site}"
        call = f"Call_{site}"
        concern = f"Concern_{site}"

        graph.add_node(sensor, description=f"A local sensor detects an issue at site {site}.")
        graph.add_node(alarm, description=f"The alarm activates at site {site}.")
        graph.add_node(call, description=f"A local report call is made from site {site}.")
        graph.add_node(concern, description=f"Concern spreads among responders at site {site}.")

        graph.add_directed_edge(sensor, alarm)
        graph.add_directed_edge(alarm, call)
        graph.add_directed_edge(alarm, concern)
        graph.add_undirected_edge(call, concern)
        if site < num_sites:
            graph.add_directed_edge(alarm, f"Sensor_{site + 1}")

    return graph


def _build_clinic_referral_chain_graph(name: str, instance_parameters: dict[str, object]) -> ChainGraph:
    num_stages = _require_int_parameter(instance_parameters, "num_stages", minimum=2)
    team_size = _require_int_parameter(instance_parameters, "team_size", minimum=2)
    graph = ChainGraph(name=name)

    for stage in range(1, num_stages + 1):
        referral = f"Referral_{stage}"
        decision = f"Decision_{stage}"
        team_nodes = [f"Review_{stage}_{member}" for member in range(1, team_size + 1)]

        graph.add_node(referral, description=f"A patient case is referred into clinic stage {stage}.")
        graph.add_node(decision, description=f"Clinic stage {stage} reaches a referral decision.")
        for member, review in enumerate(team_nodes, start=1):
            graph.add_node(review, description=f"Reviewer {member} evaluates the case at clinic stage {stage}.")
            graph.add_directed_edge(referral, review)
            graph.add_directed_edge(review, decision)

        for left_index, left in enumerate(team_nodes):
            for right in team_nodes[left_index + 1 :]:
                graph.add_undirected_edge(left, right)

        if stage < num_stages:
            graph.add_directed_edge(decision, f"Referral_{stage + 1}")

    return graph


def _build_wildfire_evacuation_chain_graph(name: str, instance_parameters: dict[str, object]) -> ChainGraph:
    num_zones = _require_int_parameter(instance_parameters, "num_zones", minimum=2)
    graph = ChainGraph(name=name)

    for zone in range(1, num_zones + 1):
        smoke = f"Smoke_{zone}"
        evacuation = f"Evacuation_{zone}"
        shelter = f"Shelter_{zone}"
        patrol = f"Patrol_{zone}"

        graph.add_node(smoke, description=f"Smoke is detected in wildfire response zone {zone}.")
        graph.add_node(evacuation, description=f"Evacuation orders are issued in zone {zone}.")
        graph.add_node(shelter, description=f"Shelter activation begins in zone {zone}.")
        graph.add_node(patrol, description=f"Patrol coordination is activated in zone {zone}.")

        graph.add_directed_edge(smoke, evacuation)
        graph.add_directed_edge(evacuation, shelter)
        graph.add_directed_edge(evacuation, patrol)
        graph.add_undirected_edge(shelter, patrol)
        if zone < num_zones:
            graph.add_directed_edge(evacuation, f"Smoke_{zone + 1}")

    return graph


def _build_specialist_board_chain_graph(name: str, instance_parameters: dict[str, object]) -> ChainGraph:
    num_stages = _require_int_parameter(instance_parameters, "num_stages", minimum=2)
    board_size = _require_int_parameter(instance_parameters, "board_size", minimum=2)
    graph = ChainGraph(name=name)

    for stage in range(1, num_stages + 1):
        case = f"Case_{stage}"
        decision = f"Decision_{stage}"
        board_nodes = [f"Board_{stage}_{member}" for member in range(1, board_size + 1)]

        graph.add_node(case, description=f"A patient case enters specialist board stage {stage}.")
        graph.add_node(decision, description=f"Specialist board stage {stage} reaches a treatment decision.")
        for member, board_node in enumerate(board_nodes, start=1):
            graph.add_node(
                board_node,
                description=f"Specialist reviewer {member} evaluates the case at board stage {stage}.",
            )
            graph.add_directed_edge(case, board_node)
            graph.add_directed_edge(board_node, decision)

        for left_index, left in enumerate(board_nodes):
            for right in board_nodes[left_index + 1 :]:
                graph.add_undirected_edge(left, right)

        if stage < num_stages:
            graph.add_directed_edge(decision, f"Case_{stage + 1}")

    return graph


def _build_maintenance_queries(instance_parameters: dict[str, object]) -> tuple[BenchmarkQuery, ...]:
    num_stages = _require_int_parameter(instance_parameters, "num_stages", minimum=2)
    final_signal = f"Signal_{num_stages}"
    final_review = f"Review_{num_stages}"
    final_repair = f"Repair_{num_stages}"
    return (
        BenchmarkQuery(
            label="final_repair_given_initial_signal",
            target=final_repair,
            evidence="Signal_1",
            description="Inspect whether the first detected issue propagates to the final repair stage.",
        ),
        BenchmarkQuery(
            label="final_coordination_given_final_signal",
            target=f"{final_review} and {final_repair}",
            evidence=final_signal,
            description="Inspect the coupled review and repair response at the final stage.",
        ),
    )


def _build_alarm_cascade_queries(instance_parameters: dict[str, object]) -> tuple[BenchmarkQuery, ...]:
    num_sites = _require_int_parameter(instance_parameters, "num_sites", minimum=2)
    return (
        BenchmarkQuery(
            label="final_alarm_given_initial_sensor",
            target=f"Alarm_{num_sites}",
            evidence="Sensor_1",
            description="Inspect whether the initial sensor signal propagates to the final alarm stage.",
        ),
        BenchmarkQuery(
            label="final_response_given_initial_sensor",
            target=f"Call_{num_sites} and Concern_{num_sites}",
            evidence="Sensor_1",
            description="Inspect the coupled response at the final site after the first sensor fires.",
        ),
    )


def _build_clinic_referral_chain_queries(instance_parameters: dict[str, object]) -> tuple[BenchmarkQuery, ...]:
    num_stages = _require_int_parameter(instance_parameters, "num_stages", minimum=2)
    team_size = _require_int_parameter(instance_parameters, "team_size", minimum=2)
    final_team = " and ".join(f"Review_{num_stages}_{member}" for member in range(1, team_size + 1))
    return (
        BenchmarkQuery(
            label="final_decision_given_initial_referral",
            target=f"Decision_{num_stages}",
            evidence="Referral_1",
            description="Inspect whether the initial referral propagates through the full referral chain.",
        ),
        BenchmarkQuery(
            label="final_team_alignment_given_final_referral",
            target=final_team,
            evidence=f"Referral_{num_stages}",
            description="Inspect the full coordination state of the final clinic review team.",
        ),
    )


def _build_wildfire_evacuation_chain_queries(instance_parameters: dict[str, object]) -> tuple[BenchmarkQuery, ...]:
    num_zones = _require_int_parameter(instance_parameters, "num_zones", minimum=2)
    return (
        BenchmarkQuery(
            label="final_evacuation_given_initial_smoke",
            target=f"Evacuation_{num_zones}",
            evidence="Smoke_1",
            description="Inspect whether early smoke evidence propagates to the final evacuation stage.",
        ),
        BenchmarkQuery(
            label="final_zone_response_given_initial_smoke",
            target=f"Shelter_{num_zones} and Patrol_{num_zones}",
            evidence="Smoke_1",
            description="Inspect the coupled shelter and patrol response in the final zone.",
        ),
    )


def _build_specialist_board_chain_queries(instance_parameters: dict[str, object]) -> tuple[BenchmarkQuery, ...]:
    num_stages = _require_int_parameter(instance_parameters, "num_stages", minimum=2)
    board_size = _require_int_parameter(instance_parameters, "board_size", minimum=2)
    final_board = " and ".join(f"Board_{num_stages}_{member}" for member in range(1, board_size + 1))
    return (
        BenchmarkQuery(
            label="final_decision_given_initial_case",
            target=f"Decision_{num_stages}",
            evidence="Case_1",
            description="Inspect whether the initial case propagates through the full specialist-review chain.",
        ),
        BenchmarkQuery(
            label="final_board_alignment_given_final_case",
            target=final_board,
            evidence=f"Case_{num_stages}",
            description="Inspect the final specialist board alignment before the last-stage decision.",
        ),
    )


def _build_maintenance_instance_label(instance_parameters: dict[str, object]) -> str:
    num_stages = _require_int_parameter(instance_parameters, "num_stages", minimum=2)
    return f"stages{num_stages}"


def _build_alarm_cascade_instance_label(instance_parameters: dict[str, object]) -> str:
    num_sites = _require_int_parameter(instance_parameters, "num_sites", minimum=2)
    return f"sites{num_sites}"


def _build_clinic_referral_chain_instance_label(instance_parameters: dict[str, object]) -> str:
    num_stages = _require_int_parameter(instance_parameters, "num_stages", minimum=2)
    team_size = _require_int_parameter(instance_parameters, "team_size", minimum=2)
    return f"stages{num_stages}_team{team_size}"


def _build_wildfire_evacuation_chain_instance_label(instance_parameters: dict[str, object]) -> str:
    num_zones = _require_int_parameter(instance_parameters, "num_zones", minimum=2)
    return f"zones{num_zones}"


def _build_specialist_board_chain_instance_label(instance_parameters: dict[str, object]) -> str:
    num_stages = _require_int_parameter(instance_parameters, "num_stages", minimum=2)
    board_size = _require_int_parameter(instance_parameters, "board_size", minimum=2)
    return f"stages{num_stages}_board{board_size}"


def _resolve_supreme_court_scope_and_query_parameters(
    parameters: dict[str, object],
) -> dict[str, object]:
    raw_scope_profile = parameters.get("scope_profile", "full")
    if not isinstance(raw_scope_profile, str):
        raise ValueError("Parameter 'scope_profile' must be a string.")
    normalized_scope_profile = raw_scope_profile.strip().lower()
    scope_aliases = {
        "full": "full",
        "full_nine_justice": "full",
        "nine_justice": "full",
        "smoke": "smoke",
        "reduced_smoke_three_justice": "smoke",
        "smoke_three_justice": "smoke",
    }
    try:
        scope_profile = scope_aliases[normalized_scope_profile]
    except KeyError as exc:
        allowed = ", ".join(sorted(scope_aliases))
        raise ValueError(
            f"Parameter 'scope_profile' must be one of: {allowed}."
        ) from exc

    raw_query_profile = parameters.get("query_profile", "auto")
    if not isinstance(raw_query_profile, str):
        raise ValueError("Parameter 'query_profile' must be a string.")
    normalized_query_profile = raw_query_profile.strip().lower()
    if normalized_query_profile == "auto":
        query_profile = "full_vote_patterns" if scope_profile == "full" else "smoke_vote_patterns"
    elif normalized_query_profile in {"full_vote_patterns", "smoke_vote_patterns"}:
        query_profile = normalized_query_profile
    else:
        raise ValueError(
            "Parameter 'query_profile' must be one of: auto, full_vote_patterns, smoke_vote_patterns."
        )

    if scope_profile == "full" and query_profile != "full_vote_patterns":
        raise ValueError(
            "Parameter 'query_profile' must stay 'full_vote_patterns' when 'scope_profile' is 'full'."
        )
    if scope_profile == "smoke" and query_profile != "smoke_vote_patterns":
        raise ValueError(
            "Parameter 'query_profile' must stay 'smoke_vote_patterns' when 'scope_profile' is 'smoke'."
        )

    resolved: dict[str, object] = {}
    if scope_profile != "full":
        resolved["scope_profile"] = scope_profile
    if normalized_query_profile != "auto":
        resolved["query_profile"] = query_profile
    # num_justices=k (3..9): a nested k-justice scope (the smoke slice first),
    # a difficulty ladder between the smoke slice and the full court.
    if "num_justices" in parameters:
        k = parameters["num_justices"]
        if isinstance(k, bool) or not isinstance(k, int):
            raise ValueError("Parameter 'num_justices' must be an integer.")
        if scope_profile != "full" or normalized_query_profile != "auto":
            raise ValueError("Parameter 'num_justices' excludes scope_profile and query_profile.")
        supreme_court.supreme_court_scope_codes(k)        # validates the range
        if k != len(supreme_court.SUPREME_COURT_JUSTICES):
            resolved["num_justices"] = k
    return resolved


def _resolve_supreme_court_judicial_power_parameters(parameters: dict[str, object]) -> dict[str, object]:
    variant = parameters.get("variant", "bootstrap")
    if not isinstance(variant, str):
        raise ValueError("Parameter 'variant' must be a string.")
    normalized_variant = variant.lower()
    if normalized_variant not in {"point", "bootstrap", "credal"}:
        raise ValueError("Parameter 'variant' must be 'point', 'bootstrap', or 'credal'.")
    raw_parameter_source = parameters.get("parameter_source", supreme_court.HITON_PARAMETER_SOURCE)
    if raw_parameter_source is not None and not isinstance(raw_parameter_source, str):
        raise ValueError("Parameter 'parameter_source' must be a string.")
    parameter_source = supreme_court.resolve_supreme_court_parameter_source(
        raw_parameter_source
    )
    if normalized_variant == "credal":
        raw_uncertainty_scale = parameters.get(
            "uncertainty_scale",
            supreme_court.DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
        )
        if isinstance(raw_uncertainty_scale, bool) or not isinstance(raw_uncertainty_scale, (int, float)):
            raise ValueError("Parameter 'uncertainty_scale' must be a positive number.")
        uncertainty_scale = float(raw_uncertainty_scale)
        if uncertainty_scale <= 0.0:
            raise ValueError("Parameter 'uncertainty_scale' must be positive.")
    elif "uncertainty_scale" in parameters:
        raise ValueError("Parameter 'uncertainty_scale' is only supported when variant is 'credal'.")
    resolved: dict[str, object] = {
        "variant": normalized_variant,
        "parameter_source": parameter_source,
    }
    if normalized_variant == "credal":
        resolved["uncertainty_scale"] = uncertainty_scale
    resolved.update(_resolve_supreme_court_scope_and_query_parameters(parameters))
    return resolved


def _format_supreme_court_uncertainty_scale_token(value: float) -> str:
    return "s" + f"{value:.2f}".rstrip("0").rstrip(".").replace(".", "p")


def _build_supreme_court_judicial_power_instance_label(instance_parameters: dict[str, object]) -> str:
    resolved = _resolve_supreme_court_judicial_power_parameters(instance_parameters)
    variant = str(resolved["variant"])
    parameter_source = str(resolved["parameter_source"])
    name_parts: list[str] = []
    if _effective_supreme_court_scope_profile(instance_parameters) == "smoke":
        name_parts.append("scope_smoke")
    scope = _resolve_supreme_court_scope_and_query_parameters(instance_parameters)
    if "num_justices" in scope:
        name_parts.append(f"j{scope['num_justices']}")
    if parameter_source != supreme_court.HITON_PARAMETER_SOURCE:
        name_parts.append(parameter_source)
    if variant == "credal":
        uncertainty_scale = float(cast(float, resolved["uncertainty_scale"]))
        name_parts.append(f"credal_{_format_supreme_court_uncertainty_scale_token(uncertainty_scale)}")
    else:
        name_parts.append(variant)
    return "_".join(name_parts)


def _effective_supreme_court_scope_profile(instance_parameters: dict[str, object]) -> str:
    resolved = _resolve_supreme_court_scope_and_query_parameters(instance_parameters)
    return str(resolved.get("scope_profile", "full"))


def _effective_supreme_court_query_profile(instance_parameters: dict[str, object]) -> str:
    resolved = _resolve_supreme_court_scope_and_query_parameters(instance_parameters)
    if "query_profile" in resolved:
        return str(resolved["query_profile"])
    if resolved.get("scope_profile") == "smoke":
        return "smoke_vote_patterns"
    return "full_vote_patterns"


def _build_supreme_court_judicial_power_queries(
    instance_parameters: dict[str, object],
) -> tuple[BenchmarkQuery, ...]:
    if _effective_supreme_court_query_profile(instance_parameters) == "smoke_vote_patterns":
        return _build_supreme_court_judicial_power_smoke_queries(instance_parameters)
    scope = _resolve_supreme_court_scope_and_query_parameters(instance_parameters)
    if "num_justices" in scope:
        return _build_supreme_court_subset_queries(int(cast(int, scope["num_justices"])))
    unanimous_liberal = supreme_court.build_supreme_court_unanimous_formula(liberal=True)
    unanimous_conservative = supreme_court.build_supreme_court_unanimous_formula(liberal=False)
    exactly_five_liberal = supreme_court.build_supreme_court_exactly_k_formula(5)
    exactly_four_liberal = supreme_court.build_supreme_court_exactly_k_formula(4)
    issue_true = supreme_court.ISSUE_ATOM
    issue_false = f"not {supreme_court.ISSUE_ATOM}"

    return (
        BenchmarkQuery(
            label="unanimous_liberal_given_judicial_power",
            target=unanimous_liberal,
            evidence=issue_true,
            description="Probability of a unanimous liberal decision when the case is judicial power.",
        ),
        BenchmarkQuery(
            label="unanimous_liberal_given_other_issues",
            target=unanimous_liberal,
            evidence=issue_false,
            description="Probability of a unanimous liberal decision when the case is not judicial power.",
        ),
        BenchmarkQuery(
            label="unanimous_conservative_given_judicial_power",
            target=unanimous_conservative,
            evidence=issue_true,
            description="Probability of a unanimous conservative decision when the case is judicial power.",
        ),
        BenchmarkQuery(
            label="unanimous_conservative_given_other_issues",
            target=unanimous_conservative,
            evidence=issue_false,
            description="Probability of a unanimous conservative decision when the case is not judicial power.",
        ),
        BenchmarkQuery(
            label="exactly_five_liberal_given_judicial_power",
            target=exactly_five_liberal,
            evidence=issue_true,
            description="Probability of an exact 5-to-4 liberal majority when the case is judicial power.",
        ),
        BenchmarkQuery(
            label="exactly_five_liberal_given_other_issues",
            target=exactly_five_liberal,
            evidence=issue_false,
            description="Probability of an exact 5-to-4 liberal majority when the case is not judicial power.",
        ),
        BenchmarkQuery(
            label="exactly_four_liberal_given_judicial_power",
            target=exactly_four_liberal,
            evidence=issue_true,
            description="Probability of an exact 5-to-4 conservative majority when the case is judicial power.",
        ),
        BenchmarkQuery(
            label="exactly_four_liberal_given_other_issues",
            target=exactly_four_liberal,
            evidence=issue_false,
            description="Probability of an exact 5-to-4 conservative majority when the case is not judicial power.",
        ),
    )


def _build_supreme_court_subset_queries(num_justices: int) -> tuple[BenchmarkQuery, ...]:
    """Vote-pattern queries over a k-justice scope (see num_justices)."""
    codes = supreme_court.supreme_court_scope_codes(num_justices)
    majority = num_justices // 2 + 1
    issue_true = supreme_court.ISSUE_ATOM
    issue_false = f"not {supreme_court.ISSUE_ATOM}"
    patterns = (
        ("unanimous_liberal",
         supreme_court.build_supreme_court_unanimous_formula(liberal=True, justice_codes=codes)),
        ("unanimous_conservative",
         supreme_court.build_supreme_court_unanimous_formula(liberal=False, justice_codes=codes)),
        (f"exactly_{majority}_liberal",
         supreme_court.build_supreme_court_exactly_k_formula(majority, justice_codes=codes)),
    )
    queries = []
    for name, target in patterns:
        for evidence, tag, text in ((issue_true, "judicial_power", "is"),
                                    (issue_false, "other_issues", "is not")):
            queries.append(BenchmarkQuery(
                label=f"{name}_given_{tag}",
                target=target,
                evidence=evidence,
                description=(f"Probability of the vote pattern {name} when the case {text} "
                             f"judicial power ({num_justices} justices)."),
            ))
    return tuple(queries)


def _build_supreme_court_judicial_power_smoke_queries(
    instance_parameters: dict[str, object],
) -> tuple[BenchmarkQuery, ...]:
    del instance_parameters
    smoke_codes = supreme_court.SMOKE_TEST_JUSTICE_CODES
    unanimous_liberal = supreme_court.build_supreme_court_unanimous_formula(
        liberal=True,
        justice_codes=smoke_codes,
    )
    unanimous_conservative = supreme_court.build_supreme_court_unanimous_formula(
        liberal=False,
        justice_codes=smoke_codes,
    )
    exactly_two_liberal = supreme_court.build_supreme_court_exactly_k_formula(2, justice_codes=smoke_codes)
    exactly_one_liberal = supreme_court.build_supreme_court_exactly_k_formula(1, justice_codes=smoke_codes)
    issue_true = supreme_court.ISSUE_ATOM
    issue_false = f"not {supreme_court.ISSUE_ATOM}"

    return (
        BenchmarkQuery(
            label="unanimous_liberal_given_judicial_power",
            target=unanimous_liberal,
            evidence=issue_true,
            description="Probability of a unanimous liberal decision on the reduced smoke-test slice when the case is judicial power.",
        ),
        BenchmarkQuery(
            label="unanimous_conservative_given_judicial_power",
            target=unanimous_conservative,
            evidence=issue_true,
            description="Probability of a unanimous conservative decision on the reduced smoke-test slice when the case is judicial power.",
        ),
        BenchmarkQuery(
            label="exactly_two_liberal_given_judicial_power",
            target=exactly_two_liberal,
            evidence=issue_true,
            description="Probability of an exact 2-to-1 liberal split on the reduced smoke-test slice when the case is judicial power.",
        ),
        BenchmarkQuery(
            label="exactly_one_liberal_given_judicial_power",
            target=exactly_one_liberal,
            evidence=issue_true,
            description="Probability of an exact 2-to-1 conservative split on the reduced smoke-test slice when the case is judicial power.",
        ),
        BenchmarkQuery(
            label="unanimous_liberal_given_other_issues",
            target=unanimous_liberal,
            evidence=issue_false,
            description="Probability of a unanimous liberal decision on the reduced smoke-test slice when the case is not judicial power.",
        ),
        BenchmarkQuery(
            label="unanimous_conservative_given_other_issues",
            target=unanimous_conservative,
            evidence=issue_false,
            description="Probability of a unanimous conservative decision on the reduced smoke-test slice when the case is not judicial power.",
        ),
        BenchmarkQuery(
            label="exactly_two_liberal_given_other_issues",
            target=exactly_two_liberal,
            evidence=issue_false,
            description="Probability of an exact 2-to-1 liberal split on the reduced smoke-test slice when the case is not judicial power.",
        ),
        BenchmarkQuery(
            label="exactly_one_liberal_given_other_issues",
            target=exactly_one_liberal,
            evidence=issue_false,
            description="Probability of an exact 2-to-1 conservative split on the reduced smoke-test slice when the case is not judicial power.",
        ),
    )



def _describe_supreme_court_single_source_controls(
    instance_parameters: dict[str, object],
    queries: tuple[BenchmarkQuery, ...],
    *,
    justice_codes: tuple[str, ...] | None = None,
) -> dict[str, object]:
    resolved = _resolve_supreme_court_judicial_power_parameters(instance_parameters)
    justices = supreme_court.resolve_supreme_court_justices(justice_codes)
    resolved_codes = [justice.code for justice in justices]
    scope_mode = (
        "full_nine_justice"
        if len(justices) == len(supreme_court.SUPREME_COURT_JUSTICES)
        else "reduced_smoke_three_justice"
    )
    variant = str(resolved["variant"])
    parameter_source = str(resolved["parameter_source"])
    query_profile = _effective_supreme_court_query_profile(resolved)
    scope_profile = "full" if scope_mode == "full_nine_justice" else "smoke"
    representation_map = {
        "point": "point_estimate",
        "bootstrap": "bootstrap_interval",
        "credal": "single_source_credal_interval",
    }
    uncertainty_policy: dict[str, object] = {
        "representation": representation_map[variant],
        "variant": variant,
    }
    if variant == "credal":
        uncertainty_policy.update(
            {
                "construction": "fit_centered_quantile_inflation",
                "uncertainty_scale": float(cast(float, resolved["uncertainty_scale"])),
                "reference_interval": "single_source_bootstrap_quantiles",
            }
        )
    return {
        "scope_policy": {
            "scope_mode": scope_mode,
            "scope_profile": scope_profile,
            "justice_count": len(justices),
            "justice_codes": resolved_codes,
            "issue_atom": supreme_court.ISSUE_ATOM,
        },
        "source_policy": {
            "source_mode": "single_source",
            "parameter_source": parameter_source,
            "graph_policy": "requested_source_track",
            "verification_snapshot_required": True,
        },
        "uncertainty_policy": uncertainty_policy,
        "query_policy": {
            "query_family": query_profile,
            "query_scope": scope_mode,
            "query_count": len(queries),
            "complexity_label": (
                "unanimous_and_exactly_k_vote_patterns"
                if query_profile == "full_vote_patterns"
                else "reduced_unanimous_and_exactly_k_vote_patterns"
            ),
            "max_formula_atoms": len(justices),
        },
    }


def _describe_supreme_court_dual_source_controls(
    instance_parameters: dict[str, object],
    queries: tuple[BenchmarkQuery, ...],
    *,
    justice_codes: tuple[str, ...] | None = None,
) -> dict[str, object]:
    justices = supreme_court.resolve_supreme_court_justices(justice_codes)
    scope_mode = (
        "full_nine_justice"
        if len(justices) == len(supreme_court.SUPREME_COURT_JUSTICES)
        else "reduced_smoke_three_justice"
    )
    query_profile = _effective_supreme_court_query_profile(instance_parameters)
    scope_profile = "full" if scope_mode == "full_nine_justice" else "smoke"
    return {
        "scope_policy": {
            "scope_mode": scope_mode,
            "scope_profile": scope_profile,
            "justice_count": len(justices),
            "justice_codes": [justice.code for justice in justices],
            "issue_atom": supreme_court.ISSUE_ATOM,
        },
        "source_policy": {
            "source_mode": "dual_source",
            "parameter_sources": list(cast(list[str], instance_parameters["parameter_sources"])),
            "graph_policy": str(instance_parameters["graph_policy"]),
            "verification_snapshot_required": True,
        },
        "uncertainty_policy": {
            "representation": "pooled_bootstrap_interval",
            "interval_policy": str(instance_parameters["interval_policy"]),
        },
        "query_policy": {
            "query_family": query_profile,
            "query_scope": scope_mode,
            "query_count": len(queries),
            "complexity_label": (
                "unanimous_and_exactly_k_vote_patterns"
                if query_profile == "full_vote_patterns"
                else "reduced_unanimous_and_exactly_k_vote_patterns"
            ),
            "max_formula_atoms": len(justices),
        },
    }



def _resolve_supreme_court_dual_source_credal_parameters(
    parameters: dict[str, object],
) -> dict[str, object]:
    fixed_parameters: dict[str, object] = {
        "graph_policy": "union",
        "interval_policy": "pooled_bootstrap_quantiles",
        "parameter_sources": list(supreme_court.DUAL_SOURCE_PARAMETER_SOURCES),
    }
    unsupported = sorted(
        key
        for key in parameters
        if key not in {*fixed_parameters, "batch_index", "scope_profile", "query_profile"}
    )
    if unsupported:
        raise ValueError(
            "The dual-source Supreme Court credal family uses a fixed source policy and does not accept "
            f"instance-parameter overrides: {', '.join(unsupported)}."
        )
    for key, expected_value in fixed_parameters.items():
        actual_value = parameters.get(key, expected_value)
        if actual_value != expected_value:
            raise ValueError(
                "The dual-source Supreme Court credal family uses fixed instance parameters and does not "
                f"allow overriding {key}: expected {expected_value!r}, received {actual_value!r}."
            )
    resolved = dict(fixed_parameters)
    resolved.update(_resolve_supreme_court_scope_and_query_parameters(parameters))
    if "batch_index" in parameters:
        resolved["batch_index"] = parameters["batch_index"]
    return resolved


def _build_supreme_court_dual_source_credal_instance_label(
    instance_parameters: dict[str, object],
) -> str:
    name_parts: list[str] = []
    if _effective_supreme_court_scope_profile(instance_parameters) == "smoke":
        name_parts.append("scope_smoke")
    name_parts.append("pooled")
    return "_".join(name_parts)


def _build_supreme_court_bundle(
    family: BenchmarkFamilySpec,
    instance_name: str,
    seed: int,
    instance_parameters: dict[str, object],
    *,
    justice_codes: tuple[str, ...] | None = None,
) -> BenchmarkArtifactBundle:
    resolved_parameters = _resolve_supreme_court_judicial_power_parameters(instance_parameters)
    effective_justice_codes = justice_codes
    if effective_justice_codes is None and resolved_parameters.get("scope_profile") == "smoke":
        effective_justice_codes = supreme_court.SMOKE_TEST_JUSTICE_CODES
    if effective_justice_codes is None and "num_justices" in resolved_parameters:
        effective_justice_codes = supreme_court.supreme_court_scope_codes(
            int(cast(int, resolved_parameters["num_justices"])))
    supreme_court.ensure_verified_supreme_court_source_snapshot(
        parameter_source=str(resolved_parameters["parameter_source"])
    )
    artifacts = supreme_court.load_supreme_court_judicial_power_artifacts(
        parameter_source=str(resolved_parameters["parameter_source"])
    )
    graph = supreme_court.build_supreme_court_chain_graph(
        instance_name,
        artifacts,
        justice_codes=effective_justice_codes,
    )
    atom_descriptions = {node: graph.node_descriptions.get(node, "") for node in graph.nodes()}
    narrative = NarrativeSpec(
        title=family.title,
        summary=family.narrative,
        benchmark_family=family.family_id,
        atom_descriptions=atom_descriptions,
    )
    lcn = supreme_court.build_supreme_court_judicial_power_lcn(
        name=instance_name,
        variant=str(resolved_parameters["variant"]),
        artifacts=artifacts,
        narrative=narrative,
        uncertainty_scale=float(
            cast(
                float,
                resolved_parameters.get(
                    "uncertainty_scale",
                    supreme_court.DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
                ),
            )
        ),
        justice_codes=effective_justice_codes,
    )
    decomposition = LCNDecomposition.from_lcn(lcn)
    skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)
    queries = family.build_queries(instance_parameters)
    benchmark_controls = _describe_supreme_court_single_source_controls(
        resolved_parameters,
        queries,
        justice_codes=effective_justice_codes,
    )
    return BenchmarkArtifactBundle(
        family_id=family.family_id,
        title=family.title,
        narrative=family.narrative,
        structural_property=family.structural_property,
        instance_name=instance_name,
        seed=seed,
        graph=graph,
        lcn=lcn,
        decomposition=decomposition,
        skeleton=skeleton,
        queries=queries,
        scenario_markdown=family.render_scenario_markdown(
            instance_name,
            seed,
            instance_parameters,
            queries,
            atom_descriptions,
            benchmark_controls=benchmark_controls,
        ),
        instance_parameters=instance_parameters,
        benchmark_controls=benchmark_controls,
    )


def _build_supreme_court_dual_source_credal_bundle(
    family: BenchmarkFamilySpec,
    instance_name: str,
    seed: int,
    instance_parameters: dict[str, object],
) -> BenchmarkArtifactBundle:
    effective_justice_codes: tuple[str, ...] | None = None
    if _effective_supreme_court_scope_profile(instance_parameters) == "smoke":
        effective_justice_codes = supreme_court.SMOKE_TEST_JUSTICE_CODES
    for parameter_source in supreme_court.DUAL_SOURCE_PARAMETER_SOURCES:
        supreme_court.ensure_verified_supreme_court_source_snapshot(
            parameter_source=parameter_source
        )
    artifacts_sources = supreme_court.load_supreme_court_dual_source_judicial_power_artifacts()
    graph = supreme_court.build_supreme_court_dual_source_chain_graph(
        instance_name,
        artifacts_sources,
        justice_codes=effective_justice_codes,
    )
    atom_descriptions = {node: graph.node_descriptions.get(node, "") for node in graph.nodes()}
    narrative = NarrativeSpec(
        title=family.title,
        summary=family.narrative,
        benchmark_family=family.family_id,
        atom_descriptions=atom_descriptions,
    )
    lcn = supreme_court.build_supreme_court_dual_source_pooled_lcn(
        name=instance_name,
        artifacts_sources=artifacts_sources,
        narrative=narrative,
        justice_codes=effective_justice_codes,
    )
    decomposition = LCNDecomposition.from_lcn(lcn)
    skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)
    queries = family.build_queries(instance_parameters)
    benchmark_controls = _describe_supreme_court_dual_source_controls(
        instance_parameters,
        queries,
        justice_codes=effective_justice_codes,
    )
    return BenchmarkArtifactBundle(
        family_id=family.family_id,
        title=family.title,
        narrative=family.narrative,
        structural_property=family.structural_property,
        instance_name=instance_name,
        seed=seed,
        graph=graph,
        lcn=lcn,
        decomposition=decomposition,
        skeleton=skeleton,
        queries=queries,
        scenario_markdown=family.render_scenario_markdown(
            instance_name,
            seed,
            instance_parameters,
            queries,
            atom_descriptions,
            benchmark_controls=benchmark_controls,
        ),
        instance_parameters=instance_parameters,
        benchmark_controls=benchmark_controls,
    )


def _build_supreme_court_judicial_power_bundle(
    family: BenchmarkFamilySpec,
    instance_name: str,
    seed: int,
    instance_parameters: dict[str, object],
) -> BenchmarkArtifactBundle:
    return _build_supreme_court_bundle(
        family,
        instance_name,
        seed,
        instance_parameters,
    )


def _build_supreme_court_judicial_power_smoke_bundle(
    family: BenchmarkFamilySpec,
    instance_name: str,
    seed: int,
    instance_parameters: dict[str, object],
) -> BenchmarkArtifactBundle:
    return _build_supreme_court_bundle(
        family,
        instance_name,
        seed,
        instance_parameters,
        justice_codes=supreme_court.SMOKE_TEST_JUSTICE_CODES,
    )


def _resolve_synthetic_court_parameters(parameters: dict[str, object]) -> dict[str, object]:
    k = _require_int_parameter(parameters, "num_voters", minimum=3)
    if k > 12:
        raise ValueError("Parameter 'num_voters' must be at most 12.")
    edge_prob = parameters.get("edge_prob", 0.4)
    if isinstance(edge_prob, bool) or not isinstance(edge_prob, (int, float)) or not 0 <= edge_prob <= 1:
        raise ValueError("Parameter 'edge_prob' must be in [0, 1].")
    max_degree = _require_int_parameter({"max_degree": parameters.get("max_degree", 4)}, "max_degree", minimum=1)
    variant = str(parameters.get("variant", "credal")).lower()
    if variant not in {"point", "credal"}:
        raise ValueError("Parameter 'variant' must be 'point' or 'credal'.")
    resolved: dict[str, object] = {"num_voters": k, "edge_prob": float(edge_prob),
                                   "max_degree": max_degree, "variant": variant}
    if variant == "credal":
        width = parameters.get("width", 0.05)
        if isinstance(width, bool) or not isinstance(width, (int, float)) or not 0 < width < 0.5:
            raise ValueError("Parameter 'width' must be in (0, 0.5).")
        resolved["width"] = float(width)
    return resolved


def _build_synthetic_court_instance_label(instance_parameters: dict[str, object]) -> str:
    p = _resolve_synthetic_court_parameters(instance_parameters)
    label = f"v{p['num_voters']}_p{round(100 * float(cast(float, p['edge_prob'])))}_d{p['max_degree']}_{p['variant']}"
    if p["variant"] == "credal":
        label += f"_w{round(1000 * float(cast(float, p['width'])))}"
    return label


def _build_synthetic_court_queries(instance_parameters: dict[str, object]) -> tuple[BenchmarkQuery, ...]:
    k = int(cast(int, _resolve_synthetic_court_parameters(instance_parameters)["num_voters"]))
    issue = synthetic_court.ISSUE_ATOM
    out = [BenchmarkQuery(
        label="first_vote_given_issue", target=synthetic_court.voter_atom(1), evidence=issue,
        description="Probability that voter 1 votes liberal when the case is in the issue area.")]
    for liberal in (True, False):
        for ev, tag in ((issue, "issue"), (f"not {issue}", "other")):
            out.append(BenchmarkQuery(
                label=f"unanimous_{'liberal' if liberal else 'conservative'}_given_{tag}",
                target=synthetic_court.unanimous_formula(k, liberal), evidence=ev,
                description="Probability of a unanimous vote."))
    return tuple(out)


def _build_synthetic_court_bundle(
    family: BenchmarkFamilySpec,
    instance_name: str,
    seed: int,
    instance_parameters: dict[str, object],
) -> BenchmarkArtifactBundle:
    import random
    p = _resolve_synthetic_court_parameters(instance_parameters)
    k = int(cast(int, p["num_voters"]))
    rng = random.Random(f"synthetic_court:{seed}:{k}")
    edges = synthetic_court.synthetic_voter_graph(
        k, float(cast(float, p["edge_prob"])), int(cast(int, p["max_degree"])), rng)
    params = synthetic_court.synthetic_parameters(k, edges, rng)
    graph = synthetic_court.build_synthetic_court_chain_graph(instance_name, k, edges)
    atom_descriptions = {node: graph.node_descriptions.get(node, "") for node in graph.nodes()}
    narrative = NarrativeSpec(title=family.title, summary=family.narrative,
                              benchmark_family=family.family_id,
                              atom_descriptions=atom_descriptions)
    lcn = synthetic_court.build_synthetic_court_lcn(
        name=instance_name, narrative=narrative, num_voters=k, edges=edges,
        parameters=params, variant=str(p["variant"]),
        width=float(cast(float, p.get("width", 0.0))))
    decomposition = LCNDecomposition.from_lcn(lcn)
    skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)
    queries = family.build_queries(instance_parameters)
    return BenchmarkArtifactBundle(
        family_id=family.family_id, title=family.title, narrative=family.narrative,
        structural_property=family.structural_property, instance_name=instance_name,
        seed=seed, graph=graph, lcn=lcn, decomposition=decomposition, skeleton=skeleton,
        queries=queries,
        scenario_markdown=family.render_scenario_markdown(
            instance_name, seed, instance_parameters, queries, atom_descriptions),
        instance_parameters=instance_parameters,
    )


_BENCHMARK_FAMILIES: dict[str, BenchmarkFamilySpec] = {
    "synthetic_court": BenchmarkFamilySpec(
        family_id="synthetic_court",
        title="Synthetic Court",
        narrative=(
            "A synthetic stand-in for the Supreme Court judicial-power benchmark: one issue atom feeding a"
            " k-voter undirected interaction component, with every voter conditioned on each configuration of"
            " the issue and its neighbours. Parameters come from a seeded issue-dependent Ising model, so"
            " every instance is consistent by construction."
        ),
        structural_property=(
            "The issue atom is an exogenous parent of every vote, and the k vote atoms form one undirected"
            " chain component (a random connected graph of bounded degree)."
        ),
        atom_descriptions={},
        graph_builder=lambda name, instance_parameters: ChainGraph(name=name),
        query_builder=_build_synthetic_court_queries,
        default_seed=0,
        default_instance_parameters={"num_voters": 5, "variant": "credal"},
        parameter_resolver=_resolve_synthetic_court_parameters,
        instance_name_builder=_build_synthetic_court_instance_label,
        bundle_builder=_build_synthetic_court_bundle,
    ),
    "alarm_response": BenchmarkFamilySpec(
        family_id="alarm_response",
        title="Alarm Response",
        narrative=(
            "A small chain-graph benchmark about alarm activation, resident calls, and concern propagation."
        ),
        structural_property=(
            "Directed burglary and earthquake causes feed into alarm activation, while resident call and concern"
            " remain an undirected coupled child component."
        ),
        atom_descriptions={
            "Alarm": "The alarm is triggered.",
            "Burglary": "A burglary occurs.",
            "Call": "A resident calls to report the alarm.",
            "Concern": "A resident becomes concerned.",
            "Earthquake": "An earthquake occurs.",
        },
        graph_builder=_build_alarm_response_graph,
        queries=(
            BenchmarkQuery(
                label="alarm_given_causes",
                target="Alarm",
                evidence="Burglary and Earthquake",
                description="Inspect how the alarm responds to its upstream causes.",
            ),
            BenchmarkQuery(
                label="call_and_concern_given_alarm",
                target="Call and Concern",
                evidence="Alarm",
                description="Inspect the coupled resident response given the alarm.",
            ),
        ),
    ),
    "clinic_triage": BenchmarkFamilySpec(
        family_id="clinic_triage",
        title="Clinic Triage",
        narrative=(
            "A clinic benchmark about symptoms, triage, testing, and coordinated callback or follow-up decisions."
        ),
        structural_property=(
            "Symptoms and triage decisions flow forward through directed edges, while callback and follow-up"
            " form an undirected coordination component that preserves chain-graph structure."
        ),
        atom_descriptions={
            "Callback": "The clinic calls the patient with next-step guidance.",
            "FollowUp": "A follow-up visit is arranged.",
            "Symptoms": "A patient presents with concerning symptoms.",
            "TestOrder": "The clinician orders a diagnostic test.",
            "Triage": "The clinic triages the patient.",
        },
        graph_builder=_build_clinic_triage_graph,
        queries=(
            BenchmarkQuery(
                label="test_order_given_triage",
                target="TestOrder",
                evidence="Triage",
                description="Inspect how triage drives a diagnostic test decision.",
            ),
            BenchmarkQuery(
                label="callback_and_followup_given_test",
                target="Callback and FollowUp",
                evidence="TestOrder",
                description="Inspect the coordinated callback and follow-up response once testing is ordered.",
            ),
        ),
    ),
    "maintenance_escalation": BenchmarkFamilySpec(
        family_id="maintenance_escalation",
        title="Maintenance Escalation",
        narrative=(
            "A scalable operations benchmark where issue signals move through repeated review and repair stages."
        ),
        structural_property=(
            "Each stage contains an undirected review-repair component, and repair output feeds the next stage"
            " through directed escalation edges."
        ),
        atom_descriptions={},
        graph_builder=_build_maintenance_escalation_graph,
        query_builder=_build_maintenance_queries,
        default_instance_parameters={"num_stages": 3},
        parameter_resolver=_resolve_maintenance_parameters,
        instance_name_builder=_build_maintenance_instance_label,
    ),
    "alarm_cascade": BenchmarkFamilySpec(
        family_id="alarm_cascade",
        title="Alarm Cascade",
        narrative=(
            "A scalable chain of local alarm-response modules where each site can trigger the next site downstream."
        ),
        structural_property=(
            "Each site keeps a fixed local response component {Call_i, Concern_i}, and only a single alarm"
            " signal propagates forward between sites, so the family scope width remains bounded as sites grow."
        ),
        atom_descriptions={},
        graph_builder=_build_alarm_cascade_graph,
        query_builder=_build_alarm_cascade_queries,
        default_instance_parameters={"num_sites": 3},
        parameter_resolver=_resolve_alarm_cascade_parameters,
        instance_name_builder=_build_alarm_cascade_instance_label,
    ),
    "clinic_referral_chain": BenchmarkFamilySpec(
        family_id="clinic_referral_chain",
        title="Clinic Referral Chain",
        narrative=(
            "A scalable referral benchmark where each clinic stage has a coordinated review team before passing"
            " a decision to the next stage."
        ),
        structural_property=(
            "Each stage contains an undirected review-team component, and the team decision feeds the next"
            " referral stage through directed edges, so increasing team size widens the family scope."
        ),
        atom_descriptions={},
        graph_builder=_build_clinic_referral_chain_graph,
        query_builder=_build_clinic_referral_chain_queries,
        default_instance_parameters={"num_stages": 3, "team_size": 2},
        parameter_resolver=_resolve_clinic_referral_chain_parameters,
        instance_name_builder=_build_clinic_referral_chain_instance_label,
    ),
    "wildfire_evacuation_chain": BenchmarkFamilySpec(
        family_id="wildfire_evacuation_chain",
        title="Wildfire Evacuation Chain",
        narrative=(
            "A paper-oriented wildfire benchmark where each zone makes a local evacuation decision before the"
            " threat propagates to the next zone."
        ),
        structural_property=(
            "Each zone has a fixed local response component {Shelter_i, Patrol_i}, while only a single"
            " evacuation signal propagates forward, so problem size grows with bounded family scope width."
        ),
        atom_descriptions={},
        graph_builder=_build_wildfire_evacuation_chain_graph,
        query_builder=_build_wildfire_evacuation_chain_queries,
        default_instance_parameters={"num_zones": 3},
        parameter_resolver=_resolve_wildfire_evacuation_chain_parameters,
        instance_name_builder=_build_wildfire_evacuation_chain_instance_label,
    ),
    "specialist_board_chain": BenchmarkFamilySpec(
        family_id="specialist_board_chain",
        title="Specialist Board Chain",
        narrative=(
            "A paper-oriented specialist-review benchmark where a growing medical board evaluates each case"
            " before passing a treatment decision downstream."
        ),
        structural_property=(
            "Each stage contains an undirected specialist-board component, and increasing board size widens the"
            " family scope while the decision chain continues across stages."
        ),
        atom_descriptions={},
        graph_builder=_build_specialist_board_chain_graph,
        query_builder=_build_specialist_board_chain_queries,
        default_instance_parameters={"num_stages": 3, "board_size": 3},
        parameter_resolver=_resolve_specialist_board_chain_parameters,
        instance_name_builder=_build_specialist_board_chain_instance_label,
    ),
    "supreme_court_judicial_power": BenchmarkFamilySpec(
        family_id="supreme_court_judicial_power",
        title="Supreme Court Judicial Power",
        narrative=(
            "A data-backed benchmark derived from the Supreme Court judicial-power fit, with one issue atom"
            " feeding a single nine-justice undirected interaction component sourced either from the executed"
            " HITON artifacts or a paper-aligned XMRF re-estimation."
        ),
        structural_property=(
            "The issue atom is an exogenous parent of every justice vote, and the nine justice atoms form one"
            " learned undirected chain component selected by the requested Supreme Court parameter source."
        ),
        atom_descriptions={},
        graph_builder=lambda name, instance_parameters: ChainGraph(name=name),
        query_builder=_build_supreme_court_judicial_power_queries,
        default_seed=0,
        default_instance_parameters={"variant": "bootstrap", "parameter_source": "hiton"},
        parameter_resolver=_resolve_supreme_court_judicial_power_parameters,
        instance_name_builder=_build_supreme_court_judicial_power_instance_label,
        bundle_builder=_build_supreme_court_judicial_power_bundle,
    ),
    "supreme_court_judicial_power_smoke": BenchmarkFamilySpec(
        family_id="supreme_court_judicial_power_smoke",
        title="Supreme Court Judicial Power Smoke",
        narrative=(
            "A reduced data-backed sanity-check slice of the Supreme Court judicial-power benchmark that keeps"
            " the issue atom and an induced three-justice interaction component for downstream smoke tests."
        ),
        structural_property=(
            "The issue atom remains an exogenous parent of every justice vote, while the smoke-test family keeps"
            " only the induced Rehnquist-Kennedy-Thomas undirected component as a lightweight downstream check."
        ),
        atom_descriptions={},
        graph_builder=lambda name, instance_parameters: ChainGraph(name=name),
        query_builder=_build_supreme_court_judicial_power_smoke_queries,
        default_seed=0,
        default_instance_parameters={"variant": "point", "parameter_source": "hiton"},
        parameter_resolver=_resolve_supreme_court_judicial_power_parameters,
        instance_name_builder=_build_supreme_court_judicial_power_instance_label,
        bundle_builder=_build_supreme_court_judicial_power_smoke_bundle,
    ),
    "supreme_court_judicial_power_dual_source_credal": BenchmarkFamilySpec(
        family_id="supreme_court_judicial_power_dual_source_credal",
        title="Supreme Court Judicial Power Dual-Source Credal",
        narrative=(
            "A dual-source credal benchmark for the Supreme Court judicial-power setting that fixes the logical"
            " layer, uses the union of the HITON and XMRF interaction graphs, and pools both bootstrap tracks"
            " directly into released local intervals."
        ),
        structural_property=(
            "The issue atom remains an exogenous parent of every justice vote, while the justice interaction"
            " component is the union of the HITON and XMRF learned graphs and each local interval is the pooled"
            " empirical 2.5%-97.5% quantile envelope over both bootstrap sources."
        ),
        atom_descriptions={},
        graph_builder=lambda name, instance_parameters: ChainGraph(name=name),
        query_builder=_build_supreme_court_judicial_power_queries,
        default_seed=0,
        default_instance_parameters={
            "graph_policy": "union",
            "interval_policy": "pooled_bootstrap_quantiles",
            "parameter_sources": ["hiton", "xmrf"],
        },
        parameter_resolver=_resolve_supreme_court_dual_source_credal_parameters,
        instance_name_builder=_build_supreme_court_dual_source_credal_instance_label,
        bundle_builder=_build_supreme_court_dual_source_credal_bundle,
    ),
}


_BENCHMARK_SUITES: dict[str, BenchmarkSuiteSpec] = {
    "paper_ready_small": BenchmarkSuiteSpec(
        suite_id="paper_ready_small",
        title="Paper-Ready Small Suite",
        description=(
            "A compact suite spanning one baseline family, one additional realistic family, and one scalable"
            " parametric family instance for paper-oriented artifact review."
        ),
        instances=(
            BenchmarkSuiteInstance(family_id="alarm_response", seed=42),
            BenchmarkSuiteInstance(family_id="clinic_triage", seed=48),
            BenchmarkSuiteInstance(
                family_id="maintenance_escalation",
                seed=55,
                instance_parameters={"num_stages": 4},
            ),
        ),
    ),
    "maintenance_scaling": BenchmarkSuiteSpec(
        suite_id="maintenance_scaling",
        title="Maintenance Scaling Suite",
        description=(
            "A parametric suite that holds the benchmark narrative fixed while increasing the number of"
            " maintenance escalation stages."
        ),
        instances=(
            BenchmarkSuiteInstance(family_id="maintenance_escalation", seed=64, instance_parameters={"num_stages": 2}),
            BenchmarkSuiteInstance(family_id="maintenance_escalation", seed=64, instance_parameters={"num_stages": 3}),
            BenchmarkSuiteInstance(family_id="maintenance_escalation", seed=64, instance_parameters={"num_stages": 4}),
        ),
    ),
    "benchmark_scaling_directions": BenchmarkSuiteSpec(
        suite_id="benchmark_scaling_directions",
        title="Benchmark Scaling Directions",
        description=(
            "A two-instance suite that contrasts bounded-width scaling against width-growing scaling in the"
            " chain-graph benchmark library."
        ),
        instances=(
            BenchmarkSuiteInstance(family_id="alarm_cascade", seed=72, instance_parameters={"num_sites": 8}),
            BenchmarkSuiteInstance(
                family_id="clinic_referral_chain",
                seed=73,
                instance_parameters={"num_stages": 4, "team_size": 4},
            ),
        ),
    ),
    "paper_scaling_directions": BenchmarkSuiteSpec(
        suite_id="paper_scaling_directions",
        title="Paper Scaling Directions",
        description=(
            "A paper-oriented suite that contrasts bounded-width wildfire scaling against width-growing"
            " specialist-board scaling."
        ),
        instances=(
            BenchmarkSuiteInstance(
                family_id="wildfire_evacuation_chain",
                seed=74,
                instance_parameters={"num_zones": 10},
            ),
            BenchmarkSuiteInstance(
                family_id="specialist_board_chain",
                seed=75,
                instance_parameters={"num_stages": 5, "board_size": 5},
            ),
        ),
    ),
    "supreme_court_judicial_power_variants": BenchmarkSuiteSpec(
        suite_id="supreme_court_judicial_power_variants",
        title="Supreme Court Judicial Power Variants",
        description=(
            "A two-instance suite that exports both the point-valued and bootstrap-interval judicial-power"
            " variants of the executed Supreme Court benchmark."
        ),
        instances=(
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power",
                seed=0,
                instance_parameters={"variant": "point", "parameter_source": "hiton"},
            ),
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power",
                seed=0,
                instance_parameters={"variant": "bootstrap", "parameter_source": "hiton"},
            ),
        ),
    ),
    "supreme_court_judicial_power_source_variants": BenchmarkSuiteSpec(
        suite_id="supreme_court_judicial_power_source_variants",
        title="Supreme Court Judicial Power Source Variants",
        description=(
            "A two-instance suite that holds the query set fixed while comparing the executed HITON source"
            " against a paper-aligned XMRF-style re-estimation through aligned single-source credal"
            " releases for the judicial-power benchmark."
        ),
        instances=(
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power",
                seed=0,
                instance_parameters={
                    "variant": "credal",
                    "parameter_source": "hiton",
                    "uncertainty_scale": supreme_court.DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
                },
            ),
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power",
                seed=0,
                instance_parameters={
                    "variant": "credal",
                    "parameter_source": "xmrf",
                    "uncertainty_scale": supreme_court.DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
                },
            ),
        ),
        problem_category=_build_problem_category(
            track_id="supreme_court_comparison_track",
            category_id="source_comparison",
            title="Source Comparison",
            description=(
                "Keep the logical judicial-power benchmark fixed and compare the HITON and XMRF source tracks"
                " through aligned single-source credal releases."
            ),
            comparison_axis="source_policy",
            display_order=1,
            downstream_note=(
                "Both single-source credal instances keep the lightweight 369-sentence single-source structure,"
                " remain export-valid and compatibility-clean against the patched downstream path, and are"
                " suitable for direct solver handoff through the exported manifest."
            ),
        ),
    ),
    "supreme_court_judicial_power_release_comparison": BenchmarkSuiteSpec(
        suite_id="supreme_court_judicial_power_release_comparison",
        title="Supreme Court Judicial Power Release Comparison",
        description=(
            "A three-instance suite that keeps the logical judicial-power benchmark fixed while comparing"
            " a single-source fit-centered credal release, a single-source bootstrap-interval release,"
            " and the dual-source pooled credal release."
        ),
        instances=(
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power",
                seed=0,
                instance_parameters={
                    "variant": "credal",
                    "parameter_source": "hiton",
                    "uncertainty_scale": supreme_court.DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
                },
            ),
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power",
                seed=0,
                instance_parameters={"variant": "bootstrap", "parameter_source": "hiton"},
            ),
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power_dual_source_credal",
                seed=0,
            ),
        ),
        problem_category=_build_problem_category(
            track_id="supreme_court_comparison_track",
            category_id="release_comparison",
            title="Release Comparison",
            description=(
                "Keep the source track fixed and compare a single-source fit-centered credal release, a"
                " single-source bootstrap interval release, and the pooled dual-source credal release."
            ),
            comparison_axis="release_policy",
            display_order=2,
            downstream_note=(
                "The two single-source interval-valued releases remain export-valid and compatibility-clean on"
                " the patched downstream path; the pooled dual-source credal instance is still the current"
                " heavy Ariel runtime boundary."
            ),
        ),
    ),
    "supreme_court_judicial_power_credal_source_comparison": BenchmarkSuiteSpec(
        suite_id="supreme_court_judicial_power_credal_source_comparison",
        title="Supreme Court Judicial Power Credal Source Comparison",
        description=(
            "A three-instance suite that keeps the logical benchmark and query set fixed while comparing"
            " HITON bootstrap intervals, XMRF bootstrap intervals, and the pooled dual-source credal"
            " release."
        ),
        instances=(
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power",
                seed=0,
                instance_parameters={"variant": "bootstrap", "parameter_source": "hiton"},
            ),
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power",
                seed=0,
                instance_parameters={"variant": "bootstrap", "parameter_source": "xmrf"},
            ),
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power_dual_source_credal",
                seed=0,
            ),
        ),
        problem_category=_build_problem_category(
            track_id="supreme_court_comparison_track",
            category_id="credal_source_comparison",
            title="Credal Source Comparison",
            description=(
                "Keep the logical benchmark fixed and compare HITON bootstrap intervals, XMRF bootstrap"
                " intervals, and the pooled dual-source credal release."
            ),
            comparison_axis="uncertainty_and_source_policy",
            display_order=3,
            downstream_note=(
                "The single-source bootstrap instances are solver-ready through the exported manifest; the pooled"
                " dual-source credal instance remains the known post-LMC heavy Ariel runtime boundary."
            ),
        ),
    ),
    "supreme_court_judicial_power_smoke": BenchmarkSuiteSpec(
        suite_id="supreme_court_judicial_power_smoke",
        title="Supreme Court Judicial Power Smoke",
        description=(
            "A one-instance reduced sanity-check suite built from the induced Rehnquist-Kennedy-Thomas"
            " subgraph of the judicial-power benchmark for downstream smoke testing."
        ),
        instances=(
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power_smoke",
                seed=0,
                instance_parameters={"variant": "point", "parameter_source": "hiton"},
            ),
        ),
    ),
    "supreme_court_judicial_power_dual_source_credal": BenchmarkSuiteSpec(
        suite_id="supreme_court_judicial_power_dual_source_credal",
        title="Supreme Court Judicial Power Dual-Source Credal",
        description=(
            "A one-instance exported credal suite that fixes the logical benchmark, uses the union of the"
            " HITON and XMRF justice interaction graphs, and pools the two bootstrap sources directly into"
            " each local released interval."
        ),
        instances=(
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power_dual_source_credal",
                seed=0,
            ),
        ),
    ),
    "supreme_court_judicial_power_xmrf_smoke": BenchmarkSuiteSpec(
        suite_id="supreme_court_judicial_power_xmrf_smoke",
        title="Supreme Court Judicial Power XMRF Smoke",
        description=(
            "A one-instance reduced smoke suite that keeps the existing three-justice sanity-check slice but"
            " swaps its parameter source to the paper-aligned XMRF re-estimation path."
        ),
        instances=(
            BenchmarkSuiteInstance(
                family_id="supreme_court_judicial_power_smoke",
                seed=0,
                instance_parameters={"variant": "point", "parameter_source": "xmrf"},
            ),
        ),
    ),
}


def list_benchmark_family_ids() -> tuple[str, ...]:
    return tuple(sorted(_BENCHMARK_FAMILIES))


def list_benchmark_family_summaries() -> tuple[BenchmarkFamilySummary, ...]:
    return tuple(_BENCHMARK_FAMILIES[family_id].summary() for family_id in list_benchmark_family_ids())


def get_benchmark_family(family_id: str) -> BenchmarkFamilySpec:
    try:
        return _BENCHMARK_FAMILIES[family_id]
    except KeyError as exc:
        available = ", ".join(list_benchmark_family_ids())
        raise ValueError(f"Unknown benchmark family '{family_id}'. Available families: {available}") from exc


def list_benchmark_suite_ids() -> tuple[str, ...]:
    return tuple(sorted(_BENCHMARK_SUITES))


def get_benchmark_suite(suite_id: str) -> BenchmarkSuiteSpec:
    try:
        return _BENCHMARK_SUITES[suite_id]
    except KeyError as exc:
        available = ", ".join(list_benchmark_suite_ids())
        raise ValueError(f"Unknown benchmark suite '{suite_id}'. Available suites: {available}") from exc


__all__ = [
    "BenchmarkArtifactBundle",
    "BenchmarkFamilySpec",
    "BenchmarkFamilySummary",
    "BenchmarkQuery",
    "BenchmarkSuiteInstance",
    "BenchmarkSuiteSpec",
    "get_benchmark_family",
    "get_benchmark_suite",
    "list_benchmark_family_ids",
    "list_benchmark_family_summaries",
    "list_benchmark_suite_ids",
]
