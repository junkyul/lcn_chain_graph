from lcn_chain_graph.generator import ChainGraphGenerator


def test_generator_returns_valid_chain_graph() -> None:
    graph = ChainGraphGenerator(seed=7).generate(num_nodes=9)

    assert graph.is_chain_graph()
    assert sum(len(component) for component in graph.chain_components()) == 9
    assert len(graph.chain_components()) >= 1


def test_generator_is_deterministic_for_fixed_seed() -> None:
    graph_one = ChainGraphGenerator(seed=17).generate(num_nodes=8)
    graph_two = ChainGraphGenerator(seed=17).generate(num_nodes=8)

    assert graph_one.to_dict() == graph_two.to_dict()
