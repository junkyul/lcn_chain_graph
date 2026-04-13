from __future__ import annotations

from collections import Counter
import importlib
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path
import re
import sys
from typing import Callable, Mapping, cast

from lcn_chain_graph.decomposition import LCNDecomposition
from lcn_chain_graph.inference_skeleton import InferenceSkeleton, InferenceSkeletonBuilder
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.models import LCNSentence


_EXECUTION_STATUSES = {"executed", "failed", "skipped", "unavailable"}
_FORMULA_TOKEN_PATTERN = re.compile(r"\(|\)|[A-Za-z][A-Za-z0-9_]*")
_FORMULA_RESERVED_TOKENS = {"and", "false", "nand", "not", "or", "top", "true", "xor"}


class MissingOptionalDependencyError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExecutionSubproblem:
    identifier: str
    child_component: tuple[str, ...]
    parent_components: tuple[tuple[str, ...], ...]
    scope: tuple[str, ...]
    sentence_labels: tuple[str, ...]
    sentences: tuple[LCNSentence, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "identifier": self.identifier,
            "child_component": list(self.child_component),
            "parent_components": [list(component) for component in self.parent_components],
            "scope": list(self.scope),
            "sentence_labels": list(self.sentence_labels),
        }


@dataclass(frozen=True)
class ExecutionHookResult:
    status: str
    diagnostics: tuple[str, ...] = ()
    payload: dict[str, object] = field(default_factory=dict)
    sentence_results: tuple[dict[str, object], ...] = ()

    def __post_init__(self) -> None:
        if self.status not in _EXECUTION_STATUSES:
            raise ValueError(f"Unsupported execution status: {self.status}")

    def to_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "diagnostics": list(self.diagnostics),
            "payload": dict(self.payload),
            "sentence_results": [dict(result) for result in self.sentence_results],
        }


@dataclass(frozen=True)
class SubproblemExecutionResult:
    identifier: str
    child_component: tuple[str, ...]
    parent_components: tuple[tuple[str, ...], ...]
    scope: tuple[str, ...]
    sentence_labels: tuple[str, ...]
    status: str
    diagnostics: tuple[str, ...]
    payload: dict[str, object] = field(default_factory=dict)
    sentence_results: tuple[dict[str, object], ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "identifier": self.identifier,
            "child_component": list(self.child_component),
            "parent_components": [list(component) for component in self.parent_components],
            "scope": list(self.scope),
            "sentence_labels": list(self.sentence_labels),
            "status": self.status,
            "diagnostics": list(self.diagnostics),
            "payload": dict(self.payload),
            "sentence_results": [dict(result) for result in self.sentence_results],
        }


@dataclass(frozen=True)
class ExperimentalExecutionSummary:
    lcn_name: str
    benchmark_family: str
    hook_name: str
    execution_order: tuple[str, ...]
    subproblem_results: tuple[SubproblemExecutionResult, ...]

    def to_dict(self) -> dict[str, object]:
        status_counts = Counter(result.status for result in self.subproblem_results)
        return {
            "experimental": True,
            "lcn_name": self.lcn_name,
            "benchmark_family": self.benchmark_family,
            "hook_name": self.hook_name,
            "execution_order": list(self.execution_order),
            "summary": {
                "num_subproblems": len(self.subproblem_results),
                "status_counts": {status: status_counts[status] for status in sorted(status_counts)},
            },
            "subproblem_results": [result.to_dict() for result in self.subproblem_results],
        }


ExecutionHook = Callable[[ExecutionSubproblem], ExecutionHookResult]


def _normalize_execution_hook_result(result: object) -> ExecutionHookResult:
    if isinstance(result, ExecutionHookResult):
        return result
    if not isinstance(result, dict):
        raise ValueError("Execution hooks must return an ExecutionHookResult or a dict.")

    status = result.get("status", "executed")
    if not isinstance(status, str):
        raise ValueError("Execution hook result field 'status' must be a string.")

    raw_diagnostics = result.get("diagnostics", ())
    diagnostics: tuple[str, ...]
    if isinstance(raw_diagnostics, str):
        diagnostics = (raw_diagnostics,)
    elif isinstance(raw_diagnostics, (list, tuple)):
        diagnostics = tuple(str(item) for item in raw_diagnostics)
    else:
        raise ValueError("Execution hook result field 'diagnostics' must be a string, list, or tuple.")

    raw_payload = result.get("payload", {})
    if not isinstance(raw_payload, dict):
        raise ValueError("Execution hook result field 'payload' must be a dict.")

    raw_sentence_results = result.get("sentence_results", ())
    if not isinstance(raw_sentence_results, (list, tuple)):
        raise ValueError("Execution hook result field 'sentence_results' must be a list or tuple.")

    sentence_results: list[dict[str, object]] = []
    for item in raw_sentence_results:
        if not isinstance(item, dict):
            raise ValueError("Each execution hook sentence result must be a dict.")
        sentence_results.append(dict(item))

    return ExecutionHookResult(
        status=status,
        diagnostics=diagnostics,
        payload=dict(raw_payload),
        sentence_results=tuple(sentence_results),
    )


def _load_python_callable(callable_path: str) -> Callable[..., object]:
    module_name, separator, attribute_path = callable_path.partition(":")
    if separator == "" or not module_name or not attribute_path:
        raise ValueError("Python-callable execution hooks must use the format 'module.submodule:callable_name'.")

    try:
        target: object = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        cwd = str(Path.cwd())
        if cwd not in sys.path:
            sys.path.insert(0, cwd)
            try:
                target = importlib.import_module(module_name)
            except ModuleNotFoundError as retry_exc:
                raise ValueError(f"Could not import execution hook module '{module_name}'.") from retry_exc
        else:
            raise ValueError(f"Could not import execution hook module '{module_name}'.") from exc

    for attribute in attribute_path.split("."):
        if not hasattr(target, attribute):
            raise ValueError(
                f"Execution hook callable '{callable_path}' does not define attribute '{attribute}'."
            )
        target = getattr(target, attribute)

    if not callable(target):
        raise ValueError(f"Execution hook target '{callable_path}' is not callable.")
    return cast(Callable[..., object], target)


def _tokenize_formula(formula_text: str) -> tuple[str, ...]:
    tokens = tuple(_FORMULA_TOKEN_PATTERN.findall(formula_text))
    if not tokens:
        raise ValueError("Formula text must contain at least one token.")
    compact = re.sub(r"\s+", "", formula_text)
    if "".join(tokens) != compact:
        raise ValueError(f"Unsupported formula syntax: {formula_text}")
    return tokens


class _FormulaEvaluator:
    def __init__(self, tokens: tuple[str, ...], assignment: dict[str, bool]):
        self._tokens = tokens
        self._assignment = assignment
        self._index = 0

    def parse(self) -> bool:
        value = self._parse_or()
        if self._index != len(self._tokens):
            raise ValueError(f"Unexpected trailing token '{self._tokens[self._index]}'")
        return value

    def _parse_or(self) -> bool:
        value = self._parse_and()
        while self._match_keyword("or"):
            next_value = self._parse_and()
            value = value or next_value
        return value

    def _parse_and(self) -> bool:
        value = self._parse_not()
        while self._match_keyword("and"):
            next_value = self._parse_not()
            value = value and next_value
        return value

    def _parse_not(self) -> bool:
        if self._match_keyword("not"):
            return not self._parse_not()
        return self._parse_primary()

    def _parse_primary(self) -> bool:
        if self._match("("):
            value = self._parse_or()
            self._expect(")")
            return value
        token = self._consume()
        lowered = token.lower()
        if lowered in {"true", "top"}:
            return True
        if lowered == "false":
            return False
        if lowered in _FORMULA_RESERVED_TOKENS:
            raise ValueError(f"Unsupported formula token '{token}'")
        if token not in self._assignment:
            raise ValueError(f"Missing assignment for atom '{token}'")
        return self._assignment[token]

    def _match(self, token: str) -> bool:
        if self._index < len(self._tokens) and self._tokens[self._index] == token:
            self._index += 1
            return True
        return False

    def _match_keyword(self, keyword: str) -> bool:
        if self._index < len(self._tokens) and self._tokens[self._index].lower() == keyword:
            self._index += 1
            return True
        return False

    def _expect(self, token: str) -> None:
        if not self._match(token):
            raise ValueError(f"Expected token '{token}'")

    def _consume(self) -> str:
        if self._index >= len(self._tokens):
            raise ValueError("Unexpected end of formula")
        token = self._tokens[self._index]
        self._index += 1
        return token


def _evaluate_formula(formula_text: str, assignment: dict[str, bool]) -> bool:
    return _FormulaEvaluator(_tokenize_formula(formula_text), assignment).parse()


def _build_sentence_truth_result(
    sentence: LCNSentence,
    assignments: tuple[dict[str, bool], ...],
) -> dict[str, object]:
    phi_true_count = sum(1 for assignment in assignments if _evaluate_formula(sentence.phi.text, assignment))
    payload: dict[str, object] = {
        "label": sentence.label,
        "role": sentence.role,
        "phi": sentence.phi.text,
        "interval": {"lower": sentence.lower, "upper": sentence.upper},
        "scope_assignment_count": len(assignments),
        "phi_true_count": phi_true_count,
        "phi_satisfaction_fraction": round(phi_true_count / len(assignments), 6),
    }
    if sentence.given is not None:
        given_true_count = sum(1 for assignment in assignments if _evaluate_formula(sentence.given.text, assignment))
        joint_true_count = sum(
            1
            for assignment in assignments
            if _evaluate_formula(sentence.given.text, assignment)
            and _evaluate_formula(sentence.phi.text, assignment)
        )
        payload.update(
            {
                "given": sentence.given.text,
                "given_true_count": given_true_count,
                "joint_true_count": joint_true_count,
                "conditional_satisfaction_fraction": (
                    round(joint_true_count / given_true_count, 6) if given_true_count else None
                ),
            }
        )
    return payload


def build_dry_run_execution_hook() -> ExecutionHook:
    def _hook(subproblem: ExecutionSubproblem) -> ExecutionHookResult:
        return ExecutionHookResult(
            status="executed",
            diagnostics=(
                "Experimental dry-run only; this subproblem was assembled from the structural plan without numeric execution.",
            ),
            payload={
                "scope_size": len(subproblem.scope),
                "sentence_count": len(subproblem.sentences),
            },
        )

    return _hook


def build_truth_table_execution_hook(*, max_scope_size: int = 10) -> ExecutionHook:
    if max_scope_size < 1:
        raise ValueError("max_scope_size must be at least 1")

    def _hook(subproblem: ExecutionSubproblem) -> ExecutionHookResult:
        if len(subproblem.scope) > max_scope_size:
            return ExecutionHookResult(
                status="skipped",
                diagnostics=(
                    f"Skipped truth-table execution because scope size {len(subproblem.scope)} exceeds max_scope_size={max_scope_size}.",
                ),
                payload={
                    "scope_size": len(subproblem.scope),
                    "sentence_count": len(subproblem.sentences),
                },
            )

        assignments = tuple(
            dict(zip(subproblem.scope, values))
            for values in product((False, True), repeat=len(subproblem.scope))
        )
        sentence_results = tuple(
            _build_sentence_truth_result(sentence, assignments) for sentence in subproblem.sentences
        )
        return ExecutionHookResult(
            status="executed",
            diagnostics=(
                "Experimental truth-table enumeration only; satisfaction fractions summarize Boolean formula coverage over the local scope and are not credal inference results.",
            ),
            payload={
                "scope_size": len(subproblem.scope),
                "scope_assignment_count": len(assignments),
                "sentence_count": len(subproblem.sentences),
            },
            sentence_results=sentence_results,
        )

    return _hook


def build_python_callable_execution_hook(
    callable_path: str,
    *,
    hook_parameters: Mapping[str, object] | None = None,
) -> ExecutionHook:
    imported_callable = _load_python_callable(callable_path)
    resolved_parameters = dict(hook_parameters or {})

    def _hook(subproblem: ExecutionSubproblem) -> ExecutionHookResult:
        try:
            result = imported_callable(subproblem, **resolved_parameters)
        except ModuleNotFoundError as exc:
            missing_name = exc.name or "unknown module"
            raise MissingOptionalDependencyError(
                f"Python-callable execution hook '{callable_path}' requires optional dependency '{missing_name}'."
            ) from exc
        return _normalize_execution_hook_result(result)

    return _hook


def list_experimental_execution_hooks() -> tuple[str, ...]:
    return ("dry-run", "truth-table", "python-callable")


def get_experimental_execution_hook(
    hook_name: str,
    *,
    max_scope_size: int = 10,
    callable_path: str | None = None,
    hook_parameters: Mapping[str, object] | None = None,
) -> ExecutionHook:
    if hook_name == "dry-run":
        return build_dry_run_execution_hook()
    if hook_name == "truth-table":
        return build_truth_table_execution_hook(max_scope_size=max_scope_size)
    if hook_name == "python-callable":
        if callable_path is None:
            raise ValueError("The 'python-callable' execution hook requires --callable-path.")
        return build_python_callable_execution_hook(callable_path, hook_parameters=hook_parameters)
    raise ValueError(f"Unknown experimental execution hook '{hook_name}'")


@dataclass
class ExperimentalExecutionRunner:
    lcn: LCNModel
    decomposition: LCNDecomposition
    skeleton: InferenceSkeleton

    @classmethod
    def from_lcn(cls, lcn: LCNModel) -> "ExperimentalExecutionRunner":
        decomposition = LCNDecomposition.from_lcn(lcn)
        return cls.from_decomposition(decomposition)

    @classmethod
    def from_decomposition(cls, decomposition: LCNDecomposition) -> "ExperimentalExecutionRunner":
        skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)
        return cls(lcn=decomposition.lcn, decomposition=decomposition, skeleton=skeleton)

    def assemble_subproblems(self) -> tuple[ExecutionSubproblem, ...]:
        sentence_lookup = {sentence.label: sentence for sentence in self.lcn.sentences}
        subproblems: list[ExecutionSubproblem] = []
        for family, structural_subproblem in zip(self.decomposition.families, self.skeleton.subproblems):
            sentences = tuple(sentence_lookup[label] for label in family.sentence_labels)
            subproblems.append(
                ExecutionSubproblem(
                    identifier=structural_subproblem.identifier,
                    child_component=family.child_component,
                    parent_components=family.parent_components,
                    scope=family.scope,
                    sentence_labels=family.sentence_labels,
                    sentences=sentences,
                )
            )
        return tuple(subproblems)

    def run(
        self,
        *,
        hook: ExecutionHook | None = None,
        hook_name: str = "dry-run",
    ) -> ExperimentalExecutionSummary:
        resolved_hook = build_dry_run_execution_hook() if hook is None else hook
        results: list[SubproblemExecutionResult] = []
        for subproblem in self.assemble_subproblems():
            try:
                hook_result = resolved_hook(subproblem)
            except MissingOptionalDependencyError as exc:
                hook_result = ExecutionHookResult(status="unavailable", diagnostics=(str(exc),))
            except (RuntimeError, ValueError) as exc:
                hook_result = ExecutionHookResult(
                    status="failed",
                    diagnostics=(f"{exc.__class__.__name__}: {exc}",),
                )

            results.append(
                SubproblemExecutionResult(
                    identifier=subproblem.identifier,
                    child_component=subproblem.child_component,
                    parent_components=subproblem.parent_components,
                    scope=subproblem.scope,
                    sentence_labels=subproblem.sentence_labels,
                    status=hook_result.status,
                    diagnostics=hook_result.diagnostics,
                    payload=hook_result.payload,
                    sentence_results=hook_result.sentence_results,
                )
            )

        benchmark_family = self.lcn.narrative.benchmark_family if self.lcn.narrative is not None else ""
        return ExperimentalExecutionSummary(
            lcn_name=self.lcn.name,
            benchmark_family=benchmark_family,
            hook_name=hook_name,
            execution_order=self.skeleton.execution_order,
            subproblem_results=tuple(results),
        )


__all__ = [
    "ExecutionHookResult",
    "ExecutionSubproblem",
    "ExperimentalExecutionRunner",
    "ExperimentalExecutionSummary",
    "MissingOptionalDependencyError",
    "build_dry_run_execution_hook",
    "build_python_callable_execution_hook",
    "build_truth_table_execution_hook",
    "get_experimental_execution_hook",
    "list_experimental_execution_hooks",
]