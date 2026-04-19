from lcn_chain_graph.chain_graph import ChainGraph
from lcn_chain_graph.converters import chain_graph_to_lcn
from lcn_chain_graph.decomposition import LCNDecomposition
from lcn_chain_graph.inference_skeleton import InferenceSkeletonBuilder
from lcn_chain_graph.parameterization import IntervalParameterizer


def test_decomposition_and_skeleton_capture_component_families() -> None:
    graph = ChainGraph(name="decomposition_demo")
    for node in ("A", "B", "C"):
        graph.add_node(node)
    graph.add_undirected_edge("A", "B")
    graph.add_directed_edge("A", "C")
    graph.add_directed_edge("B", "C")

    model = chain_graph_to_lcn(graph, parameterizer=IntervalParameterizer(seed=11))
    decomposition = LCNDecomposition.from_lcn(model)
    skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)

    assert len(decomposition.families) == 2

    child_components = {family.child_component for family in decomposition.families}
    assert child_components == {("A", "B"), ("C",)}

    c_family = next(family for family in decomposition.families if family.child_component == ("C",))
    assert c_family.scope == ("A", "B", "C")
    assert any(label.startswith("link_") for label in c_family.sentence_labels)

    assert len(skeleton.subproblems) == 2
    assert any(edge.message_kind == "factor_to_component" for edge in skeleton.message_edges)
    assert skeleton.execution_order == ("component:A+B", "component:C")
