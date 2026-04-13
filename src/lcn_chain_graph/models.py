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
        return f"{self.label}: {lower} <= P({body}) <= {upper}"


@dataclass
class NarrativeSpec:
    title: str = ""
    summary: str = ""
    benchmark_family: str = ""
    atom_descriptions: dict[str, str] = field(default_factory=dict)
