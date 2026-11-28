from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
import re

from lcn_chain_graph.chain_graph import ChainGraph
from lcn_chain_graph.models import FormulaSpec, LCNSentence, NarrativeSpec, PropositionSpec


_LINE_PATTERN = re.compile(
    r"^\s*(?P<label>[A-Za-z][A-Za-z0-9_]*)\s*:\s*"
    r"(?P<lower>[0-9]*\.?[0-9]+)\s*<=\s*P\((?P<body>.+)\)\s*<=\s*"
    r"(?P<upper>[0-9]*\.?[0-9]+)\s*(?:;\s*(?P<tau>True|False)\s*)?$"
)

_TITLE_PREFIX = "title:"
_SUMMARY_PREFIX = "summary:"
_BENCHMARK_FAMILY_PREFIX = "benchmark family:"


@dataclass
class LCNModel:
    name: str = ""
    narrative: NarrativeSpec | None = None
    atoms: dict[str, PropositionSpec] = field(default_factory=dict)
    sentences: list[LCNSentence] = field(default_factory=list)

    def add_atom(self, name: str, description: str = "") -> None:
        if name not in self.atoms:
            self.atoms[name] = PropositionSpec(name=name, description=description)
        elif description and not self.atoms[name].description:
            self.atoms[name] = PropositionSpec(name=name, description=description)

    def add_sentence(self, sentence: LCNSentence) -> None:
        labels = {existing.label for existing in self.sentences}
        if sentence.label in labels:
            raise ValueError(f"Duplicate sentence label: {sentence.label}")
        for atom in sentence.atoms():
            description = ""
            if self.narrative is not None:
                description = self.narrative.atom_descriptions.get(atom, "")
            self.add_atom(atom, description=description)
        self.sentences.append(sentence)

    def to_lcn_text(self, include_comments: bool = True) -> str:
        lines: list[str] = []
        if include_comments and self.narrative is not None:
            if self.narrative.title:
                lines.append(f"# Title: {self.narrative.title}")
            if self.narrative.summary:
                lines.append(f"# Summary: {self.narrative.summary}")
            if self.narrative.benchmark_family:
                lines.append(f"# Benchmark Family: {self.narrative.benchmark_family}")
            for atom in sorted(self.narrative.atom_descriptions):
                description = self.narrative.atom_descriptions[atom]
                if description:
                    lines.append(f"# {atom}: {description}")
            if lines:
                lines.append("")
        lines.extend(sentence.to_lcn_line() for sentence in self.sentences)
        return "\n".join(lines).rstrip() + "\n"

    def derive_structure(self) -> ChainGraph:
        graph = ChainGraph(name=f"{self.name or 'lcn'}_structure")
        for atom, proposition in self.atoms.items():
            graph.add_node(atom, description=proposition.description)

        proposed_directed: set[tuple[str, str]] = set()
        for sentence in self.sentences:
            phi_atoms = sentence.phi.atoms()
            if sentence.effective_tau():
                for left, right in combinations(sorted(phi_atoms), 2):
                    graph.add_undirected_edge(left, right)
            if sentence.given is not None:
                for source in sentence.given.atoms():
                    for target in phi_atoms:
                        if source != target:
                            proposed_directed.add((source, target))

        for source, target in sorted(proposed_directed):
            if (target, source) in proposed_directed:
                graph.add_undirected_edge(source, target)
                continue
            graph.add_directed_edge(source, target)

        return graph

    @classmethod
    def from_text(cls, text: str, *, name: str = "parsed_lcn") -> "LCNModel":
        title = ""
        summary = ""
        benchmark_family = ""
        atom_descriptions: dict[str, str] = {}
        sentences: list[LCNSentence] = []

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("#"):
                comment = line[1:].strip()
                lowered = comment.lower()
                if lowered.startswith(_TITLE_PREFIX):
                    title = comment[len(_TITLE_PREFIX):].strip()
                elif lowered.startswith(_SUMMARY_PREFIX):
                    summary = comment[len(_SUMMARY_PREFIX):].strip()
                elif lowered.startswith(_BENCHMARK_FAMILY_PREFIX):
                    benchmark_family = comment[len(_BENCHMARK_FAMILY_PREFIX):].strip()
                else:
                    atom, separator, description = comment.partition(":")
                    if separator and atom.strip() and description.strip():
                        atom_descriptions[atom.strip()] = description.strip()
                continue
            match = _LINE_PATTERN.match(line)
            if match is None:
                raise ValueError(f"Could not parse LCN sentence: {line}")

            body = match.group("body").strip()
            if "|" in body:
                phi_text, given_text = (part.strip() for part in body.split("|", maxsplit=1))
                given = FormulaSpec(given_text)
            else:
                phi_text = body
                given = None

            sentences.append(
                LCNSentence(
                    label=match.group("label"),
                    lower=float(match.group("lower")),
                    phi=FormulaSpec(phi_text),
                    upper=float(match.group("upper")),
                    given=given,
                    tau=(None if match.group("tau") is None
                         else match.group("tau") == "True"),
                )
            )

        narrative = None
        if title or summary or benchmark_family or atom_descriptions:
            narrative = NarrativeSpec(
                title=title,
                summary=summary,
                benchmark_family=benchmark_family,
                atom_descriptions=atom_descriptions,
            )

        model = cls(name=name, narrative=narrative)
        for sentence in sentences:
            model.add_sentence(sentence)
        return model
