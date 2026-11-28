from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations, product
import csv
import json
import math
import os
from pathlib import Path
import shlex
import subprocess
from typing import Any, Iterable, Sequence

from lcn_chain_graph.chain_graph import ChainGraph
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.models import FormulaSpec, LCNSentence, NarrativeSpec


ISSUE_ATOM = "issue_judicial_power"
ISSUE_DESCRIPTION = "The Supreme Court case falls in the judicial power issue area."
ISSUE_PRIOR = 133.0 / 893.0
SMOKE_TEST_JUSTICE_CODES = ("WHRehnquist", "AMKennedy", "CThomas")
HITON_PARAMETER_SOURCE = "hiton"
XMRF_PARAMETER_SOURCE = "xmrf"
DEFAULT_SINGLE_SOURCE_CREDAL_SCALE = 1.25
JUDICIAL_POWER_ISSUE_ID = 9
EXPECTED_SUPREME_COURT_CASE_COUNT = 893
PUBLISHED_FOCUS_ISSUE_COUNTS = {
    1: 231,
    2: 161,
    8: 145,
    9: 133,
}
FOCUS_ISSUE_LABELS = {
    1: "criminal_procedure",
    2: "civil_rights",
    8: "economic_activity",
    9: "judicial_power",
}
DEFAULT_XMRF_BOOTSTRAP_COUNT = 500
DEFAULT_XMRF_EBIC_GAMMA = 0.5
_XMRF_SOURCE_ALIASES = {
    "bnlearn": HITON_PARAMETER_SOURCE,
    "bnlearn_hiton": HITON_PARAMETER_SOURCE,
    "hiton": HITON_PARAMETER_SOURCE,
    "xmrf": XMRF_PARAMETER_SOURCE,
    "xmrf_style": XMRF_PARAMETER_SOURCE,
    "paper_xmrf": XMRF_PARAMETER_SOURCE,
}
DUAL_SOURCE_PARAMETER_SOURCES = (HITON_PARAMETER_SOURCE, XMRF_PARAMETER_SOURCE)


@dataclass(frozen=True)
class SupremeCourtJustice:
    code: str
    atom: str
    label: str
    description: str
    y_index: int


SUPREME_COURT_JUSTICES: tuple[SupremeCourtJustice, ...] = (
    SupremeCourtJustice(
        code="WHRehnquist",
        atom="lib_rehnquist",
        label="William Rehnquist",
        description="Chief Justice William Rehnquist casts a liberal vote.",
        y_index=1,
    ),
    SupremeCourtJustice(
        code="JPStevens",
        atom="lib_stevens",
        label="John Paul Stevens",
        description="Justice John Paul Stevens casts a liberal vote.",
        y_index=2,
    ),
    SupremeCourtJustice(
        code="SDOConnor",
        atom="lib_oconnor",
        label="Sandra Day O'Connor",
        description="Justice Sandra Day O'Connor casts a liberal vote.",
        y_index=3,
    ),
    SupremeCourtJustice(
        code="AScalia",
        atom="lib_scalia",
        label="Antonin Scalia",
        description="Justice Antonin Scalia casts a liberal vote.",
        y_index=4,
    ),
    SupremeCourtJustice(
        code="AMKennedy",
        atom="lib_kennedy",
        label="Anthony Kennedy",
        description="Justice Anthony Kennedy casts a liberal vote.",
        y_index=5,
    ),
    SupremeCourtJustice(
        code="DHSouter",
        atom="lib_souter",
        label="David Souter",
        description="Justice David Souter casts a liberal vote.",
        y_index=6,
    ),
    SupremeCourtJustice(
        code="CThomas",
        atom="lib_thomas",
        label="Clarence Thomas",
        description="Justice Clarence Thomas casts a liberal vote.",
        y_index=7,
    ),
    SupremeCourtJustice(
        code="RBGinsburg",
        atom="lib_ginsburg",
        label="Ruth Bader Ginsburg",
        description="Justice Ruth Bader Ginsburg casts a liberal vote.",
        y_index=8,
    ),
    SupremeCourtJustice(
        code="SGBreyer",
        atom="lib_breyer",
        label="Stephen Breyer",
        description="Justice Stephen Breyer casts a liberal vote.",
        y_index=9,
    ),
)


JUSTICE_BY_CODE = {justice.code: justice for justice in SUPREME_COURT_JUSTICES}
JUSTICE_BY_ATOM = {justice.atom: justice for justice in SUPREME_COURT_JUSTICES}


@dataclass(frozen=True)
class SupremeCourtJudicialPowerArtifacts:
    edges: tuple[tuple[str, str], ...]
    fit: dict[str, float]
    bootstrap: tuple[dict[str, float], ...]
    parameter_source: str = HITON_PARAMETER_SOURCE


def supreme_court_atom_descriptions() -> dict[str, str]:
    descriptions = {ISSUE_ATOM: ISSUE_DESCRIPTION}
    descriptions.update({justice.atom: justice.description for justice in SUPREME_COURT_JUSTICES})
    return descriptions


def resolve_supreme_court_justices(
    justice_codes: Iterable[str] | None = None,
) -> tuple[SupremeCourtJustice, ...]:
    if justice_codes is None:
        return SUPREME_COURT_JUSTICES

    seen: set[str] = set()
    selected: list[SupremeCourtJustice] = []
    for code in justice_codes:
        if code in seen:
            raise ValueError(f"Duplicate Supreme Court justice code: {code}")
        if code not in JUSTICE_BY_CODE:
            raise ValueError(f"Unknown Supreme Court justice code: {code}")
        seen.add(code)
        selected.append(JUSTICE_BY_CODE[code])
    return tuple(sorted(selected, key=lambda justice: justice.y_index))


def supreme_court_scope_codes(num_justices: int) -> tuple[str, ...]:
    """The justice codes of a k-justice scope: the three smoke-slice justices
    first, then the remaining ones in their data order (y_index), so that the
    scopes are nested (3 = the smoke slice, 9 = the full court)."""
    if not 3 <= num_justices <= len(SUPREME_COURT_JUSTICES):
        raise ValueError(f"num_justices must be in [3, {len(SUPREME_COURT_JUSTICES)}].")
    rest = [j.code for j in SUPREME_COURT_JUSTICES if j.code not in SMOKE_TEST_JUSTICE_CODES]
    return tuple(list(SMOKE_TEST_JUSTICE_CODES) + rest)[:num_justices]


def supreme_court_justice_atoms(justice_codes: Iterable[str] | None = None) -> tuple[str, ...]:
    return tuple(justice.atom for justice in resolve_supreme_court_justices(justice_codes))


def build_supreme_court_unanimous_formula(
    *,
    liberal: bool,
    justice_codes: Iterable[str] | None = None,
) -> str:
    atoms = supreme_court_justice_atoms(justice_codes)
    return _assignment_formula(atoms, liberal_count=len(atoms) if liberal else 0)


def build_supreme_court_exactly_k_formula(
    k: int,
    *,
    justice_codes: Iterable[str] | None = None,
) -> str:
    atoms = supreme_court_justice_atoms(justice_codes)
    if not 0 <= k <= len(atoms):
        raise ValueError(f"k must be between 0 and {len(atoms)}.")
    return _assignment_formula(atoms, liberal_count=k)


def resolve_supreme_court_data_dir(data_dir: str | Path | None = None) -> Path:
    if data_dir is not None:
        return Path(data_dir)

    env_value = os.environ.get("LCN_CHAIN_GRAPH_SUPREME_COURT_DATA_DIR")
    if env_value:
        return Path(env_value)

    return Path(__file__).resolve().parents[3] / "codes" / "Chain-master" / "Data"


def resolve_supreme_court_parameter_source(parameter_source: str | None = None) -> str:
    if parameter_source is None:
        return HITON_PARAMETER_SOURCE
    if not isinstance(parameter_source, str):
        raise ValueError("Supreme Court parameter_source must be a string.")

    normalized = parameter_source.strip().lower()
    try:
        return _XMRF_SOURCE_ALIASES[normalized]
    except KeyError as exc:
        allowed = ", ".join(sorted(_XMRF_SOURCE_ALIASES))
        raise ValueError(
            "Unknown Supreme Court parameter_source "
            f"{parameter_source!r}. Expected one of: {allowed}."
        ) from exc


def resolve_supreme_court_xmrf_artifact_dir(artifact_dir: str | Path | None = None) -> Path:
    if artifact_dir is not None:
        return Path(artifact_dir)

    env_value = os.environ.get("LCN_CHAIN_GRAPH_SUPREME_COURT_XMRF_ARTIFACT_DIR")
    if env_value:
        return Path(env_value)

    return Path(__file__).resolve().parents[2] / "artifacts" / "generated" / "supreme_court_sources" / "xmrf"


def resolve_supreme_court_verification_dir(verification_dir: str | Path | None = None) -> Path:
    if verification_dir is not None:
        return Path(verification_dir)

    env_value = os.environ.get("LCN_CHAIN_GRAPH_SUPREME_COURT_VERIFICATION_DIR")
    if env_value:
        return Path(env_value)

    return Path(__file__).resolve().parents[2] / "artifacts" / "generated" / "supreme_court_sources" / "verification"


def resolve_supreme_court_source_verification_snapshot_path(
    parameter_source: str | None = None,
    *,
    verification_dir: str | Path | None = None,
) -> Path:
    resolved_source = resolve_supreme_court_parameter_source(parameter_source)
    return resolve_supreme_court_verification_dir(verification_dir) / f"{resolved_source}_source_verification.json"


def build_supreme_court_source_gate_report(
    data_dir: str | Path | None = None,
    *,
    parameter_source: str | None = None,
    artifact_dir: str | Path | None = None,
    verification_dir: str | Path | None = None,
) -> dict[str, Any]:
    resolved_source = resolve_supreme_court_parameter_source(parameter_source)
    resolved_data_dir = resolve_supreme_court_data_dir(data_dir)
    resolved_artifact_dir = (
        resolve_supreme_court_xmrf_artifact_dir(artifact_dir)
        if resolved_source == XMRF_PARAMETER_SOURCE
        else None
    )
    snapshot_path = resolve_supreme_court_source_verification_snapshot_path(
        resolved_source,
        verification_dir=verification_dir,
    )
    expected_files = _supreme_court_source_artifact_paths(
        resolved_source,
        data_dir=resolved_data_dir,
        artifact_dir=resolved_artifact_dir,
    )
    dependency_paths = {
        "longdata": resolved_data_dir / "longdata.csv",
        **expected_files,
    }
    refresh_command = _build_supreme_court_source_verification_refresh_command(
        resolved_source,
        data_dir=resolved_data_dir,
        artifact_dir=resolved_artifact_dir,
        snapshot_path=snapshot_path,
    )
    report: dict[str, Any] = {
        "ready": False,
        "reason": "missing_snapshot",
        "parameter_source": resolved_source,
        "snapshot_path": str(snapshot_path),
        "refresh_command": refresh_command,
        "paths": {
            "data_dir": str(resolved_data_dir),
            "artifact_dir": None if resolved_artifact_dir is None else str(resolved_artifact_dir),
            "verification_dir": str(snapshot_path.parent),
        },
        "dependency_files": {
            name: {
                "path": str(path),
                "exists": path.exists(),
                "newer_than_snapshot": False,
            }
            for name, path in dependency_paths.items()
        },
        "missing_dependencies": sorted(
            name for name, path in dependency_paths.items() if not path.exists()
        ),
        "stale_dependencies": [],
        "snapshot_exists": snapshot_path.exists(),
    }

    if not snapshot_path.exists():
        return report

    snapshot_mtime = snapshot_path.stat().st_mtime
    for name, path in dependency_paths.items():
        report["dependency_files"][name]["newer_than_snapshot"] = (
            path.exists() and path.stat().st_mtime > snapshot_mtime
        )

    try:
        snapshot_payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        report["reason"] = "invalid_snapshot_json"
        report["error"] = str(exc)
        return report

    if not isinstance(snapshot_payload, dict):
        report["reason"] = "invalid_snapshot_payload"
        report["error"] = "Saved source verification snapshot must be a JSON object."
        return report

    snapshot_paths = snapshot_payload.get("paths")
    if not isinstance(snapshot_paths, dict):
        snapshot_paths = {}

    expected_artifact_dir = None if resolved_artifact_dir is None else str(resolved_artifact_dir)
    report["snapshot_valid"] = snapshot_payload.get("valid") is True
    report["snapshot_parameter_source_matches"] = (
        snapshot_payload.get("parameter_source") == resolved_source
    )
    report["snapshot_paths_match"] = (
        snapshot_paths.get("data_dir") == str(resolved_data_dir)
        and snapshot_paths.get("artifact_dir") == expected_artifact_dir
    )
    report["snapshot_payload"] = snapshot_payload

    stale_dependencies = sorted(
        name
        for name, details in report["dependency_files"].items()
        if details["newer_than_snapshot"]
    )
    report["stale_dependencies"] = stale_dependencies

    if not report["snapshot_valid"]:
        report["reason"] = "invalid_snapshot"
    elif not report["snapshot_parameter_source_matches"]:
        report["reason"] = "source_mismatch"
    elif not report["snapshot_paths_match"]:
        report["reason"] = "path_mismatch"
    elif report["missing_dependencies"]:
        report["reason"] = "missing_dependency"
    elif stale_dependencies:
        report["reason"] = "stale_snapshot"
    else:
        report["ready"] = True
        report["reason"] = "ready"

    return report


def ensure_verified_supreme_court_source_snapshot(
    data_dir: str | Path | None = None,
    *,
    parameter_source: str | None = None,
    artifact_dir: str | Path | None = None,
    verification_dir: str | Path | None = None,
) -> dict[str, Any]:
    report = build_supreme_court_source_gate_report(
        data_dir=data_dir,
        parameter_source=parameter_source,
        artifact_dir=artifact_dir,
        verification_dir=verification_dir,
    )
    if report["ready"]:
        return report

    resolved_source = str(report["parameter_source"])
    snapshot_path = str(report["snapshot_path"])
    refresh_command = str(report["refresh_command"])
    reason = str(report["reason"])

    if reason == "missing_snapshot":
        raise FileNotFoundError(
            "Missing saved Supreme Court source verification snapshot for "
            f"{resolved_source!r} at {snapshot_path}. Refresh it with: {refresh_command}"
        )
    if reason == "invalid_snapshot_json":
        raise RuntimeError(
            "Saved Supreme Court source verification snapshot for "
            f"{resolved_source!r} at {snapshot_path} is not valid JSON. Refresh it with: {refresh_command}"
        )
    if reason == "invalid_snapshot_payload":
        raise RuntimeError(
            "Saved Supreme Court source verification snapshot for "
            f"{resolved_source!r} at {snapshot_path} is not a JSON object. Refresh it with: {refresh_command}"
        )
    if reason == "invalid_snapshot":
        raise RuntimeError(
            "Saved Supreme Court source verification snapshot for "
            f"{resolved_source!r} at {snapshot_path} is marked invalid. Refresh it with: {refresh_command}"
        )
    if reason == "source_mismatch":
        raise RuntimeError(
            "Saved Supreme Court source verification snapshot for "
            f"{resolved_source!r} at {snapshot_path} does not match the requested source track. "
            f"Refresh it with: {refresh_command}"
        )
    if reason == "path_mismatch":
        raise RuntimeError(
            "Saved Supreme Court source verification snapshot for "
            f"{resolved_source!r} at {snapshot_path} was built from different source roots. "
            f"Refresh it with: {refresh_command}"
        )
    if reason == "missing_dependency":
        missing = ", ".join(report["missing_dependencies"])
        raise RuntimeError(
            "Saved Supreme Court source verification snapshot for "
            f"{resolved_source!r} no longer matches the current source roots because required files are missing: "
            f"{missing}. Refresh it with: {refresh_command}"
        )
    if reason == "stale_snapshot":
        stale = ", ".join(report["stale_dependencies"])
        raise RuntimeError(
            "Saved Supreme Court source verification snapshot for "
            f"{resolved_source!r} is stale because newer source files were detected: {stale}. "
            f"Refresh it with: {refresh_command}"
        )

    raise RuntimeError(
        "Saved Supreme Court source verification snapshot is not ready for benchmark generation. "
        f"Refresh it with: {refresh_command}"
    )


def _build_supreme_court_source_verification_refresh_command(
    parameter_source: str,
    *,
    data_dir: Path,
    artifact_dir: Path | None,
    snapshot_path: Path,
) -> str:
    command = [
        "uv",
        "run",
        "lcn-chain-graph",
        "verify-supreme-court-source",
        "--data-dir",
        str(data_dir),
        "--parameter-source",
        parameter_source,
    ]
    if artifact_dir is not None:
        command.extend(["--artifact-dir", str(artifact_dir)])
    command.extend(["--output-json", str(snapshot_path)])
    return " ".join(shlex.quote(part) for part in command)


@lru_cache(maxsize=8)
def load_supreme_court_judicial_power_artifacts(
    data_dir: str | Path | None = None,
    *,
    parameter_source: str | None = None,
    artifact_dir: str | Path | None = None,
) -> SupremeCourtJudicialPowerArtifacts:
    resolved_source = resolve_supreme_court_parameter_source(parameter_source)
    if resolved_source == HITON_PARAMETER_SOURCE:
        return _load_hiton_supreme_court_judicial_power_artifacts(data_dir)
    return _load_xmrf_supreme_court_judicial_power_artifacts(data_dir, artifact_dir)


def load_supreme_court_dual_source_judicial_power_artifacts(
    data_dir: str | Path | None = None,
    *,
    artifact_dir: str | Path | None = None,
) -> tuple[SupremeCourtJudicialPowerArtifacts, ...]:
    return tuple(
        load_supreme_court_judicial_power_artifacts(
            data_dir,
            parameter_source=parameter_source,
            artifact_dir=artifact_dir,
        )
        for parameter_source in DUAL_SOURCE_PARAMETER_SOURCES
    )


def build_supreme_court_source_verification_report(
    data_dir: str | Path | None = None,
    *,
    parameter_source: str | None = None,
    artifact_dir: str | Path | None = None,
) -> dict[str, Any]:
    resolved_source = resolve_supreme_court_parameter_source(parameter_source)
    resolved_data_dir = resolve_supreme_court_data_dir(data_dir)
    resolved_artifact_dir = (
        resolve_supreme_court_xmrf_artifact_dir(artifact_dir)
        if resolved_source == XMRF_PARAMETER_SOURCE
        else None
    )
    expected_files = _supreme_court_source_artifact_paths(
        resolved_source,
        data_dir=resolved_data_dir,
        artifact_dir=resolved_artifact_dir,
    )

    report: dict[str, Any] = {
        "parameter_source": resolved_source,
        "paths": {
            "data_dir": str(resolved_data_dir),
            "artifact_dir": None if resolved_artifact_dir is None else str(resolved_artifact_dir),
        },
        "artifact_files": {
            "expected_files": {
                name: {"path": str(path), "exists": path.exists()}
                for name, path in expected_files.items()
            },
        },
    }
    report["artifact_files"]["all_expected_files_present"] = all(
        entry["exists"] for entry in report["artifact_files"]["expected_files"].values()
    )

    data_verification = _build_supreme_court_data_verification(resolved_data_dir / "longdata.csv")
    report["data_verification"] = data_verification

    try:
        artifacts = load_supreme_court_judicial_power_artifacts(
            resolved_data_dir,
            parameter_source=resolved_source,
            artifact_dir=resolved_artifact_dir,
        )
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        error_text = str(exc)
        report["graph_verification"] = {
            "valid": False,
            "error": error_text,
        }
        report["parameter_verification"] = {
            "valid": False,
            "error": error_text,
        }
    else:
        report["graph_verification"] = _build_supreme_court_graph_verification(artifacts.edges)
        report["parameter_verification"] = _build_supreme_court_parameter_verification(
            artifacts,
            requested_source=resolved_source,
        )

    report["valid"] = bool(
        report["artifact_files"]["all_expected_files_present"]
        and report["data_verification"]["valid"]
        and report["graph_verification"]["valid"]
        and report["parameter_verification"]["valid"]
    )
    return report


def _load_hiton_supreme_court_judicial_power_artifacts(
    data_dir: str | Path | None = None,
) -> SupremeCourtJudicialPowerArtifacts:
    resolved_dir = resolve_supreme_court_data_dir(data_dir)
    adjacency_path = resolved_dir / "supreme_hiton_adj.csv"
    fit_path = resolved_dir / "supreme_hiton_fit9.RData"
    boot_path = resolved_dir / "supreme_hiton_boot9.RData"

    missing = [str(path) for path in (adjacency_path, fit_path, boot_path) if not path.exists()]
    if missing:
        missing_text = ", ".join(missing)
        raise FileNotFoundError(
            "Missing Supreme Court judicial-power artifacts. Expected files: "
            f"{missing_text}"
        )

    edges = _load_adjacency_edges(adjacency_path)
    fit = _load_named_vector_from_rdata(fit_path)
    bootstrap = _load_bootstrap_vectors_from_rdata(boot_path)
    return SupremeCourtJudicialPowerArtifacts(
        edges=edges,
        fit=fit,
        bootstrap=bootstrap,
        parameter_source=HITON_PARAMETER_SOURCE,
    )


def _load_xmrf_supreme_court_judicial_power_artifacts(
    data_dir: str | Path | None = None,
    artifact_dir: str | Path | None = None,
) -> SupremeCourtJudicialPowerArtifacts:
    resolved_data_dir = resolve_supreme_court_data_dir(data_dir)
    resolved_artifact_dir = resolve_supreme_court_xmrf_artifact_dir(artifact_dir)
    adjacency_path, fit_path, boot_path, metadata_path = _supreme_court_xmrf_artifact_paths(
        resolved_artifact_dir,
        issue_id=JUDICIAL_POWER_ISSUE_ID,
    )

    missing = [
        str(path)
        for path in (adjacency_path, fit_path, boot_path, metadata_path)
        if not path.exists()
    ]
    if missing:
        return estimate_supreme_court_xmrf_artifacts(
            data_dir=resolved_data_dir,
            output_dir=resolved_artifact_dir,
            issue_id=JUDICIAL_POWER_ISSUE_ID,
        )

    fit = _load_named_vector_from_json(fit_path, key="parameters")
    bootstrap = _load_bootstrap_vectors_from_json(boot_path, key="samples")
    edges = _load_adjacency_edges(adjacency_path)
    return SupremeCourtJudicialPowerArtifacts(
        edges=edges,
        fit=fit,
        bootstrap=bootstrap,
        parameter_source=XMRF_PARAMETER_SOURCE,
    )


def estimate_supreme_court_xmrf_artifacts(
    data_dir: str | Path | None = None,
    *,
    output_dir: str | Path | None = None,
    issue_id: int = JUDICIAL_POWER_ISSUE_ID,
    bootstrap_count: int = DEFAULT_XMRF_BOOTSTRAP_COUNT,
    ebic_gamma: float = DEFAULT_XMRF_EBIC_GAMMA,
    bootstrap_seed: int = 0,
) -> SupremeCourtJudicialPowerArtifacts:
    if issue_id != JUDICIAL_POWER_ISSUE_ID:
        raise ValueError("Only issue_id=9 (judicial power) is currently supported for XMRF re-estimation.")
    if bootstrap_count <= 0:
        raise ValueError("bootstrap_count must be positive.")

    resolved_data_dir = resolve_supreme_court_data_dir(data_dir)
    resolved_output_dir = resolve_supreme_court_xmrf_artifact_dir(output_dir)
    votes_01, issue_values = _load_supreme_court_longdata_matrix(resolved_data_dir / "longdata.csv")
    issue_mask = issue_values == issue_id
    if int(issue_mask.sum()) == 0:
        raise ValueError(f"No Supreme Court rows found for issue_id={issue_id}.")

    edges = _learn_xmrf_edges(votes_01[issue_mask], ebic_gamma=ebic_gamma)
    fit = _fit_xmrf_parameter_vector(votes_01, issue_values, edges, issue_id=issue_id)
    bootstrap = _bootstrap_xmrf_parameter_vectors(
        votes_01,
        issue_values,
        edges,
        issue_id=issue_id,
        bootstrap_count=bootstrap_count,
        bootstrap_seed=bootstrap_seed,
    )
    artifacts = SupremeCourtJudicialPowerArtifacts(
        edges=edges,
        fit=fit,
        bootstrap=bootstrap,
        parameter_source=XMRF_PARAMETER_SOURCE,
    )
    _write_supreme_court_xmrf_artifacts(
        artifacts,
        resolved_output_dir,
        issue_id=issue_id,
        issue_case_count=int(issue_mask.sum()),
        total_case_count=int(votes_01.shape[0]),
        ebic_gamma=ebic_gamma,
        bootstrap_count=bootstrap_count,
        bootstrap_seed=bootstrap_seed,
    )
    return artifacts


def build_supreme_court_chain_graph(
    name: str,
    artifacts: SupremeCourtJudicialPowerArtifacts,
    justice_codes: Iterable[str] | None = None,
) -> ChainGraph:
    selected_justices = resolve_supreme_court_justices(justice_codes)
    selected_codes = {justice.code for justice in selected_justices}
    graph = ChainGraph(name=name)
    graph.add_node(ISSUE_ATOM, description=ISSUE_DESCRIPTION)
    for justice in selected_justices:
        graph.add_node(justice.atom, description=justice.description)
        graph.add_directed_edge(ISSUE_ATOM, justice.atom)

    for left_code, right_code in artifacts.edges:
        if left_code in selected_codes and right_code in selected_codes:
            graph.add_undirected_edge(JUSTICE_BY_CODE[left_code].atom, JUSTICE_BY_CODE[right_code].atom)
    return graph


def build_supreme_court_dual_source_chain_graph(
    name: str,
    artifacts_sources: Sequence[SupremeCourtJudicialPowerArtifacts],
    justice_codes: Iterable[str] | None = None,
) -> ChainGraph:
    if not artifacts_sources:
        raise ValueError("At least one Supreme Court artifact source is required.")

    selected_justices = resolve_supreme_court_justices(justice_codes)
    selected_codes = {justice.code for justice in selected_justices}
    union_edges = _union_edges(artifacts.edges for artifacts in artifacts_sources)
    graph = ChainGraph(name=name)
    graph.add_node(ISSUE_ATOM, description=ISSUE_DESCRIPTION)
    for justice in selected_justices:
        graph.add_node(justice.atom, description=justice.description)
        graph.add_directed_edge(ISSUE_ATOM, justice.atom)

    for left_code, right_code in union_edges:
        if left_code in selected_codes and right_code in selected_codes:
            graph.add_undirected_edge(JUSTICE_BY_CODE[left_code].atom, JUSTICE_BY_CODE[right_code].atom)
    return graph


def build_supreme_court_judicial_power_lcn(
    *,
    name: str,
    variant: str,
    artifacts: SupremeCourtJudicialPowerArtifacts,
    narrative: NarrativeSpec,
    uncertainty_scale: float = DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
    justice_codes: Iterable[str] | None = None,
) -> LCNModel:
    if variant not in {"point", "bootstrap", "credal"}:
        raise ValueError(
            "Supreme Court judicial-power variant must be 'point', 'bootstrap', or 'credal'."
        )
    if uncertainty_scale <= 0:
        raise ValueError("uncertainty_scale must be positive.")

    selected_justices = resolve_supreme_court_justices(justice_codes)
    selected_codes = {justice.code for justice in selected_justices}
    selected_edges = tuple(
        (left_code, right_code)
        for left_code, right_code in artifacts.edges
        if left_code in selected_codes and right_code in selected_codes
    )

    model = LCNModel(name=name, narrative=narrative)
    model.add_atom(ISSUE_ATOM, ISSUE_DESCRIPTION)
    for justice in selected_justices:
        model.add_atom(justice.atom, justice.description)

    issue_prior = round(ISSUE_PRIOR, 3)
    model.add_sentence(
        LCNSentence(
            label="jp_issue_prior",
            lower=issue_prior,
            phi=FormulaSpec(ISSUE_ATOM),
            upper=issue_prior,
            description="Empirical prior probability that a case falls in the judicial power issue area.",
            role="issue_prior",
        )
    )

    neighbors = _neighbor_codes_by_code(selected_edges, selected_justices)
    for justice in selected_justices:
        justice_neighbors = neighbors[justice.code]
        for issue_active in (False, True):
            for assignment_index, values in enumerate(product((False, True), repeat=len(justice_neighbors))):
                neighbor_assignment = dict(zip(justice_neighbors, values, strict=True))
                lower, upper = _conditional_interval(
                    artifacts=artifacts,
                    justice_code=justice.code,
                    issue_active=issue_active,
                    neighbor_assignment=neighbor_assignment,
                    variant=variant,
                    uncertainty_scale=uncertainty_scale,
                )
                evidence_literals = [
                    ISSUE_ATOM if issue_active else f"not {ISSUE_ATOM}",
                    *[
                        _literal(JUSTICE_BY_CODE[neighbor_code].atom, is_liberal)
                        for neighbor_code, is_liberal in neighbor_assignment.items()
                    ],
                ]
                issue_tag = "t" if issue_active else "f"
                model.add_sentence(
                    LCNSentence(
                        label=f"jp_{variant}_j{justice.y_index}_{issue_tag}_{assignment_index:03d}",
                        lower=lower,
                        phi=FormulaSpec(justice.atom),
                        upper=upper,
                        given=FormulaSpec(" and ".join(evidence_literals)),
                        description=(
                            f"Judicial-power local conditional for {justice.label} given issue evidence and"
                            " a fixed neighbor vote context."
                        ),
                        role="supreme_court_local_conditional",
                    )
                )
    return model


def build_supreme_court_dual_source_pooled_lcn(
    *,
    name: str,
    artifacts_sources: Sequence[SupremeCourtJudicialPowerArtifacts],
    narrative: NarrativeSpec,
    justice_codes: Iterable[str] | None = None,
) -> LCNModel:
    if not artifacts_sources:
        raise ValueError("At least one Supreme Court artifact source is required.")

    selected_justices = resolve_supreme_court_justices(justice_codes)
    selected_codes = {justice.code for justice in selected_justices}
    union_edges = tuple(
        (left_code, right_code)
        for left_code, right_code in _union_edges(artifacts.edges for artifacts in artifacts_sources)
        if left_code in selected_codes and right_code in selected_codes
    )

    model = LCNModel(name=name, narrative=narrative)
    model.add_atom(ISSUE_ATOM, ISSUE_DESCRIPTION)
    for justice in selected_justices:
        model.add_atom(justice.atom, justice.description)

    issue_prior = round(ISSUE_PRIOR, 3)
    model.add_sentence(
        LCNSentence(
            label="jp_issue_prior",
            lower=issue_prior,
            phi=FormulaSpec(ISSUE_ATOM),
            upper=issue_prior,
            description="Empirical prior probability that a case falls in the judicial power issue area.",
            role="issue_prior",
        )
    )

    neighbors = _neighbor_codes_by_code(union_edges, selected_justices)
    for justice in selected_justices:
        justice_neighbors = neighbors[justice.code]
        for issue_active in (False, True):
            for assignment_index, values in enumerate(product((False, True), repeat=len(justice_neighbors))):
                neighbor_assignment = dict(zip(justice_neighbors, values, strict=True))
                lower, upper = _pooled_conditional_interval(
                    artifacts_sources=artifacts_sources,
                    justice_code=justice.code,
                    issue_active=issue_active,
                    neighbor_assignment=neighbor_assignment,
                )
                evidence_literals = [
                    ISSUE_ATOM if issue_active else f"not {ISSUE_ATOM}",
                    *[
                        _literal(JUSTICE_BY_CODE[neighbor_code].atom, is_liberal)
                        for neighbor_code, is_liberal in neighbor_assignment.items()
                    ],
                ]
                issue_tag = "t" if issue_active else "f"
                model.add_sentence(
                    LCNSentence(
                        label=f"jp_dual_pool_j{justice.y_index}_{issue_tag}_{assignment_index:03d}",
                        lower=lower,
                        phi=FormulaSpec(justice.atom),
                        upper=upper,
                        given=FormulaSpec(" and ".join(evidence_literals)),
                        description=(
                            f"Dual-source pooled local conditional for {justice.label} using the union graph and"
                            " pooled HITON/XMRF bootstrap evaluations."
                        ),
                        role="supreme_court_local_conditional",
                    )
                )
    return model


def _assignment_formula(atoms: tuple[str, ...], *, liberal_count: int) -> str:
    if liberal_count == len(atoms):
        return " and ".join(atoms)
    if liberal_count == 0:
        return " and ".join(f"not {atom}" for atom in atoms)

    disjuncts: list[str] = []
    for liberal_atoms in combinations(atoms, liberal_count):
        liberal_set = set(liberal_atoms)
        literals = [_literal(atom, atom in liberal_set) for atom in atoms]
        disjuncts.append(f"({' and '.join(literals)})")
    return " or ".join(disjuncts)


def _literal(atom: str, value: bool) -> str:
    return atom if value else f"not {atom}"


def _neighbor_codes_by_code(
    edges: Iterable[tuple[str, str]],
    justices: Iterable[SupremeCourtJustice],
) -> dict[str, tuple[str, ...]]:
    justices_by_code = {justice.code: justice for justice in justices}
    neighbors: dict[str, set[str]] = {justice.code: set() for justice in justices_by_code.values()}
    for left_code, right_code in edges:
        neighbors[left_code].add(right_code)
        neighbors[right_code].add(left_code)
    return {
        code: tuple(sorted(values, key=lambda item: justices_by_code[item].y_index))
        for code, values in neighbors.items()
    }


def _union_edges(
    edge_sets: Iterable[Iterable[tuple[str, str]]],
) -> tuple[tuple[str, str], ...]:
    union: set[tuple[str, str]] = {
        (left_code, right_code)
        if JUSTICE_BY_CODE[left_code].y_index <= JUSTICE_BY_CODE[right_code].y_index
        else (right_code, left_code)
        for edges in edge_sets
        for left_code, right_code in edges
    }
    return tuple(
        sorted(
            union,
            key=lambda edge: (
                JUSTICE_BY_CODE[edge[0]].y_index,
                JUSTICE_BY_CODE[edge[1]].y_index,
            ),
        )
    )


def _conditional_interval(
    *,
    artifacts: SupremeCourtJudicialPowerArtifacts,
    justice_code: str,
    issue_active: bool,
    neighbor_assignment: dict[str, bool],
    variant: str,
    uncertainty_scale: float = DEFAULT_SINGLE_SOURCE_CREDAL_SCALE,
) -> tuple[float, float]:
    point_probability = _conditional_probability(
        artifacts.fit,
        justice_code,
        issue_active,
        neighbor_assignment,
    )
    if variant == "point":
        rounded = round(point_probability, 3)
        return rounded, rounded

    probabilities = [
        _conditional_probability(sample, justice_code, issue_active, neighbor_assignment)
        for sample in artifacts.bootstrap
    ]
    bootstrap_lower = _quantile(probabilities, 0.025)
    bootstrap_upper = _quantile(probabilities, 0.975)
    if variant == "bootstrap":
        lower = round(bootstrap_lower, 3)
        upper = round(bootstrap_upper, 3)
        if lower > upper:
            lower = upper
        return lower, upper

    half_width = max(
        point_probability - bootstrap_lower,
        bootstrap_upper - point_probability,
        0.0,
    )
    lower = round(max(0.0, point_probability - uncertainty_scale * half_width), 3)
    upper = round(min(1.0, point_probability + uncertainty_scale * half_width), 3)
    if lower > upper:
        lower = upper
    return lower, upper


def _pooled_conditional_interval(
    *,
    artifacts_sources: Sequence[SupremeCourtJudicialPowerArtifacts],
    justice_code: str,
    issue_active: bool,
    neighbor_assignment: dict[str, bool],
) -> tuple[float, float]:
    probabilities = [
        _conditional_probability(sample, justice_code, issue_active, neighbor_assignment)
        for artifacts in artifacts_sources
        for sample in artifacts.bootstrap
    ]
    lower = round(_quantile(probabilities, 0.025), 3)
    upper = round(_quantile(probabilities, 0.975), 3)
    if lower > upper:
        lower = upper
    return lower, upper


def _conditional_probability(
    parameter_vector: dict[str, float],
    justice_code: str,
    issue_active: bool,
    neighbor_assignment: dict[str, bool],
) -> float:
    justice = JUSTICE_BY_CODE[justice_code]
    eta = parameter_vector[f"h_Y{justice.y_index}"]
    gamma_value = parameter_vector[f"gamma_Y{justice.y_index}"]
    eta += gamma_value * (1.0 if issue_active else -1.0)

    for neighbor_code, is_liberal in neighbor_assignment.items():
        neighbor = JUSTICE_BY_CODE[neighbor_code]
        eta += _pairwise_weight(parameter_vector, justice.y_index, neighbor.y_index) * (1.0 if is_liberal else -1.0)

    return 1.0 / (1.0 + math.exp(-2.0 * eta))


def _pairwise_weight(parameter_vector: dict[str, float], left_index: int, right_index: int) -> float:
    forward = f"k_Y{left_index}.Y{right_index}"
    reverse = f"k_Y{right_index}.Y{left_index}"
    if forward in parameter_vector:
        return parameter_vector[forward]
    if reverse in parameter_vector:
        return parameter_vector[reverse]
    return 0.0


def _quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("Cannot compute a quantile from an empty sample.")
    if len(ordered) == 1:
        return ordered[0]

    position = (len(ordered) - 1) * probability
    lower_index = math.floor(position)
    upper_index = math.ceil(position)
    if lower_index == upper_index:
        return ordered[lower_index]
    lower_value = ordered[lower_index]
    upper_value = ordered[upper_index]
    weight = position - lower_index
    return lower_value + weight * (upper_value - lower_value)


def _supreme_court_source_artifact_paths(
    parameter_source: str,
    *,
    data_dir: Path,
    artifact_dir: Path | None,
) -> dict[str, Path]:
    if parameter_source == HITON_PARAMETER_SOURCE:
        return {
            "adjacency": data_dir / "supreme_hiton_adj.csv",
            "fit": data_dir / "supreme_hiton_fit9.RData",
            "bootstrap": data_dir / "supreme_hiton_boot9.RData",
        }

    assert artifact_dir is not None, "artifact_dir is required for the XMRF source path."
    adjacency_path, fit_path, boot_path, metadata_path = _supreme_court_xmrf_artifact_paths(
        artifact_dir,
        issue_id=JUDICIAL_POWER_ISSUE_ID,
    )
    return {
        "adjacency": adjacency_path,
        "fit": fit_path,
        "bootstrap": boot_path,
        "metadata": metadata_path,
    }


def _build_supreme_court_data_verification(longdata_path: Path) -> dict[str, Any]:
    if not longdata_path.exists():
        return {
            "valid": False,
            "path": str(longdata_path),
            "error": f"Missing Supreme Court longdata.csv at {longdata_path}",
        }

    try:
        votes_01, issue_values = _load_supreme_court_longdata_matrix(longdata_path)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        return {
            "valid": False,
            "path": str(longdata_path),
            "error": str(exc),
        }

    issue_counts = _count_issue_values(issue_values)
    focus_issue_counts = {
        str(issue_id): {
            "label": FOCUS_ISSUE_LABELS[issue_id],
            "expected": expected_count,
            "observed": issue_counts.get(issue_id, 0),
            "matches_expected": issue_counts.get(issue_id, 0) == expected_count,
        }
        for issue_id, expected_count in sorted(PUBLISHED_FOCUS_ISSUE_COUNTS.items())
    }
    total_cases = int(votes_01.shape[0])
    justice_count = int(votes_01.shape[1])
    valid = (
        total_cases == EXPECTED_SUPREME_COURT_CASE_COUNT
        and justice_count == len(SUPREME_COURT_JUSTICES)
        and all(item["matches_expected"] for item in focus_issue_counts.values())
    )
    return {
        "valid": valid,
        "path": str(longdata_path),
        "total_cases": total_cases,
        "expected_total_cases": EXPECTED_SUPREME_COURT_CASE_COUNT,
        "matches_expected_total_cases": total_cases == EXPECTED_SUPREME_COURT_CASE_COUNT,
        "justice_count": justice_count,
        "expected_justice_count": len(SUPREME_COURT_JUSTICES),
        "matches_expected_justice_count": justice_count == len(SUPREME_COURT_JUSTICES),
        "issue_counts": {str(issue_id): count for issue_id, count in sorted(issue_counts.items())},
        "focus_issue_counts": focus_issue_counts,
    }


def _count_issue_values(issue_values: Any) -> dict[int, int]:
    counts: dict[int, int] = {}
    for raw_value in issue_values.tolist():
        issue_id = int(raw_value)
        counts[issue_id] = counts.get(issue_id, 0) + 1
    return counts


def _build_supreme_court_graph_verification(edges: Iterable[tuple[str, str]]) -> dict[str, Any]:
    normalized_edges, duplicate_edges, self_loops, unknown_codes = _normalize_supreme_court_edges(edges)
    degree_by_justice = {justice.code: 0 for justice in SUPREME_COURT_JUSTICES}
    for left_code, right_code in normalized_edges:
        degree_by_justice[left_code] += 1
        degree_by_justice[right_code] += 1

    component_sizes = _supreme_court_component_sizes(normalized_edges)
    connected_all_justices = component_sizes == [len(SUPREME_COURT_JUSTICES)]
    valid = not duplicate_edges and not self_loops and not unknown_codes and connected_all_justices
    return {
        "valid": valid,
        "edge_count": len(normalized_edges),
        "edges": [list(edge) for edge in normalized_edges],
        "duplicate_edges": [list(edge) for edge in duplicate_edges],
        "self_loops": [list(edge) for edge in self_loops],
        "unknown_codes": sorted(unknown_codes),
        "component_sizes": component_sizes,
        "connected_all_justices": connected_all_justices,
        "degree_by_justice": degree_by_justice,
    }


def _normalize_supreme_court_edges(
    edges: Iterable[tuple[str, str]],
) -> tuple[
    tuple[tuple[str, str], ...],
    tuple[tuple[str, str], ...],
    tuple[tuple[str, str], ...],
    tuple[str, ...],
]:
    normalized: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    duplicates: list[tuple[str, str]] = []
    self_loops: list[tuple[str, str]] = []
    unknown_codes: set[str] = set()

    for left_code, right_code in edges:
        if left_code not in JUSTICE_BY_CODE:
            unknown_codes.add(left_code)
        if right_code not in JUSTICE_BY_CODE:
            unknown_codes.add(right_code)
        if left_code == right_code:
            self_loops.append((left_code, right_code))
            continue
        if left_code not in JUSTICE_BY_CODE or right_code not in JUSTICE_BY_CODE:
            continue

        ordered_edge = (
            (left_code, right_code)
            if JUSTICE_BY_CODE[left_code].y_index <= JUSTICE_BY_CODE[right_code].y_index
            else (right_code, left_code)
        )
        if ordered_edge in seen:
            duplicates.append(ordered_edge)
            continue
        seen.add(ordered_edge)
        normalized.append(ordered_edge)

    normalized.sort(
        key=lambda edge: (
            JUSTICE_BY_CODE[edge[0]].y_index,
            JUSTICE_BY_CODE[edge[1]].y_index,
        )
    )
    duplicates = sorted(
        duplicates,
        key=lambda edge: (
            JUSTICE_BY_CODE.get(edge[0], SupremeCourtJustice(edge[0], "", "", "", 999)).y_index,
            JUSTICE_BY_CODE.get(edge[1], SupremeCourtJustice(edge[1], "", "", "", 999)).y_index,
        ),
    )
    return tuple(normalized), tuple(duplicates), tuple(self_loops), tuple(sorted(unknown_codes))


def _supreme_court_component_sizes(edges: Iterable[tuple[str, str]]) -> list[int]:
    adjacency: dict[str, set[str]] = {justice.code: set() for justice in SUPREME_COURT_JUSTICES}
    for left_code, right_code in edges:
        adjacency[left_code].add(right_code)
        adjacency[right_code].add(left_code)

    remaining = set(adjacency)
    component_sizes: list[int] = []
    while remaining:
        start = remaining.pop()
        stack = [start]
        size = 0
        while stack:
            node = stack.pop()
            size += 1
            neighbors = adjacency[node] & remaining
            stack.extend(sorted(neighbors))
            remaining.difference_update(neighbors)
        component_sizes.append(size)
    return sorted(component_sizes, reverse=True)


def _build_supreme_court_parameter_verification(
    artifacts: SupremeCourtJudicialPowerArtifacts,
    *,
    requested_source: str,
) -> dict[str, Any]:
    normalized_edges, _, _, unknown_codes = _normalize_supreme_court_edges(artifacts.edges)
    required_parameters = _required_supreme_court_parameter_names(normalized_edges)
    fit_names = set(artifacts.fit)
    bootstrap_schema_mismatches = [
        index
        for index, sample in enumerate(artifacts.bootstrap)
        if set(sample) != fit_names
    ]
    missing_required_parameters = sorted(required_parameters - fit_names)
    unexpected_fit_parameters = sorted(fit_names - required_parameters)
    valid = (
        not unknown_codes
        and artifacts.parameter_source == requested_source
        and not missing_required_parameters
        and len(artifacts.bootstrap) > 0
        and not bootstrap_schema_mismatches
    )
    return {
        "valid": valid,
        "requested_parameter_source": requested_source,
        "loaded_parameter_source": artifacts.parameter_source,
        "matches_requested_source": artifacts.parameter_source == requested_source,
        "fit_parameter_count": len(fit_names),
        "bootstrap_sample_count": len(artifacts.bootstrap),
        "required_parameter_count": len(required_parameters),
        "missing_required_parameters": missing_required_parameters,
        "unexpected_fit_parameters": unexpected_fit_parameters,
        "bootstrap_schema_mismatch_indices": bootstrap_schema_mismatches,
        "all_bootstrap_samples_match_fit_schema": not bootstrap_schema_mismatches,
    }


def _required_supreme_court_parameter_names(edges: Iterable[tuple[str, str]]) -> set[str]:
    required = {f"h_Y{justice.y_index}" for justice in SUPREME_COURT_JUSTICES}
    required.update({f"gamma_Y{justice.y_index}" for justice in SUPREME_COURT_JUSTICES})
    for left_code, right_code in edges:
        left_index = JUSTICE_BY_CODE[left_code].y_index
        right_index = JUSTICE_BY_CODE[right_code].y_index
        low_index, high_index = sorted((left_index, right_index))
        required.add(f"k_Y{low_index}.Y{high_index}")
    return required


def _load_adjacency_edges(path: Path) -> tuple[tuple[str, str], ...]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    header = rows[0][1:]
    edges: list[tuple[str, str]] = []
    for row_index, row in enumerate(rows[1:]):
        source = row[0]
        for column_index, value in enumerate(row[1:]):
            if column_index > row_index and value == "1":
                edges.append((source, header[column_index]))
    return tuple(edges)


def _supreme_court_xmrf_artifact_paths(
    artifact_dir: Path,
    *,
    issue_id: int,
) -> tuple[Path, Path, Path, Path]:
    prefix = f"supreme_xmrf_issue{issue_id}"
    return (
        artifact_dir / f"{prefix}_adj.csv",
        artifact_dir / f"{prefix}_fit.json",
        artifact_dir / f"{prefix}_boot.json",
        artifact_dir / f"{prefix}_metadata.json",
    )


def _require_numpy() -> Any:
    try:
        import numpy as np
    except ModuleNotFoundError as exc:
        raise RuntimeError("numpy is required for the Supreme Court XMRF re-estimation path.") from exc
    return np


def _load_supreme_court_longdata_matrix(path: Path) -> tuple[Any, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Missing Supreme Court longdata.csv at {path}")

    np = _require_numpy()
    votes: list[list[float]] = []
    issue_values: list[int] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            issue_values.append(int(row["case.issue"]))
            votes.append([_vote_code_to_binary(row[justice.code]) for justice in SUPREME_COURT_JUSTICES])
    return np.asarray(votes, dtype=float), np.asarray(issue_values, dtype=int)


def _vote_code_to_binary(raw_value: str) -> float:
    if raw_value == "1":
        return 1.0
    if raw_value == "2":
        return 0.0
    raise ValueError(f"Unexpected Supreme Court vote code: {raw_value!r}")


def _learn_xmrf_edges(votes_01: Any, *, ebic_gamma: float) -> tuple[tuple[str, str], ...]:
    num_justices = votes_01.shape[1]
    selected_neighbors: list[set[int]] = []
    for target_index in range(num_justices):
        candidate_indices = tuple(index for index in range(num_justices) if index != target_index)
        best_neighborhood = _select_best_neighbor_subset(
            response=votes_01[:, target_index],
            votes_01=votes_01,
            candidate_indices=candidate_indices,
            ebic_gamma=ebic_gamma,
        )
        selected_neighbors.append(set(best_neighborhood))

    edges: list[tuple[str, str]] = []
    for left_index in range(num_justices):
        for right_index in range(left_index + 1, num_justices):
            if right_index in selected_neighbors[left_index] or left_index in selected_neighbors[right_index]:
                edges.append(
                    (
                        SUPREME_COURT_JUSTICES[left_index].code,
                        SUPREME_COURT_JUSTICES[right_index].code,
                    )
                )
    return tuple(edges)


def _select_best_neighbor_subset(
    *,
    response: Any,
    votes_01: Any,
    candidate_indices: Sequence[int],
    ebic_gamma: float,
) -> tuple[int, ...]:
    np = _require_numpy()
    best_subset: tuple[int, ...] = ()
    best_score = math.inf
    candidate_positions = tuple(range(len(candidate_indices)))
    num_candidates = len(candidate_indices)

    for subset_size in range(num_candidates + 1):
        for subset_positions in combinations(candidate_positions, subset_size):
            subset = tuple(candidate_indices[position] for position in subset_positions)
            design = votes_01[:, subset] if subset else np.zeros((votes_01.shape[0], 0), dtype=float)
            _, negative_log_likelihood = _fit_binary_logistic(response, design)
            parameter_count = 1 + subset_size
            score = 2.0 * negative_log_likelihood + parameter_count * math.log(max(votes_01.shape[0], 2))
            if subset_size:
                score += 2.0 * ebic_gamma * math.log(math.comb(num_candidates, subset_size))

            if score < best_score - 1e-9 or (
                abs(score - best_score) <= 1e-9 and len(subset) < len(best_subset)
            ):
                best_score = score
                best_subset = subset
    return best_subset


def _fit_binary_logistic(
    response: Any,
    design: Any,
    *,
    ridge_penalty: float = 1e-6,
    max_iterations: int = 80,
    tolerance: float = 1e-8,
) -> tuple[Any, float]:
    np = _require_numpy()
    response_array = np.asarray(response, dtype=float)
    design_array = np.asarray(design, dtype=float)
    if design_array.ndim == 1:
        design_array = design_array[:, np.newaxis]

    num_samples = int(response_array.shape[0])
    intercept = np.ones((num_samples, 1), dtype=float)
    design_matrix = np.hstack((intercept, design_array))
    coefficients = np.zeros(design_matrix.shape[1], dtype=float)

    empirical_rate = float(response_array.mean())
    if empirical_rate <= 0.0 or empirical_rate >= 1.0:
        smoothed_rate = (response_array.sum() + 0.5) / (num_samples + 1.0)
        coefficients[0] = math.log(smoothed_rate / (1.0 - smoothed_rate))
        return coefficients, _binary_negative_log_likelihood(design_matrix, response_array, coefficients)

    coefficients[0] = math.log(empirical_rate / (1.0 - empirical_rate))
    for _ in range(max_iterations):
        eta = np.clip(design_matrix @ coefficients, -40.0, 40.0)
        probabilities = 1.0 / (1.0 + np.exp(-eta))
        weights = np.clip(probabilities * (1.0 - probabilities), 1e-6, None)
        gradient = design_matrix.T @ (probabilities - response_array)
        if design_matrix.shape[1] > 1:
            gradient[1:] += ridge_penalty * coefficients[1:]

        hessian = design_matrix.T @ (design_matrix * weights[:, np.newaxis])
        if design_matrix.shape[1] > 1:
            hessian[1:, 1:] += np.eye(design_matrix.shape[1] - 1) * ridge_penalty

        try:
            step = np.linalg.solve(hessian, gradient)
        except np.linalg.LinAlgError:
            step = np.linalg.lstsq(hessian, gradient, rcond=None)[0]

        baseline_loss = _binary_negative_log_likelihood(design_matrix, response_array, coefficients)
        step_scale = 1.0
        candidate = coefficients - step
        candidate_loss = _binary_negative_log_likelihood(design_matrix, response_array, candidate)
        while candidate_loss > baseline_loss and step_scale > 1e-4:
            step_scale *= 0.5
            candidate = coefficients - step_scale * step
            candidate_loss = _binary_negative_log_likelihood(design_matrix, response_array, candidate)

        if np.max(np.abs(candidate - coefficients)) < tolerance:
            coefficients = candidate
            break
        coefficients = candidate

    return coefficients, _binary_negative_log_likelihood(design_matrix, response_array, coefficients)


def _binary_negative_log_likelihood(
    design_matrix: Any,
    response: Any,
    coefficients: Any,
) -> float:
    np = _require_numpy()
    eta = np.clip(design_matrix @ coefficients, -40.0, 40.0)
    log_likelihood = np.sum(response * eta - np.logaddexp(0.0, eta))
    return float(-log_likelihood)


def _fit_xmrf_parameter_vector(
    votes_01: Any,
    issue_values: Any,
    edges: tuple[tuple[str, str], ...],
    *,
    issue_id: int,
) -> dict[str, float]:
    np = _require_numpy()
    votes_pm = votes_01 * 2.0 - 1.0
    issue_pm = np.asarray(issue_values == issue_id, dtype=float) * 2.0 - 1.0
    neighbor_indices = _neighbor_indices_by_index(edges)
    nodewise_coefficients: dict[tuple[int, int], list[float]] = {}
    parameter_vector: dict[str, float] = {}

    for justice_index, justice in enumerate(SUPREME_COURT_JUSTICES):
        local_neighbor_indices = neighbor_indices[justice_index]
        feature_blocks = [np.asarray(issue_pm, dtype=float).reshape(-1, 1)]
        if local_neighbor_indices:
            feature_blocks.append(votes_pm[:, local_neighbor_indices])
        design = np.hstack(feature_blocks)
        coefficients, _ = _fit_binary_logistic(votes_01[:, justice_index], design)
        parameter_vector[f"h_Y{justice.y_index}"] = float(coefficients[0] / 2.0)
        parameter_vector[f"gamma_Y{justice.y_index}"] = float(coefficients[1] / 2.0)

        for offset, neighbor_index in enumerate(local_neighbor_indices, start=2):
            left_index, right_index = sorted((justice_index, neighbor_index))
            edge = (left_index, right_index)
            nodewise_coefficients.setdefault(edge, []).append(float(coefficients[offset]))

    for left_index, right_index in sorted(nodewise_coefficients):
        values = nodewise_coefficients[(left_index, right_index)]
        pairwise_weight = float(sum(values) / len(values) / 2.0)
        parameter_vector[f"k_Y{left_index + 1}.Y{right_index + 1}"] = pairwise_weight
    return parameter_vector


def _neighbor_indices_by_index(edges: tuple[tuple[str, str], ...]) -> dict[int, tuple[int, ...]]:
    neighbors: dict[int, set[int]] = {index: set() for index in range(len(SUPREME_COURT_JUSTICES))}
    code_to_index = {justice.code: index for index, justice in enumerate(SUPREME_COURT_JUSTICES)}
    for left_code, right_code in edges:
        left_index = code_to_index[left_code]
        right_index = code_to_index[right_code]
        neighbors[left_index].add(right_index)
        neighbors[right_index].add(left_index)
    return {index: tuple(sorted(values)) for index, values in neighbors.items()}


def _bootstrap_xmrf_parameter_vectors(
    votes_01: Any,
    issue_values: Any,
    edges: tuple[tuple[str, str], ...],
    *,
    issue_id: int,
    bootstrap_count: int,
    bootstrap_seed: int,
) -> tuple[dict[str, float], ...]:
    np = _require_numpy()
    random_generator = np.random.default_rng(bootstrap_seed)
    num_rows = int(votes_01.shape[0])
    samples: list[dict[str, float]] = []
    for _ in range(bootstrap_count):
        sample_indices = random_generator.integers(0, num_rows, size=num_rows)
        samples.append(
            _fit_xmrf_parameter_vector(
                votes_01[sample_indices],
                issue_values[sample_indices],
                edges,
                issue_id=issue_id,
            )
        )
    return tuple(samples)


def _write_supreme_court_xmrf_artifacts(
    artifacts: SupremeCourtJudicialPowerArtifacts,
    output_dir: Path,
    *,
    issue_id: int,
    issue_case_count: int,
    total_case_count: int,
    ebic_gamma: float,
    bootstrap_count: int,
    bootstrap_seed: int,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    adjacency_path, fit_path, boot_path, metadata_path = _supreme_court_xmrf_artifact_paths(output_dir, issue_id=issue_id)
    _write_adjacency_matrix(adjacency_path, artifacts.edges)
    _write_json_payload(
        fit_path,
        {
            "parameter_source": artifacts.parameter_source,
            "issue_id": issue_id,
            "parameters": artifacts.fit,
        },
    )
    _write_json_payload(
        boot_path,
        {
            "parameter_source": artifacts.parameter_source,
            "issue_id": issue_id,
            "samples": list(artifacts.bootstrap),
        },
    )
    _write_json_payload(
        metadata_path,
        {
            "parameter_source": artifacts.parameter_source,
            "issue_id": issue_id,
            "issue_atom": ISSUE_ATOM,
            "issue_case_count": issue_case_count,
            "total_case_count": total_case_count,
            "edge_count": len(artifacts.edges),
            "edges": [list(edge) for edge in artifacts.edges],
            "ebic_gamma": ebic_gamma,
            "bootstrap_count": bootstrap_count,
            "bootstrap_seed": bootstrap_seed,
            "method": (
                "Paper-aligned XMRF-style re-estimation using issue-specific EBIC-scored nodewise logistic "
                "neighborhood selection with OR symmetrization, followed by fixed-graph node-conditional "
                "refits and bootstrap intervals on the full Supreme Court dataset."
            ),
        },
    )


def _write_adjacency_matrix(path: Path, edges: tuple[tuple[str, str], ...]) -> None:
    codes = [justice.code for justice in SUPREME_COURT_JUSTICES]
    normalized_edges = {tuple(sorted(edge)) for edge in edges}
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["", *codes])
        for left_code in codes:
            row = [left_code]
            for right_code in codes:
                if left_code == right_code:
                    row.append("0")
                else:
                    row.append("1" if tuple(sorted((left_code, right_code))) in normalized_edges else "0")
            writer.writerow(row)


def _write_json_payload(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _load_named_vector_from_json(path: Path, *, key: str) -> dict[str, float]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    values = payload.get(key, {})
    if not isinstance(values, dict):
        raise ValueError(f"Expected JSON object at key {key!r} in {path}")
    return {str(name): float(value) for name, value in values.items()}


def _load_bootstrap_vectors_from_json(path: Path, *, key: str) -> tuple[dict[str, float], ...]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    values = payload.get(key, [])
    if not isinstance(values, list):
        raise ValueError(f"Expected JSON list at key {key!r} in {path}")
    return tuple({str(name): float(value) for name, value in sample.items()} for sample in values if isinstance(sample, dict))


def _load_named_vector_from_rdata(path: Path) -> dict[str, float]:
    script = f"""
obj_name <- load({path.as_posix()!r})
values <- get(obj_name)
output <- data.frame(name = names(values), value = as.numeric(values))
write.table(output, row.names = FALSE, col.names = FALSE, sep = "\t", quote = FALSE)
""".strip()
    output = _run_rscript(script)
    result: dict[str, float] = {}
    for line in output.splitlines():
        name, raw_value = line.split("\t", maxsplit=1)
        result[name] = float(raw_value)
    return result


def _load_bootstrap_vectors_from_rdata(path: Path) -> tuple[dict[str, float], ...]:
    script = f"""
obj_name <- load({path.as_posix()!r})
samples <- get(obj_name)
mat <- do.call(rbind, lapply(samples, function(value) as.numeric(value)))
colnames(mat) <- names(samples[[1]])
write.table(mat, row.names = FALSE, col.names = TRUE, sep = "\t", quote = FALSE)
""".strip()
    output = _run_rscript(script)
    lines = output.splitlines()
    header = lines[0].split("\t")
    samples: list[dict[str, float]] = []
    for line in lines[1:]:
        raw_values = line.split("\t")
        samples.append({name: float(value) for name, value in zip(header, raw_values, strict=True)})
    return tuple(samples)


def _run_rscript(script: str) -> str:
    executable = os.environ.get("LCN_CHAIN_GRAPH_RSCRIPT", "Rscript")
    try:
        completed = subprocess.run(
            [executable, "-e", script],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Rscript is required to load Supreme Court .RData artifacts. Set LCN_CHAIN_GRAPH_RSCRIPT if needed."
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"Failed to load Supreme Court RData artifacts: {exc.stderr.strip()}") from exc
    return completed.stdout.strip()


__all__ = [
    "DEFAULT_SINGLE_SOURCE_CREDAL_SCALE",
    "DUAL_SOURCE_PARAMETER_SOURCES",
    "ISSUE_ATOM",
    "ISSUE_DESCRIPTION",
    "ISSUE_PRIOR",
    "HITON_PARAMETER_SOURCE",
    "JUDICIAL_POWER_ISSUE_ID",
    "SMOKE_TEST_JUSTICE_CODES",
    "supreme_court_scope_codes",
    "SUPREME_COURT_JUSTICES",
    "SupremeCourtJudicialPowerArtifacts",
    "XMRF_PARAMETER_SOURCE",
    "build_supreme_court_source_verification_report",
    "build_supreme_court_chain_graph",
    "build_supreme_court_dual_source_chain_graph",
    "build_supreme_court_dual_source_pooled_lcn",
    "build_supreme_court_exactly_k_formula",
    "build_supreme_court_judicial_power_lcn",
    "build_supreme_court_unanimous_formula",
    "estimate_supreme_court_xmrf_artifacts",
    "load_supreme_court_dual_source_judicial_power_artifacts",
    "load_supreme_court_judicial_power_artifacts",
    "resolve_supreme_court_data_dir",
    "resolve_supreme_court_parameter_source",
    "resolve_supreme_court_justices",
    "resolve_supreme_court_xmrf_artifact_dir",
    "supreme_court_atom_descriptions",
    "supreme_court_justice_atoms",
]
