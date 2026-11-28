from __future__ import annotations

from dataclasses import dataclass, field
import re


_RESERVED_FORMULA_TOKENS = {
    "and",
    "or",
    "not",
    "xor",
    "nand",
    "top",
    "true",
    "false",
}


def _unique_preserving_order(items: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return tuple(ordered)


def format_probability(value: float) -> str:
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    if "." not in text:
        return f"{text}.0"
    return text


@dataclass(frozen=True)
class PropositionSpec:
    name: str
    description: str = ""


@dataclass(frozen=True)
class FormulaSpec:
    text: str

    def atoms(self) -> tuple[str, ...]:
        raw_tokens = re.findall(r"[A-Za-z][A-Za-z0-9_]*", self.text)
        atoms = [token for token in raw_tokens if token.lower() not in _RESERVED_FORMULA_TOKENS]
        return _unique_preserving_order(atoms)


@dataclass(frozen=True)
class LCNSentence:
    label: str
    lower: float
    phi: FormulaSpec
    upper: float
    given: FormulaSpec | None = None
    description: str = ""
    role: str = "generic"
    # Whether the atoms of phi are mutually dependent (the LCN "tau" flag).
    # None means "not stated": this repository then treats a multi-atom phi as
    # dependent (undirected structure), and to_lcn_line writes it explicitly
    # as "; True" so that every downstream parser reads the same structure.
    tau: bool | None = None

    def __post_init__(self) -> None:
        if not (0.0 <= self.lower <= self.upper <= 1.0):
            raise ValueError(f"Invalid probability interval for {self.label}: [{self.lower}, {self.upper}]")

    def atoms(self) -> tuple[str, ...]:
        atoms = list(self.phi.atoms())
        if self.given is not None:
            atoms.extend(self.given.atoms())
        return _unique_preserving_order(atoms)

    def to_lcn_line(self) -> str:
        lower = format_probability(self.lower)
        upper = format_probability(self.upper)
        if self.given is None:
            body = self.phi.text
        else:
            body = f"{self.phi.text} | {self.given.text}"
        line = f"{self.label}: {lower} <= P({body}) <= {upper}"
        if self.effective_tau():
            line += " ; True"
        elif self.tau is False and len(self.phi.atoms()) > 1:
            line += " ; False"
        return line

    def effective_tau(self) -> bool:
        """tau as this repository interprets it: explicit if stated, else
        True exactly when phi has several atoms."""
        if self.tau is not None:
            return bool(self.tau) and len(self.phi.atoms()) > 1
        return len(self.phi.atoms()) > 1


@dataclass
class NarrativeSpec:
    title: str = ""
    summary: str = ""
    benchmark_family: str = ""
    atom_descriptions: dict[str, str] = field(default_factory=dict)
