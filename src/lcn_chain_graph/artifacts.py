from __future__ import annotations

import json
from pathlib import Path

from lcn_chain_graph.benchmark_family import BenchmarkArtifactBundle, BenchmarkSuiteSpec


def write_json(path: str | Path | None, payload: object) -> None:
    text = json.dumps(payload, indent=2) + "\n"
    if path is None:
        print(text)
        return
    Path(path).write_text(text, encoding="utf-8")


def write_text(path: str | Path | None, text: str) -> None:
    if path is None:
        print(text)
        return
    Path(path).write_text(text, encoding="utf-8")


def export_benchmark_bundle(bundle: BenchmarkArtifactBundle, output_root: str | Path) -> Path:
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)

    instance_dir = root / bundle.instance_name
    instance_dir.mkdir(parents=True, exist_ok=False)

    write_text(instance_dir / "model.lcn", bundle.lcn.to_lcn_text())
    write_json(instance_dir / "graph.json", bundle.graph.to_dict())
    write_json(instance_dir / "decomposition.json", bundle.decomposition.to_dict())
    write_json(instance_dir / "skeleton.json", bundle.skeleton.to_dict())
    write_text(instance_dir / "scenario.md", bundle.scenario_markdown)

    metadata = bundle.metadata_dict()
    metadata["artifact_files"] = {
        "model_lcn": "model.lcn",
        "graph_json": "graph.json",
        "decomposition_json": "decomposition.json",
        "skeleton_json": "skeleton.json",
        "scenario_markdown": "scenario.md",
        "metadata_json": "metadata.json",
    }
    write_json(instance_dir / "metadata.json", metadata)
    return instance_dir


def export_benchmark_bundles(
    bundles: tuple[BenchmarkArtifactBundle, ...],
    output_root: str | Path,
) -> tuple[Path, ...]:
    return tuple(export_benchmark_bundle(bundle, output_root) for bundle in bundles)


def build_export_manifest(
    family_id: str,
    bundles: tuple[BenchmarkArtifactBundle, ...],
    instance_dirs: tuple[Path, ...],
) -> dict[str, object]:
    return {
        "family_id": family_id,
        "instance_directories": [str(path) for path in instance_dirs],
        "instances": [bundle.metadata_dict() for bundle in bundles],
    }


def build_suite_manifest(
    suite: BenchmarkSuiteSpec,
    bundles: tuple[BenchmarkArtifactBundle, ...],
    instance_dirs: tuple[Path, ...],
) -> dict[str, object]:
    manifest: dict[str, object] = {
        "suite_id": suite.suite_id,
        "title": suite.title,
        "description": suite.description,
        "family_ids": list(suite.family_ids()),
        "instance_directories": [str(path) for path in instance_dirs],
        "instances": [bundle.metadata_dict() for bundle in bundles],
    }
    if suite.problem_category:
        manifest["problem_category"] = dict(suite.problem_category)
    return manifest


def export_benchmark_suite(suite: BenchmarkSuiteSpec, output_root: str | Path) -> Path:
    root = Path(output_root) / suite.suite_id
    root.mkdir(parents=True, exist_ok=False)

    bundles = suite.instantiate()
    instance_dirs = export_benchmark_bundles(bundles, root)
    write_json(root / "suite_manifest.json", build_suite_manifest(suite, bundles, instance_dirs))
    return root
