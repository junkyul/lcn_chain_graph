from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field


Component = tuple[str, ...]


@dataclass
class ChainGraph:
    name: str = ""
    node_descriptions: dict[str, str] = field(default_factory=dict)
    directed_edges: set[tuple[str, str]] = field(default_factory=set)
    undirected_edges: set[frozenset[str]] = field(default_factory=set)

    def add_node(self, node: str, description: str = "") -> None:
        if node not in self.node_descriptions:
            self.node_descriptions[node] = description
        elif description and not self.node_descriptions[node]:
            self.node_descriptions[node] = description

    def nodes(self) -> tuple[str, ...]:
        return tuple(sorted(self.node_descriptions))

    def add_directed_edge(self, source: str, target: str) -> None:
        if source == target:
            raise ValueError("Self loops are not supported.")
        self.add_node(source)
        self.add_node(target)
        self.directed_edges.add((source, target))

    def add_undirected_edge(self, left: str, right: str) -> None:
        if left == right:
            raise ValueError("Self loops are not supported.")
        self.add_node(left)
        self.add_node(right)
        self.undirected_edges.add(frozenset((left, right)))

    def _undirected_adjacency(self) -> dict[str, set[str]]:
        adjacency: dict[str, set[str]] = {node: set() for node in self.nodes()}
        for edge in self.undirected_edges:
            left, right = sorted(edge)
            adjacency[left].add(right)
            adjacency[right].add(left)
        return adjacency

    def chain_components(self) -> tuple[Component, ...]:
        adjacency = self._undirected_adjacency()
        remaining = set(self.nodes())
        components: list[Component] = []
        while remaining:
            start = min(remaining)
            queue = deque([start])
            remaining.remove(start)
            component: list[str] = []
            while queue:
                node = queue.popleft()
                component.append(node)
                for neighbor in sorted(adjacency[node]):
                    if neighbor in remaining:
                        remaining.remove(neighbor)
                        queue.append(neighbor)
            components.append(tuple(sorted(component)))
        return tuple(components)

    def component_index(self) -> dict[str, int]:
        mapping: dict[str, int] = {}
        for index, component in enumerate(self.chain_components()):
            for node in component:
                mapping[node] = index
        return mapping

    def component_edges(self) -> set[tuple[int, int]]:
        index = self.component_index()
        edges: set[tuple[int, int]] = set()
        for source, target in self.directed_edges:
            edges.add((index[source], index[target]))
        return edges

    def is_chain_graph(self) -> bool:
        index = self.component_index()
        for source, target in self.directed_edges:
            if index[source] == index[target]:
                return False

        indegree: defaultdict[int, int] = defaultdict(int)
        adjacency: defaultdict[int, set[int]] = defaultdict(set)
        num_components = len(self.chain_components())
        for source_index, target_index in self.component_edges():
            if source_index == target_index:
                return False
            if target_index not in adjacency[source_index]:
                adjacency[source_index].add(target_index)
                indegree[target_index] += 1

        queue = deque(sorted(index for index in range(num_components) if indegree[index] == 0))
        visited = 0
        while queue:
            current = queue.popleft()
            visited += 1
            for neighbor in sorted(adjacency[current]):
                indegree[neighbor] -= 1
                if indegree[neighbor] == 0:
                    queue.append(neighbor)
        return visited == num_components

    def topological_components(self) -> tuple[Component, ...]:
        if not self.is_chain_graph():
            raise ValueError("Graph is not a valid chain graph.")

        components = self.chain_components()
        indegree: defaultdict[int, int] = defaultdict(int)
        adjacency: defaultdict[int, set[int]] = defaultdict(set)
        for source_index, target_index in self.component_edges():
            if target_index not in adjacency[source_index]:
                adjacency[source_index].add(target_index)
                indegree[target_index] += 1

        queue = deque(sorted(index for index in range(len(components)) if indegree[index] == 0))
        ordered: list[Component] = []
        while queue:
            current = queue.popleft()
            ordered.append(components[current])
            for neighbor in sorted(adjacency[current]):
                indegree[neighbor] -= 1
                if indegree[neighbor] == 0:
                    queue.append(neighbor)
        return tuple(ordered)

    def parent_components(self, component: Component) -> tuple[Component, ...]:
        components = self.chain_components()
        index = self.component_index()
        target_index = index[component[0]]
        parent_indexes = {index[source] for source, target in self.directed_edges if index[target] == target_index}
        ordered_components = self.topological_components() if self.is_chain_graph() else components
        return tuple(comp for comp in ordered_components if index[comp[0]] in parent_indexes)

    def family_scope(self, component: Component) -> tuple[str, ...]:
        scope = set(component)
        for parent in self.parent_components(component):
            scope.update(parent)
        return tuple(sorted(scope))

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "nodes": [
                {"name": node, "description": self.node_descriptions.get(node, "")}
                for node in self.nodes()
            ],
            "chain_components": [list(component) for component in self.chain_components()],
            "directed_edges": [[source, target] for source, target in sorted(self.directed_edges)],
            "undirected_edges": [sorted(edge) for edge in sorted(self.undirected_edges, key=lambda item: tuple(sorted(item)))],
            "is_chain_graph": self.is_chain_graph(),
        }
