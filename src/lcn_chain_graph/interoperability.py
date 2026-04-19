from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Iterable, Sequence, cast

from lcn_chain_graph.artifacts import write_json, write_text
from lcn_chain_graph.benchmark_family import BenchmarkArtifactBundle, BenchmarkSuiteSpec
from lcn_chain_graph.decomposition import LCNDecomposition
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.reports import build_structural_report


_DOWNSTREAM_APPROX_ALGORITHMS = ("ariel", "ibp", "ccte", "ccte_e", "approxlp")
_SHARED_EXPORT_FORMAT = "lcn_solver_benchmark_bundle"
_SHARED_EXPORT_VERSION = 1


def _sanitize_benchmark_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", name.strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        raise ValueError("Benchmark name must contain at least one alphanumeric character.")
    return cleaned


def _default_lcn_source_root() -> Path | None:
    workspace_candidate = Path(__file__).resolve().parents[3] / "codes" / "LCN"
    if workspace_candidate.exists():
        return workspace_candidate
    return None


def _portable_runner_source_path() -> Path:
    return Path(__file__).resolve().parents[2] / "scripts" / "run_exported_benchmark.py"


def _shared_runner_relative_path() -> str:
    return "run_benchmark.py"


def _shared_readme_relative_path() -> str:
    return "README.md"


def _build_shared_entry_points(recommended_algorithms: Sequence[str]) -> dict[str, object]:
    return {
        "portable_runner": {
            "path": _shared_runner_relative_path(),
            "kind": "python_script",
            "supported_algorithms": list(_DOWNSTREAM_APPROX_ALGORITHMS),
            "default_algorithms": list(recommended_algorithms),
            "uses_manifest": True,
            "requires_lcn_source_root": True,
        }
    }


def _write_portable_runner(benchmark_dir: Path) -> None:
    source_path = _portable_runner_source_path()
    runner_path = benchmark_dir / _shared_runner_relative_path()
    runner_path.write_text(source_path.read_text(encoding="utf-8"), encoding="utf-8")
    runner_path.chmod(0o755)


def _build_shared_benchmark_readme(
    *,
    benchmark_name: str,
    suite_guidance: dict[str, object],
    manifest_instances: Sequence[dict[str, object]],
) -> str:
    recommended_algorithms = cast(list[str], suite_guidance["recommended_algorithms"])
    unsupported_algorithms = cast(list[str], suite_guidance["unsupported_algorithms"])
    notes = cast(list[str], suite_guidance["notes"])
    instance_lines = "\n".join(
        f"- `{instance['lcn_file_name']}`: source `{instance['source_instance_name']}` with {instance['num_atoms']} atoms and {instance['num_sentences']} sentences."
        for instance in manifest_instances
    )
    note_lines = "\n".join(f"- {note}" for note in notes)
    unsupported_line = ", ".join(unsupported_algorithms) if unsupported_algorithms else "none"
    recommended_line = " ".join(recommended_algorithms) if recommended_algorithms else ""

    return (
        f"# {benchmark_name} Shared Benchmark Export\n\n"
        "This folder is a shareable solver-facing benchmark bundle. It is self-describing and does not require the `lcn_chain_graph` codebase to run.\n\n"
        "## Requirements\n\n"
        "- a `codes/LCN` checkout on the receiving machine\n"
        "- a Python environment that can run `codes/LCN/experiments/run_experiment.py`\n"
        "- `ipopt` available on `PATH`\n\n"
        "## Run The Bundle\n\n"
        "Use the included portable runner from this directory:\n\n"
        "```bash\n"
        "python run_benchmark.py --lcn-source-root /path/to/LCN\n"
        "```\n\n"
        "Choose algorithms explicitly when needed:\n\n"
        "```bash\n"
        f"python run_benchmark.py --lcn-source-root /path/to/LCN --algorithms {recommended_line or 'ariel'}\n"
        "python run_benchmark.py --lcn-source-root /path/to/LCN --algorithms ibp ccte\n"
        "```\n\n"
        "Any additional `codes/LCN/experiments/run_experiment.py` options can be passed through directly, for example:\n\n"
        "```bash\n"
        "python run_benchmark.py --lcn-source-root /path/to/LCN --time-limit 180 --verbosity 1\n"
        "```\n\n"
        "The runner reads `benchmark_manifest.json`, resolves the experiment input mirror automatically, defaults to manifest-recommended algorithms when `--algorithms` is omitted, and refuses to reuse non-empty result files unless `--allow-resume` is passed.\n\n"
        "## Bundle Layout\n\n"
        "- `benchmark_manifest.json`: portable bundle manifest and runner metadata\n"
        "- `run_benchmark.py`: standalone runner copied from this repository\n"
        "- `lcn/`: canonical exported `.lcn` files\n"
        "- `benchmarks/`: `codes/LCN` experiment-ready input mirror\n"
        "- `metadata/`, `reports/`, `scenarios/`: inspection artifacts\n\n"
        "## Instances\n\n"
        f"{instance_lines}\n\n"
        "## Algorithm Guidance\n\n"
        f"- Recommended by manifest: `{', '.join(recommended_algorithms) if recommended_algorithms else 'none'}`\n"
        f"- Explicit override-only algorithms: `{unsupported_line}`\n"
        f"{note_lines}\n"
    )


def _validate_shared_bundle_contract(
    benchmark_dir: Path,
    manifest: dict[str, object],
    errors: list[str],
) -> None:
    export_format = manifest.get("export_format")
    if not isinstance(export_format, dict):
        errors.append("Manifest export_format entry is missing or invalid.")
    else:
        if export_format.get("name") != _SHARED_EXPORT_FORMAT:
            errors.append("Manifest export_format.name does not match the shared benchmark format name.")
        if export_format.get("version") != _SHARED_EXPORT_VERSION:
            errors.append("Manifest export_format.version does not match the shared benchmark format version.")

    entry_points = manifest.get("entry_points")
    if not isinstance(entry_points, dict):
        errors.append("Manifest entry_points entry is missing or invalid.")
    else:
        portable_runner = entry_points.get("portable_runner")
        if not isinstance(portable_runner, dict):
            errors.append("Manifest portable_runner entry point is missing or invalid.")
        else:
            runner_path = portable_runner.get("path")
            if runner_path != _shared_runner_relative_path():
                errors.append("Manifest portable_runner path does not match the exported shared runner path.")
            elif not (benchmark_dir / runner_path).exists():
                errors.append(f"Missing exported portable runner artifact: {benchmark_dir / runner_path}")

    documentation = manifest.get("documentation")
    if not isinstance(documentation, dict):
        errors.append("Manifest documentation entry is missing or invalid.")
    else:
        readme_path = documentation.get("shared_readme")
        if readme_path != _shared_readme_relative_path():
            errors.append("Manifest shared_readme path does not match the exported README path.")
        elif not (benchmark_dir / readme_path).exists():
            errors.append(f"Missing exported shared README artifact: {benchmark_dir / readme_path}")


def find_benchmark_manifest_path(path: str | Path) -> Path | None:
    search_dir = Path(path).resolve()
    if search_dir.is_file():
        search_dir = search_dir.parent

    while True:
        manifest_path = search_dir / "benchmark_manifest.json"
        if manifest_path.exists():
            return manifest_path
        if search_dir.parent == search_dir:
            return None
        search_dir = search_dir.parent


def recommended_run_experiment_algorithms(path: str | Path) -> list[str]:
    manifest_path = find_benchmark_manifest_path(path)
    if manifest_path is None:
        return []

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    algorithms = manifest.get("recommended_run_experiment", {}).get("algorithms", [])
    if not isinstance(algorithms, list):
        return []
    return [algorithm for algorithm in algorithms if isinstance(algorithm, str) and algorithm]


def apply_recommended_run_experiment_args(input_dir: str | Path, extra_args: Sequence[str]) -> list[str]:
    resolved_args = list(extra_args)
    if any(arg == "--algorithms" or arg.startswith("--algorithms=") for arg in resolved_args):
        return resolved_args

    recommended_algorithms = recommended_run_experiment_algorithms(input_dir)
    if not recommended_algorithms:
        return resolved_args
    return ["--algorithms", *recommended_algorithms, *resolved_args]


def _normalize_edges(edges: Iterable[Sequence[str]]) -> list[list[str]]:
    normalized: list[list[str]] = []
    for edge in edges:
        left, right = edge
        normalized.append([left, right])
    return sorted(normalized)


def _child_atoms_sort_key(item: dict[str, object]) -> tuple[str, ...]:
    return tuple(cast(list[str], item["child_atoms"]))


def _normalize_family_entry(
    child_atoms: tuple[str, ...],
    parent_components: tuple[tuple[str, ...], ...],
    scope_atoms: tuple[str, ...],
    sentence_labels: tuple[str, ...],
) -> dict[str, object]:
    normalized_parents = [list(component) for component in sorted(parent_components)]
    return {
        "child_atoms": list(child_atoms),
        "parent_components": normalized_parents,
        "scope_atoms": list(scope_atoms),
        "sentence_labels": list(sentence_labels),
    }


def _build_local_compatibility_summary(model: LCNModel) -> dict[str, object]:
    structure = model.derive_structure()
    summary: dict[str, object] = {
        "num_atoms": len(model.atoms),
        "num_sentences": len(model.sentences),
        "directed_edges": _normalize_edges(tuple(sorted(structure.directed_edges))),
        "undirected_edges": _normalize_edges(
            [sorted(tuple(edge)) for edge in sorted(structure.undirected_edges, key=lambda item: tuple(sorted(item)))]
        ),
        "is_chain_graph": structure.is_chain_graph(),
        "families": [],
    }
    if not structure.is_chain_graph():
        return summary

    decomposition = LCNDecomposition.from_lcn(model)
    families: list[dict[str, object]] = [
        _normalize_family_entry(
            child_atoms=family.child_component,
            parent_components=family.parent_components,
            scope_atoms=family.scope,
            sentence_labels=tuple(sorted(family.sentence_labels)),
        )
        for family in decomposition.families
    ]
    summary["families"] = sorted(families, key=_child_atoms_sort_key)
    return summary


def _build_downstream_algorithm_guidance(model: LCNModel) -> dict[str, object]:
    report = build_structural_report(model)
    has_compound_parent_components = bool(report["has_compound_parent_components"])
    recommended_algorithms = ["ariel"]
    unsupported_algorithms = [algorithm for algorithm in _DOWNSTREAM_APPROX_ALGORITHMS if algorithm != "ariel"]
    notes = [
        "Ariel is the default downstream algorithm for these shared bundles because it is the published and currently stable algorithm in codes/LCN; chain-graph validation and decomposition checks remain responsibilities of lcn_chain_graph.",
    ]
    if has_compound_parent_components:
        notes.append(
            "Full downstream approximate reruns on compound-parent exports are not yet clean; the latest paper_scaling_directions validation hit an IBP/lrs overflow after Ariel succeeded. Keep non-Ariel algorithms as explicit validation overrides only."
        )

    return {
        "recommended_algorithms": recommended_algorithms,
        "unsupported_algorithms": unsupported_algorithms,
        "has_compound_parent_components": has_compound_parent_components,
        "max_parent_component_size": report["max_parent_component_size"],
        "notes": notes,
    }


def _aggregate_algorithm_guidance(guidances: Sequence[dict[str, object]]) -> dict[str, object]:
    recommended = set(_DOWNSTREAM_APPROX_ALGORITHMS)
    unsupported: list[str] = []
    notes: list[str] = []
    max_parent_component_size = 0
    has_compound_parent_components = False

    for guidance in guidances:
        recommended &= set(cast(list[str], guidance["recommended_algorithms"]))
        for algorithm in cast(list[str], guidance["unsupported_algorithms"]):
            if algorithm not in unsupported:
                unsupported.append(algorithm)
        for note in cast(list[str], guidance["notes"]):
            if note not in notes:
                notes.append(note)
        max_parent_component_size = max(max_parent_component_size, cast(int, guidance["max_parent_component_size"]))
        has_compound_parent_components = has_compound_parent_components or bool(
            guidance["has_compound_parent_components"]
        )

    ordered_recommended = [algorithm for algorithm in _DOWNSTREAM_APPROX_ALGORITHMS if algorithm in recommended]
    return {
        "recommended_algorithms": ordered_recommended,
        "unsupported_algorithms": unsupported,
        "has_compound_parent_components": has_compound_parent_components,
        "max_parent_component_size": max_parent_component_size,
        "notes": notes,
    }


def _probe_downstream_lcn(
    path: Path,
    *,
    lcn_source_root: Path,
    python_executable: str,
) -> dict[str, object]:
    probe_script = Path(__file__).with_name("downstream_probe.py")
    completed = subprocess.run(
        [
            python_executable,
            str(probe_script),
            "--lcn-source-root",
            str(lcn_source_root),
            "--input-path",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        stderr = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"Downstream LCN probe failed for {path}: {stderr}")
    return json.loads(completed.stdout)


def _build_differences(local: dict[str, object], downstream: dict[str, object]) -> list[dict[str, object]]:
    differences: list[dict[str, object]] = []
    for field in ("num_atoms", "num_sentences", "directed_edges", "undirected_edges", "is_chain_graph", "families"):
        if local[field] != downstream[field]:
            differences.append(
                {
                    "field": field,
                    "local": local[field],
                    "downstream": downstream[field],
                }
            )
    return differences


def _validate_json_dict(path: Path, *, label: str, errors: list[str]) -> dict[str, object]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"{label} is not valid JSON: {exc}")
        return {}
    if not isinstance(payload, dict):
        errors.append(f"{label} must contain a JSON object.")
        return {}
    return cast(dict[str, object], payload)


def _ensure_string(value: object) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None


def _validate_exported_instance(
    benchmark_dir: Path,
    instance: dict[str, object],
) -> dict[str, object]:
    errors: list[str] = []
    instance_index = cast(int, instance.get("index", 0))

    relative_paths = {
        "lcn": _ensure_string(instance.get("lcn_relative_path")),
        "experiment_lcn": _ensure_string(instance.get("experiment_lcn_relative_path")),
        "metadata": _ensure_string(instance.get("metadata_relative_path")),
        "structural_report": _ensure_string(instance.get("structural_report_relative_path")),
        "scenario": _ensure_string(instance.get("scenario_relative_path")),
    }
    for label, relative_path in relative_paths.items():
        if relative_path is None:
            errors.append(f"Missing or invalid {label}_relative_path in manifest instance entry.")

    resolved_paths = {
        label: benchmark_dir / relative_path
        for label, relative_path in relative_paths.items()
        if relative_path is not None
    }
    for label, path in resolved_paths.items():
        if not path.exists():
            errors.append(f"Missing exported {label} artifact: {path}")

    model: LCNModel | None = None
    local_summary: dict[str, object] = {}
    computed_report: dict[str, object] = {}
    computed_guidance: dict[str, object] = {}
    metadata: dict[str, object] = {}

    lcn_path = resolved_paths.get("lcn")
    if lcn_path is not None and lcn_path.exists():
        model = LCNModel.from_text(lcn_path.read_text(encoding="utf-8"), name=lcn_path.stem)
        local_summary = _build_local_compatibility_summary(model)
        computed_report = build_structural_report(model)
        computed_guidance = _build_downstream_algorithm_guidance(model)

        if not bool(local_summary["is_chain_graph"]):
            errors.append("Exported LCN does not derive to a chain graph.")
        else:
            LCNDecomposition.from_lcn(model)

        manifest_num_atoms = instance.get("num_atoms")
        manifest_num_sentences = instance.get("num_sentences")
        if manifest_num_atoms != len(model.atoms):
            errors.append(
                f"Manifest num_atoms mismatch: expected {len(model.atoms)}, found {manifest_num_atoms}."
            )
        if manifest_num_sentences != len(model.sentences):
            errors.append(
                f"Manifest num_sentences mismatch: expected {len(model.sentences)}, found {manifest_num_sentences}."
            )

        source_family_id = _ensure_string(instance.get("source_family_id"))
        if source_family_id is not None:
            narrative_family = model.narrative.benchmark_family if model.narrative is not None else ""
            if narrative_family != source_family_id:
                errors.append(
                    f"LCN narrative benchmark family mismatch: expected {source_family_id}, found {narrative_family}."
                )

    experiment_lcn_path = resolved_paths.get("experiment_lcn")
    if (
        lcn_path is not None
        and experiment_lcn_path is not None
        and lcn_path.exists()
        and experiment_lcn_path.exists()
        and experiment_lcn_path.read_text(encoding="utf-8") != lcn_path.read_text(encoding="utf-8")
    ):
        errors.append("Experiment input mirror does not match the canonical exported .lcn file.")

    metadata_path = resolved_paths.get("metadata")
    if metadata_path is not None and metadata_path.exists():
        metadata = _validate_json_dict(metadata_path, label="metadata artifact", errors=errors)
        source_family_id = _ensure_string(instance.get("source_family_id"))
        source_instance_name = _ensure_string(instance.get("source_instance_name"))
        if source_family_id is not None and metadata.get("family_id") != source_family_id:
            errors.append(
                f"Metadata family_id mismatch: expected {source_family_id}, found {metadata.get('family_id')}."
            )
        if source_instance_name is not None and metadata.get("instance_name") != source_instance_name:
            errors.append(
                f"Metadata instance_name mismatch: expected {source_instance_name}, found {metadata.get('instance_name')}."
            )
        manifest_controls = instance.get("benchmark_controls") or None
        metadata_controls = metadata.get("benchmark_controls") or None
        if manifest_controls != metadata_controls:
            errors.append("Manifest benchmark_controls entry does not match the metadata artifact.")

    structural_report_path = resolved_paths.get("structural_report")
    stored_report: dict[str, object] = {}
    if structural_report_path is not None and structural_report_path.exists():
        stored_report = _validate_json_dict(structural_report_path, label="structural report", errors=errors)
        if computed_report and stored_report != computed_report:
            errors.append("Stored structural report does not match the recomputed local structural report.")

    scenario_path = resolved_paths.get("scenario")
    if scenario_path is not None and scenario_path.exists() and not scenario_path.read_text(encoding="utf-8").strip():
        errors.append("Scenario markdown is empty.")

    manifest_guidance = instance.get("downstream_algorithm_guidance")
    if computed_guidance and manifest_guidance != computed_guidance:
        errors.append("Instance downstream algorithm guidance does not match the recomputed guidance.")

    return {
        "index": instance_index,
        "lcn_file_name": instance.get("lcn_file_name", ""),
        "source_family_id": instance.get("source_family_id", ""),
        "valid": len(errors) == 0,
        "errors": errors,
        "local_structure": local_summary,
        "computed_structural_report": computed_report,
        "stored_structural_report": stored_report,
        "computed_downstream_algorithm_guidance": computed_guidance,
        "metadata": metadata,
    }


def validate_exported_benchmark(path: str | Path) -> dict[str, object]:
    manifest_path = find_benchmark_manifest_path(path)
    if manifest_path is None:
        raise ValueError(f"Could not find benchmark_manifest.json under {path}")

    benchmark_dir = manifest_path.parent
    errors: list[str] = []
    manifest = _validate_json_dict(manifest_path, label="benchmark manifest", errors=errors)
    _validate_shared_bundle_contract(benchmark_dir, manifest, errors)
    instances_obj = manifest.get("instances", [])
    if not isinstance(instances_obj, list):
        raise ValueError("benchmark_manifest.json must contain an 'instances' list.")

    benchmark_name = _ensure_string(manifest.get("benchmark_name")) or benchmark_dir.name
    if benchmark_name != benchmark_dir.name:
        errors.append(
            f"Manifest benchmark_name mismatch: expected directory name {benchmark_dir.name}, found {benchmark_name}."
        )

    lcn_input_dir = _ensure_string(manifest.get("lcn_input_dir"))
    experiment_input_dir = _ensure_string(manifest.get("experiment_input_dir"))
    if lcn_input_dir is None or not (benchmark_dir / lcn_input_dir).is_dir():
        errors.append("Manifest lcn_input_dir is missing or does not exist.")
    if experiment_input_dir is None or not (benchmark_dir / experiment_input_dir).is_dir():
        errors.append("Manifest experiment_input_dir is missing or does not exist.")

    if manifest.get("instance_count") != len(instances_obj):
        errors.append(
            f"Manifest instance_count mismatch: expected {len(instances_obj)}, found {manifest.get('instance_count')}."
        )

    instance_reports = [
        _validate_exported_instance(benchmark_dir, cast(dict[str, object], instance))
        for instance in instances_obj
        if isinstance(instance, dict)
    ]
    if len(instance_reports) != len(instances_obj):
        errors.append("All manifest instances must be JSON objects.")

    computed_suite_guidance = _aggregate_algorithm_guidance(
        [
            cast(dict[str, object], report["computed_downstream_algorithm_guidance"])
            for report in instance_reports
            if report["computed_downstream_algorithm_guidance"]
        ]
    )
    manifest_suite_guidance = manifest.get("downstream_algorithm_guidance")
    if computed_suite_guidance and manifest_suite_guidance != computed_suite_guidance:
        errors.append("Benchmark-level downstream algorithm guidance does not match the recomputed guidance.")

    recommended_run = manifest.get("recommended_run_experiment")
    if not isinstance(recommended_run, dict):
        errors.append("Manifest recommended_run_experiment entry is missing or invalid.")
    else:
        if recommended_run.get("benchmark") != benchmark_name:
            errors.append("recommended_run_experiment benchmark name does not match benchmark_name.")
        if experiment_input_dir is not None and recommended_run.get("input_dir") != experiment_input_dir:
            errors.append("recommended_run_experiment input_dir does not match experiment_input_dir.")
        if computed_suite_guidance and recommended_run.get("algorithms") != computed_suite_guidance["recommended_algorithms"]:
            errors.append("recommended_run_experiment algorithms do not match the recomputed suite guidance.")

    manifest_family_ids = manifest.get("family_ids", [])
    if isinstance(manifest_family_ids, list):
        computed_family_ids: list[str] = []
        for instance in instances_obj:
            if not isinstance(instance, dict):
                continue
            family_id = _ensure_string(instance.get("source_family_id"))
            if family_id is not None and family_id not in computed_family_ids:
                computed_family_ids.append(family_id)
        if manifest_family_ids != computed_family_ids:
            errors.append(
                f"Manifest family_ids mismatch: expected {computed_family_ids}, found {manifest_family_ids}."
            )

    return {
        "benchmark_root": str(benchmark_dir),
        "benchmark_name": benchmark_name,
        "valid": len(errors) == 0 and all(cast(bool, report["valid"]) for report in instance_reports),
        "errors": errors,
        "instance_count": len(instance_reports),
        "computed_downstream_algorithm_guidance": computed_suite_guidance,
        "instance_reports": instance_reports,
    }


def export_bundles_to_lcn_benchmark_layout(
    *,
    bundles: tuple[BenchmarkArtifactBundle, ...],
    output_root: str | Path,
    benchmark_name: str,
    suite: BenchmarkSuiteSpec | None = None,
) -> Path:
    if not bundles:
        raise ValueError("At least one benchmark bundle is required for compatibility export.")

    sanitized_name = _sanitize_benchmark_name(benchmark_name)
    benchmark_dir = Path(output_root) / sanitized_name
    benchmark_dir.mkdir(parents=True, exist_ok=False)

    lcn_dir = benchmark_dir / "lcn"
    experiment_input_dir = benchmark_dir / "benchmarks" / sanitized_name
    metadata_dir = benchmark_dir / "metadata"
    report_dir = benchmark_dir / "reports"
    scenario_dir = benchmark_dir / "scenarios"
    lcn_dir.mkdir()
    experiment_input_dir.mkdir(parents=True)
    metadata_dir.mkdir()
    report_dir.mkdir()
    scenario_dir.mkdir()

    manifest_instances: list[dict[str, object]] = []
    instance_guidances: list[dict[str, object]] = []
    for index, bundle in enumerate(bundles, start=1):
        stem = f"{sanitized_name}_n{len(bundle.lcn.atoms)}_{index}"
        lcn_file_name = f"{stem}.lcn"
        metadata_file_name = f"{stem}.metadata.json"
        report_file_name = f"{stem}.structural_report.json"
        scenario_file_name = f"{stem}.scenario.md"

        lcn_text = bundle.lcn.to_lcn_text()
        exported_model = LCNModel.from_text(lcn_text, name=stem)
        report = build_structural_report(exported_model)
        guidance = _build_downstream_algorithm_guidance(exported_model)
        write_text(lcn_dir / lcn_file_name, lcn_text)
        write_text(experiment_input_dir / lcn_file_name, lcn_text)
        write_json(metadata_dir / metadata_file_name, bundle.metadata_dict())
        write_json(report_dir / report_file_name, report)
        write_text(scenario_dir / scenario_file_name, bundle.scenario_markdown)
        instance_guidances.append(guidance)

        instance_manifest = {
            "index": index,
            "lcn_file_name": lcn_file_name,
            "lcn_relative_path": str(Path("lcn") / lcn_file_name),
            "experiment_lcn_relative_path": str(Path("benchmarks") / sanitized_name / lcn_file_name),
            "metadata_relative_path": str(Path("metadata") / metadata_file_name),
            "structural_report_relative_path": str(Path("reports") / report_file_name),
            "scenario_relative_path": str(Path("scenarios") / scenario_file_name),
            "source_instance_name": bundle.instance_name,
            "source_family_id": bundle.family_id,
            "num_atoms": len(bundle.lcn.atoms),
            "num_sentences": len(bundle.lcn.sentences),
            "instance_parameters": dict(bundle.instance_parameters),
            "downstream_algorithm_guidance": guidance,
        }
        if bundle.benchmark_controls:
            instance_manifest["benchmark_controls"] = dict(bundle.benchmark_controls)
        manifest_instances.append(instance_manifest)

    suite_guidance = _aggregate_algorithm_guidance(instance_guidances)
    manifest = {
        "export_format": {
            "name": _SHARED_EXPORT_FORMAT,
            "version": _SHARED_EXPORT_VERSION,
            "portable": True,
        },
        "benchmark_name": sanitized_name,
        "benchmark_root": ".",
        "lcn_input_dir": "lcn",
        "experiment_input_dir": str(Path("benchmarks") / sanitized_name),
        "recommended_run_experiment": {
            "input_dir": str(Path("benchmarks") / sanitized_name),
            "benchmark": sanitized_name,
            "algorithms": suite_guidance["recommended_algorithms"],
        },
        "downstream_algorithm_guidance": suite_guidance,
        "entry_points": _build_shared_entry_points(cast(list[str], suite_guidance["recommended_algorithms"])),
        "documentation": {
            "shared_readme": _shared_readme_relative_path(),
        },
        "instance_count": len(manifest_instances),
        "family_ids": list(dict.fromkeys(bundle.family_id for bundle in bundles)),
        "instances": manifest_instances,
    }
    if suite is not None:
        manifest["suite_id"] = suite.suite_id
        manifest["suite_title"] = suite.title
        manifest["suite_description"] = suite.description
        if suite.problem_category:
            manifest["problem_category"] = dict(suite.problem_category)
    write_json(benchmark_dir / "benchmark_manifest.json", manifest)
    _write_portable_runner(benchmark_dir)
    write_text(
        benchmark_dir / _shared_readme_relative_path(),
        _build_shared_benchmark_readme(
            benchmark_name=sanitized_name,
            suite_guidance=suite_guidance,
            manifest_instances=manifest_instances,
        ),
    )
    return benchmark_dir


def compare_path_with_downstream_lcn(
    path: str | Path,
    *,
    lcn_source_root: str | Path | None = None,
    python_executable: str | Path | None = None,
) -> dict[str, object]:
    target_path = Path(path)
    if not target_path.exists():
        raise FileNotFoundError(f"Path does not exist: {target_path}")

    resolved_source_root = Path(lcn_source_root) if lcn_source_root is not None else _default_lcn_source_root()
    if resolved_source_root is None or not resolved_source_root.exists():
        raise ValueError(
            "A valid codes/LCN source root is required. Pass --lcn-source-root or place the repository at ../codes/LCN."
        )

    resolved_python = str(python_executable) if python_executable is not None else sys.executable
    if target_path.is_file():
        lcn_paths = [target_path]
        mode = "file"
    else:
        manifest_path = target_path / "benchmark_manifest.json"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            lcn_paths = [target_path / instance["lcn_relative_path"] for instance in manifest["instances"]]
        else:
            lcn_paths = sorted(target_path.rglob("*.lcn"))
        mode = "directory"
        if not lcn_paths:
            raise ValueError(f"No .lcn files found under {target_path}")

    instance_reports: list[dict[str, object]] = []
    for lcn_path in lcn_paths:
        model = LCNModel.from_text(lcn_path.read_text(encoding="utf-8"), name=lcn_path.stem)
        local_summary = _build_local_compatibility_summary(model)
        downstream_summary = _probe_downstream_lcn(
            lcn_path,
            lcn_source_root=resolved_source_root,
            python_executable=resolved_python,
        )
        differences = _build_differences(local_summary, downstream_summary)
        instance_reports.append(
            {
                "path": str(lcn_path),
                "compatible": len(differences) == 0,
                "local": local_summary,
                "downstream": downstream_summary,
                "differences": differences,
            }
        )

    return {
        "target_path": str(target_path),
        "mode": mode,
        "python_executable": resolved_python,
        "lcn_source_root": str(resolved_source_root),
        "compatible": all(report["compatible"] for report in instance_reports),
        "instance_reports": instance_reports,
    }


__all__ = [
    "compare_path_with_downstream_lcn",
    "export_bundles_to_lcn_benchmark_layout",
    "validate_exported_benchmark",
]