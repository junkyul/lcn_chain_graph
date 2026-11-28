from __future__ import annotations

from collections import defaultdict, deque
from itertools import combinations
import re


MISMATCH = False

_LINE_PATTERN = re.compile(
    r"^\s*(?P<label>[A-Za-z][A-Za-z0-9_]*)\s*:\s*"
    r"(?P<lower>[0-9]*\.?[0-9]+)\s*<=\s*P\((?P<body>.+)\)\s*<=\s*"
    r"(?P<upper>[0-9]*\.?[0-9]+)\s*(?:;\s*(?:True|False)\s*)?$"
)
_TOKEN_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_RESERVED = {"and", "or", "not", "xor", "nand", "nor", "true", "false"}


def _atoms(text: str) -> tuple[str, ...]:
    ordered: list[str] = []
    seen: set[str] = set()
    for token in _TOKEN_PATTERN.findall(text):
        lowered = token.lower()
        if lowered in _RESERVED or token in seen:
            continue
        seen.add(token)
        ordered.append(token)
    return tuple(ordered)


class _Formula:
    def __init__(self, text: str):
        self.input_formula = text
        atom_names = _atoms(text)
        self.atoms = {f"V{index}": atom for index, atom in enumerate(atom_names, start=1)}
        self.label = atom_names[0] if len(atom_names) == 1 else text

    def is_atomic(self) -> bool:
        return len(self.atoms) == 1 and self.input_formula == next(iter(self.atoms.values()))


class _Sentence:
    def __init__(self, label: str, phi: str, psi: str | None):
        self.label = label
        self.phi = phi
        self.psi = psi
        self.type = 2 if psi is not None else 1
        self.phi_formula = _Formula(phi)
        self.psi_formula = _Formula(psi) if psi is not None else None

    def get_atoms(self) -> dict[str, str]:
        atom_names = list(self.phi_formula.atoms.values())
        if self.psi_formula is not None:
            atom_names.extend(self.psi_formula.atoms.values())
        return {atom: atom for atom in atom_names}


class _MixedGraph:
    def __init__(self):
        self.nodes: set[str] = set()
        self.directed_edges: set[tuple[str, str]] = set()
        self.undirected_edges: set[frozenset[str]] = set()

    def add_node(self, node: str, **_: object) -> None:
        self.nodes.add(node)

    def add_directed_edge(self, source: str, target: str, **_: object) -> None:
        self.nodes.add(source)
        self.nodes.add(target)
        self.directed_edges.add((source, target))

    def add_undirected_edge(self, left: str, right: str, **_: object) -> None:
        self.nodes.add(left)
        self.nodes.add(right)
        self.undirected_edges.add(frozenset((left, right)))

    def has_directed_edge(self, source: str, target: str) -> bool:
        return (source, target) in self.directed_edges

    def has_undirected_edge(self, left: str, right: str) -> bool:
        return frozenset((left, right)) in self.undirected_edges

    def remove_directed_edge(self, source: str, target: str) -> None:
        self.directed_edges.remove((source, target))

    def get_nodes(self) -> list[str]:
        return sorted(self.nodes)


class _SimplifiedGraph:
    def __init__(self, nodes: list[str], directed_edges: set[tuple[str, str]]):
        self._nodes = sorted(nodes)
        self._incoming: dict[str, set[str]] = defaultdict(set)
        for source, target in directed_edges:
            self._incoming[target].add(source)

    def get_nodes(self) -> list[str]:
        return list(self._nodes)

    def predecessors(self, node: str):
        return iter(sorted(self._incoming.get(node, set())))


class LCN:
    def __init__(self):
        self.atoms: dict[str, str] = {}
        self.sentences: dict[str, _Sentence] = {}
        self.structure_graph: _MixedGraph | None = None
        self.simplified_structure_graph: _SimplifiedGraph | None = None
        self.families: list[dict[str, object]] = []

    def add_sentences(self, sentences: list[_Sentence]) -> None:
        for sentence in sentences:
            self.sentences[sentence.label] = sentence
            for atom in sentence.get_atoms():
                self.atoms.setdefault(atom, atom)

    def from_lcn(self, file_name: str, lmc: bool = True):
        del lmc
        sentences: list[_Sentence] = []
        with open(file_name, "r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                match = _LINE_PATTERN.match(line)
                if match is None:
                    raise ValueError(f"Malformed LCN line: {line}")
                body = match.group("body").strip()
                if "|" in body:
                    phi, psi = (part.strip() for part in body.split("|", maxsplit=1))
                else:
                    phi = body
                    psi = None
                sentences.append(_Sentence(match.group("label"), phi, psi))
        self.add_sentences(sentences)
        return True

    def build_structure_graph(self) -> _MixedGraph:
        graph = _MixedGraph()
        for atom in sorted(self.atoms):
            graph.add_node(atom)

        for sentence in self.sentences.values():
            phi_atoms = list(sentence.phi_formula.atoms.values())
            for left, right in combinations(phi_atoms, 2):
                graph.add_undirected_edge(left, right)
            if sentence.psi_formula is not None:
                for source in sentence.psi_formula.atoms.values():
                    for target in sentence.phi_formula.atoms.values():
                        if source != target:
                            graph.add_directed_edge(source, target)

        replacements: list[tuple[str, str]] = []
        for left, right in combinations(graph.get_nodes(), 2):
            if graph.has_directed_edge(left, right) and graph.has_directed_edge(right, left):
                replacements.append((left, right))
        for left, right in replacements:
            graph.remove_directed_edge(left, right)
            graph.remove_directed_edge(right, left)
            graph.add_undirected_edge(left, right)

        if MISMATCH and graph.directed_edges:
            graph.directed_edges.remove(sorted(graph.directed_edges)[0])

        self.structure_graph = graph
        return graph

    def simplify_structure_graph(self) -> _SimplifiedGraph:
        if self.structure_graph is None:
            self.build_structure_graph()

        assert self.structure_graph is not None
        adjacency: dict[str, set[str]] = {node: set() for node in self.structure_graph.get_nodes()}
        for edge in self.structure_graph.undirected_edges:
            left, right = tuple(sorted(edge))
            adjacency[left].add(right)
            adjacency[right].add(left)

        remaining = set(self.structure_graph.get_nodes())
        components: list[list[str]] = []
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
            components.append(sorted(component))

        meta_lookup: dict[str, str] = {}
        simplified_nodes: set[str] = set()
        for component in components:
            meta_node = "-".join(component) if len(component) > 1 else component[0]
            simplified_nodes.add(meta_node)
            for atom in component:
                meta_lookup[atom] = meta_node

        simplified_edges: set[tuple[str, str]] = set()
        for source, target in self.structure_graph.directed_edges:
            mapped_source = meta_lookup[source]
            mapped_target = meta_lookup[target]
            if mapped_source != mapped_target:
                simplified_edges.add((mapped_source, mapped_target))

        self.simplified_structure_graph = _SimplifiedGraph(sorted(simplified_nodes), simplified_edges)
        return self.simplified_structure_graph

    def is_chain_graph(self) -> bool:
        if self.simplified_structure_graph is None:
            self.simplify_structure_graph()

        assert self.simplified_structure_graph is not None
        nodes = self.simplified_structure_graph.get_nodes()
        indegree: dict[str, int] = {node: 0 for node in nodes}
        adjacency: dict[str, set[str]] = {node: set() for node in nodes}
        for node in nodes:
            for parent in self.simplified_structure_graph.predecessors(node):
                adjacency[parent].add(node)
                indegree[node] += 1

        queue = deque(sorted(node for node in nodes if indegree[node] == 0))
        visited = 0
        while queue:
            current = queue.popleft()
            visited += 1
            for neighbor in sorted(adjacency[current]):
                indegree[neighbor] -= 1
                if indegree[neighbor] == 0:
                    queue.append(neighbor)
        return visited == len(nodes)

    def process_chain_graph(self) -> list[dict[str, object]]:
        if self.simplified_structure_graph is None:
            self.simplify_structure_graph()

        assert self.simplified_structure_graph is not None
        self.families = []
        for child in self.simplified_structure_graph.get_nodes():
            parents = list(self.simplified_structure_graph.predecessors(child))
            scope = child.split("-")
            for parent in parents:
                scope.extend(parent.split("-"))
            scope_set = set(scope)
            sentences = [
                label
                for label, sentence in self.sentences.items()
                if set(sentence.get_atoms()).issubset(scope_set)
            ]
            self.families.append(
                {
                    "child": child,
                    "parents": parents,
                    "sentences": sentences,
                }
            )
        return self.families