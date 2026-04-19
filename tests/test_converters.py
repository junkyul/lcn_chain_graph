from lcn_chain_graph.chain_graph import ChainGraph
from lcn_chain_graph.benchmark_family import get_benchmark_family
from lcn_chain_graph.converters import chain_graph_to_lcn, lcn_to_chain_graph
from lcn_chain_graph.parameterization import IntervalParameterizer


def test_chain_graph_roundtrip_preserves_component_structure() -> None:
    graph = ChainGraph(name="roundtrip_demo")
    for node in ("A", "B", "C", "D"):
        graph.add_node(node)
    graph.add_undirected_edge("A", "B")
    graph.add_undirected_edge("C", "D")
    for source in ("A", "B"):
        for target in ("C", "D"):
            graph.add_directed_edge(source, target)

    model = chain_graph_to_lcn(graph, parameterizer=IntervalParameterizer(seed=3))
    derived = lcn_to_chain_graph(model)

    assert derived.is_chain_graph()
    assert set(derived.chain_components()) == {("A", "B"), ("C", "D")}
    assert derived.directed_edges == graph.directed_edges
    assert derived.undirected_edges == graph.undirected_edges


def test_generated_component_relations_are_bounded_by_singleton_priors() -> None:
    family = get_benchmark_family("clinic_referral_chain")
    bundle = family.instantiate(seed=73, instance_parameters={"num_stages": 4, "team_size": 4})

    atom_prior_bounds = {
        sentence.phi.text: (sentence.lower, sentence.upper)
        for sentence in bundle.lcn.sentences
        if sentence.role == "atom_prior"
    }

    for sentence in bundle.lcn.sentences:
        if sentence.role != "component_relation":
            continue
        component_atoms = sentence.phi.atoms()
        assert sentence.lower <= min(atom_prior_bounds[atom][0] for atom in component_atoms)
        assert sentence.upper <= min(atom_prior_bounds[atom][1] for atom in component_atoms)
