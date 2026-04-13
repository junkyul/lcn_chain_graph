from __future__ import annotations

from dataclasses import dataclass
import random

from lcn_chain_graph.chain_graph import ChainGraph


@dataclass
class ChainGraphGenerator:
    seed: int = 42

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def generate(
        self,
        num_nodes: int,
        *,
        min_component_size: int = 1,
        max_component_size: int = 3,
        component_edge_prob: float = 0.45,
        undirected_density: float = 0.8,
        prefix: str = "X",
        name: str = "generated_chain_graph",
    ) -> ChainGraph:
        if num_nodes < 2:
            raise ValueError("At least two nodes are required.")
        if min_component_size < 1 or max_component_size < min_component_size:
            raise ValueError("Invalid component size range.")

        graph = ChainGraph(name=name)
        nodes = [f"{prefix}{index}" for index in range(1, num_nodes + 1)]
        for node in nodes:
            graph.add_node(node, description=f"Generated proposition {node}")

        components: list[list[str]] = []
        cursor = 0
        while cursor < len(nodes):
            remaining = len(nodes) - cursor
            size = self._rng.randint(min_component_size, max_component_size)
            size = min(size, remaining)
            components.append(nodes[cursor:cursor + size])
            cursor += size

        for component in components:
            if len(component) == 1:
                continue
            shuffled = component[:]
            self._rng.shuffle(shuffled)
            for index in range(1, len(shuffled)):
                graph.add_undirected_edge(shuffled[index - 1], shuffled[index])
            for left_index, left in enumerate(component):
                for right in component[left_index + 1:]:
                    if frozenset((left, right)) in graph.undirected_edges:
                        continue
                    if self._rng.random() <= undirected_density:
                        graph.add_undirected_edge(left, right)

        for child_index in range(1, len(components)):
            parent_candidates = list(range(child_index))
            chosen = [index for index in parent_candidates if self._rng.random() <= component_edge_prob]
            if not chosen:
                chosen = [self._rng.choice(parent_candidates)]
            for parent_index in chosen:
                for parent_node in components[parent_index]:
                    for child_node in components[child_index]:
                        graph.add_directed_edge(parent_node, child_node)

        return graph
