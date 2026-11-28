from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import cast

from lcn_chain_graph.artifacts import (
    build_export_manifest,
    export_benchmark_bundles,
    export_benchmark_suite,
    write_json,
    write_text,
)
from lcn_chain_graph.benchmark_family import (
    BenchmarkArtifactBundle,
    get_benchmark_family,
    get_benchmark_suite,
    list_benchmark_family_summaries,
)
from lcn_chain_graph.converters import chain_graph_to_lcn
from lcn_chain_graph.decomposition import LCNDecomposition
from lcn_chain_graph.execution import ExperimentalExecutionRunner, get_experimental_execution_hook, list_experimental_execution_hooks
from lcn_chain_graph.generator import ChainGraphGenerator
from lcn_chain_graph.inference_skeleton import InferenceSkeletonBuilder
from lcn_chain_graph.interoperability import compare_path_with_downstream_lcn, export_bundles_to_lcn_benchmark_layout
from lcn_chain_graph.interoperability import validate_exported_benchmark
from lcn_chain_graph.lcn import LCNModel
from lcn_chain_graph.parameterization import IntervalParameterizer
from lcn_chain_graph.problem_verifier import build_problem_verification_report
from lcn_chain_graph.reports import build_structural_report
from lcn_chain_graph.supreme_court import build_supreme_court_source_verification_report


def _parse_instance_parameter_value(raw_value: str) -> object:
    lowered = raw_value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    try:
        return int(raw_value)
    except ValueError:
        pass
    try:
        return float(raw_value)
    except ValueError:
        return raw_value


def _parse_instance_parameters(raw_items: list[str]) -> dict[str, object]:
    parameters: dict[str, object] = {}
    for raw_item in raw_items:
        key, separator, value = raw_item.partition("=")
        if separator == "" or not key or value == "":
            raise ValueError("--instance-parameter must use key=value")
        parameters[key] = _parse_instance_parameter_value(value)
    return parameters


def _generate_command(args: argparse.Namespace) -> int:
    generator = ChainGraphGenerator(seed=args.seed)
    graph = generator.generate(
        num_nodes=args.num_nodes,
        min_component_size=args.min_component_size,
        max_component_size=args.max_component_size,
        component_edge_prob=args.component_edge_prob,
        undirected_density=args.undirected_density,
        prefix=args.prefix,
        name=args.name,
        max_parent_components=args.max_parent_components,
        parent_window=args.parent_window,
    )
    model = chain_graph_to_lcn(
        graph,
        name=args.name,
        parameterizer=IntervalParameterizer(seed=args.seed),
    )
    decomposition = LCNDecomposition.from_lcn(model)
    skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)

    if args.output_lcn is not None:
        write_text(args.output_lcn, model.to_lcn_text())
    if args.output_graph_json is not None:
        write_json(args.output_graph_json, graph.to_dict())
    if args.output_skeleton_json is not None:
        write_json(
            args.output_skeleton_json,
            {
                "graph": graph.to_dict(),
                "decomposition": decomposition.to_dict(),
                "skeleton": skeleton.to_dict(),
            },
        )
    if args.output_lcn is None and args.output_graph_json is None and args.output_skeleton_json is None:
        write_json(
            None,
            {
                "graph": graph.to_dict(),
                "decomposition": decomposition.to_dict(),
                "skeleton": skeleton.to_dict(),
                "lcn_text": model.to_lcn_text(include_comments=False),
            },
        )
    return 0


def _inspect_lcn_command(args: argparse.Namespace) -> int:
    text = Path(args.path).read_text(encoding="utf-8")
    model = LCNModel.from_text(text, name=Path(args.path).stem)
    structure = model.derive_structure()
    payload: dict[str, object] = {
        "lcn_name": model.name,
        "num_atoms": len(model.atoms),
        "num_sentences": len(model.sentences),
        "structure": structure.to_dict(),
    }
    if structure.is_chain_graph():
        payload["decomposition"] = LCNDecomposition.from_lcn(model).to_dict()
    write_json(args.output_json, payload)
    return 0


def _build_skeleton_command(args: argparse.Namespace) -> int:
    text = Path(args.path).read_text(encoding="utf-8")
    model = LCNModel.from_text(text, name=Path(args.path).stem)
    decomposition = LCNDecomposition.from_lcn(model)
    skeleton = InferenceSkeletonBuilder.from_decomposition(decomposition)
    write_json(
        args.output_json,
        {
            "decomposition": decomposition.to_dict(),
            "skeleton": skeleton.to_dict(),
        },
    )
    return 0


def _generate_family_command(args: argparse.Namespace) -> int:
    if args.count < 1:
        raise ValueError("--count must be at least 1")
    if args.count > 1 and args.instance_name is not None:
        raise ValueError("--instance-name can only be used when --count is 1")

    family = get_benchmark_family(args.family_id)
    seed = family.default_seed if args.seed is None else args.seed
    instance_parameters = _parse_instance_parameters(args.instance_parameter)
    bundles: tuple[BenchmarkArtifactBundle, ...]

    if args.count == 1:
        bundles = (
            family.instantiate(
                seed=seed,
                instance_name=args.instance_name,
                instance_parameters=instance_parameters,
            ),
        )
    else:
        bundles = family.instantiate_batch(
            count=args.count,
            seed=seed,
            name_prefix=args.name_prefix,
            instance_parameters=instance_parameters,
        )

    instance_dirs = export_benchmark_bundles(bundles, args.output_dir)
    manifest = build_export_manifest(family.family_id, bundles, instance_dirs)
    write_json(args.output_json, manifest)
    return 0


def _list_families_command(args: argparse.Namespace) -> int:
    payload: dict[str, object] = {
        "families": [summary.to_dict() for summary in list_benchmark_family_summaries()],
    }
    write_json(args.output_json, payload)
    return 0


def _generate_suite_command(args: argparse.Namespace) -> int:
    suite = get_benchmark_suite(args.suite_id)
    suite_dir = export_benchmark_suite(suite, args.output_dir)
    if args.output_json is not None:
        payload = json.loads((suite_dir / "suite_manifest.json").read_text(encoding="utf-8"))
        write_json(args.output_json, payload)
    return 0


def _structural_report_command(args: argparse.Namespace) -> int:
    text = Path(args.path).read_text(encoding="utf-8")
    model = LCNModel.from_text(text, name=Path(args.path).stem)
    write_json(args.output_json, build_structural_report(model))
    return 0


def _verify_problem_command(args: argparse.Namespace) -> int:
    text = Path(args.path).read_text(encoding="utf-8")
    model = LCNModel.from_text(text, name=Path(args.path).stem)
    payload = build_problem_verification_report(
        model,
        exact_max_atoms=args.exact_max_atoms,
        tolerance=args.tolerance,
    )
    write_json(args.output_json, payload)
    assignment_report = cast(dict[str, object], payload["assignment_verification"])
    exact_validation = cast(dict[str, object], payload["exact_validation"])
    assignment_ok = bool(assignment_report["all_sentence_assignments_valid"])
    exact_status = str(exact_validation["status"])
    return 0 if assignment_ok and exact_status != "failed" else 1


def _verify_supreme_court_source_command(args: argparse.Namespace) -> int:
    payload = build_supreme_court_source_verification_report(
        data_dir=args.data_dir,
        parameter_source=args.parameter_source,
        artifact_dir=args.artifact_dir,
    )
    write_json(args.output_json, payload)
    return 0 if payload["valid"] else 1


def _export_lcn_benchmark_command(args: argparse.Namespace) -> int:
    bundles: tuple[BenchmarkArtifactBundle, ...]
    suite = None
    if args.suite_id is not None and (
        args.seed is not None
        or args.count != 1
        or args.instance_name is not None
        or args.name_prefix is not None
        or args.instance_parameter
    ):
        raise ValueError("Suite export does not accept seed, count, instance-name, name-prefix, or instance-parameter overrides.")

    if args.family_id is not None:
        family = get_benchmark_family(args.family_id)
        seed = family.default_seed if args.seed is None else args.seed
        instance_parameters = _parse_instance_parameters(args.instance_parameter)
        if args.count < 1:
            raise ValueError("--count must be at least 1")
        if args.count > 1 and args.instance_name is not None:
            raise ValueError("--instance-name can only be used when --count is 1")
        if args.count == 1:
            bundles = (
                family.instantiate(
                    seed=seed,
                    instance_name=args.instance_name,
                    instance_parameters=instance_parameters,
                ),
            )
        else:
            bundles = family.instantiate_batch(
                count=args.count,
                seed=seed,
                name_prefix=args.name_prefix,
                instance_parameters=instance_parameters,
            )
        benchmark_name = args.benchmark_name or family.family_id
    else:
        suite = get_benchmark_suite(args.suite_id)
        bundles = suite.instantiate()
        benchmark_name = args.benchmark_name or suite.suite_id

    benchmark_dir = export_bundles_to_lcn_benchmark_layout(
        bundles=bundles,
        output_root=args.output_dir,
        benchmark_name=benchmark_name,
        suite=suite,
    )
    if args.output_json is not None:
        payload = json.loads((benchmark_dir / "benchmark_manifest.json").read_text(encoding="utf-8"))
        write_json(args.output_json, payload)
    return 0


def _check_lcn_compatibility_command(args: argparse.Namespace) -> int:
    payload = compare_path_with_downstream_lcn(
        args.path,
        lcn_source_root=args.lcn_source_root,
        python_executable=args.python_executable,
    )
    write_json(args.output_json, payload)
    return 0 if payload["compatible"] else 1


def _validate_benchmark_export_command(args: argparse.Namespace) -> int:
    payload = validate_exported_benchmark(args.path)
    write_json(args.output_json, payload)
    return 0 if payload["valid"] else 1


def _experimental_execution_command(args: argparse.Namespace) -> int:
    if args.hook == "python-callable" and not args.callable_path:
        raise ValueError("The 'python-callable' execution hook requires --callable-path.")
    if args.hook != "python-callable" and (args.callable_path or args.hook_parameter):
        raise ValueError("--callable-path and --hook-parameter are only valid with --hook python-callable.")

    text = Path(args.path).read_text(encoding="utf-8")
    model = LCNModel.from_text(text, name=Path(args.path).stem)
    runner = ExperimentalExecutionRunner.from_lcn(model)
    hook = get_experimental_execution_hook(
        args.hook,
        max_scope_size=args.max_scope_size,
        callable_path=args.callable_path,
        hook_parameters=_parse_instance_parameters(args.hook_parameter),
    )
    hook_name = args.hook if args.callable_path is None else f"{args.hook}:{args.callable_path}"
    summary = runner.run(hook=hook, hook_name=hook_name)
    payload = summary.to_dict()
    write_json(args.output_json, payload)
    return 0 if all(result.status != "failed" for result in summary.subproblem_results) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Chain graph and LCN tooling.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate", help="Generate a chain graph and scaffold an LCN.")
    generate.add_argument("--name", default="generated_lcn_chain_graph")
    generate.add_argument("--num-nodes", type=int, default=8)
    generate.add_argument("--seed", type=int, default=42)
    generate.add_argument("--prefix", default="X")
    generate.add_argument("--min-component-size", type=int, default=1)
    generate.add_argument("--max-component-size", type=int, default=3)
    generate.add_argument("--component-edge-prob", type=float, default=0.45)
    generate.add_argument("--undirected-density", type=float, default=0.8)
    generate.add_argument("--max-parent-components", type=int, default=None,
                          help="cap on parent components per component (bounds the width)")
    generate.add_argument("--parent-window", type=int, default=None,
                          help="draw parents only from the last W components")
    generate.add_argument("--output-lcn")
    generate.add_argument("--output-graph-json")
    generate.add_argument("--output-skeleton-json")
    generate.set_defaults(func=_generate_command)

    inspect = subparsers.add_parser("inspect-lcn", help="Parse an LCN file and derive its structure.")
    inspect.add_argument("path")
    inspect.add_argument("--output-json")
    inspect.set_defaults(func=_inspect_lcn_command)

    skeleton = subparsers.add_parser("build-skeleton", help="Build a decomposition and inference skeleton from an LCN file.")
    skeleton.add_argument("path")
    skeleton.add_argument("--output-json")
    skeleton.set_defaults(func=_build_skeleton_command)

    generate_family = subparsers.add_parser(
        "generate-family",
        help="Generate one or more benchmark-family instances with the standard artifact layout.",
    )
    generate_family.add_argument("family_id")
    generate_family.add_argument("--output-dir", required=True)
    generate_family.add_argument("--seed", type=int)
    generate_family.add_argument("--count", type=int, default=1)
    generate_family.add_argument("--instance-name")
    generate_family.add_argument("--name-prefix")
    generate_family.add_argument("--instance-parameter", action="append", default=[])
    generate_family.add_argument("--output-json")
    generate_family.set_defaults(func=_generate_family_command)

    list_families = subparsers.add_parser("list-families", help="List registered benchmark families.")
    list_families.add_argument("--output-json")
    list_families.set_defaults(func=_list_families_command)

    generate_suite = subparsers.add_parser(
        "generate-suite",
        help="Generate a registered benchmark suite with paper-ready artifact manifests.",
    )
    generate_suite.add_argument("suite_id")
    generate_suite.add_argument("--output-dir", required=True)
    generate_suite.add_argument("--output-json")
    generate_suite.set_defaults(func=_generate_suite_command)

    structural_report = subparsers.add_parser(
        "structural-report",
        help="Summarize decomposition width and scope statistics for an LCN artifact.",
    )
    structural_report.add_argument("path")
    structural_report.add_argument("--output-json")
    structural_report.set_defaults(func=_structural_report_command)

    verify_problem = subparsers.add_parser(
        "verify-problem",
        help="Verify chain-graph structure, decomposition assignments, and small-model exact truth-table agreement.",
    )
    verify_problem.add_argument("path")
    verify_problem.add_argument("--exact-max-atoms", type=int, default=10)
    verify_problem.add_argument("--tolerance", type=float, default=1e-9)
    verify_problem.add_argument("--output-json")
    verify_problem.set_defaults(func=_verify_problem_command)

    verify_supreme_court_source = subparsers.add_parser(
        "verify-supreme-court-source",
        help=(
            "Verify the Supreme Court source-data path, learned-graph artifacts, and parameter schema "
            "for a requested parameter source."
        ),
    )
    verify_supreme_court_source.add_argument("--data-dir")
    verify_supreme_court_source.add_argument("--parameter-source", default="hiton")
    verify_supreme_court_source.add_argument("--artifact-dir")
    verify_supreme_court_source.add_argument("--output-json")
    verify_supreme_court_source.set_defaults(func=_verify_supreme_court_source_command)

    export_lcn_benchmark = subparsers.add_parser(
        "export-lcn-benchmark",
        help="Export benchmark instances into a codes/LCN-friendly benchmark directory.",
    )
    export_selection = export_lcn_benchmark.add_mutually_exclusive_group(required=True)
    export_selection.add_argument("--family-id")
    export_selection.add_argument("--suite-id")
    export_lcn_benchmark.add_argument("--output-dir", required=True)
    export_lcn_benchmark.add_argument("--benchmark-name")
    export_lcn_benchmark.add_argument("--seed", type=int)
    export_lcn_benchmark.add_argument("--count", type=int, default=1)
    export_lcn_benchmark.add_argument("--instance-name")
    export_lcn_benchmark.add_argument("--name-prefix")
    export_lcn_benchmark.add_argument("--instance-parameter", action="append", default=[])
    export_lcn_benchmark.add_argument("--output-json")
    export_lcn_benchmark.set_defaults(func=_export_lcn_benchmark_command)

    check_compatibility = subparsers.add_parser(
        "check-lcn-compatibility",
        help="Compare local structure analysis against a downstream codes/LCN parser.",
    )
    check_compatibility.add_argument("path")
    check_compatibility.add_argument("--lcn-source-root")
    check_compatibility.add_argument("--python-executable")
    check_compatibility.add_argument("--output-json")
    check_compatibility.set_defaults(func=_check_lcn_compatibility_command)

    validate_export = subparsers.add_parser(
        "validate-benchmark-export",
        help="Validate a codes/LCN-style benchmark export using local chain-graph and decomposition checks.",
    )
    validate_export.add_argument("path")
    validate_export.add_argument("--output-json")
    validate_export.set_defaults(func=_validate_benchmark_export_command)

    experimental_execution = subparsers.add_parser(
        "experimental-execution",
        help="Run an experimental execution hook over local decomposition subproblems.",
    )
    experimental_execution.add_argument("path")
    experimental_execution.add_argument(
        "--hook",
        choices=list_experimental_execution_hooks(),
        default="dry-run",
    )
    experimental_execution.add_argument("--callable-path")
    experimental_execution.add_argument("--hook-parameter", action="append", default=[])
    experimental_execution.add_argument("--max-scope-size", type=int, default=10)
    experimental_execution.add_argument("--output-json")
    experimental_execution.set_defaults(func=_experimental_execution_command)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
