from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import json
from pathlib import Path
import sys
from typing import cast


def _normalize_edges_directed(structure) -> list[list[str]]:
    directed_edges = structure.directed_edges() if callable(getattr(structure, "directed_edges", None)) else structure.directed_edges
    return sorted([[source, target] for source, target in directed_edges])


def _normalize_edges_undirected(structure) -> list[list[str]]:
    undirected_edges = structure.undirected_edges() if callable(getattr(structure, "undirected_edges", None)) else structure.undirected_edges
    return sorted([sorted([left, right]) for left, right in undirected_edges])


def _normalize_component_label(label: str) -> tuple[str, ...]:
    parts = tuple(sorted(part for part in label.split("-") if part))
    return parts


def _child_atoms_sort_key(item: dict[str, object]) -> tuple[str, ...]:
    return tuple(cast(list[str], item["child_atoms"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Probe a downstream codes/LCN parser and emit normalized structure JSON.")
    parser.add_argument("--lcn-source-root", required=True)
    parser.add_argument("--input-path", required=True)
    args = parser.parse_args(argv)

    source_root = Path(args.lcn_source_root)
    input_path = Path(args.input_path)
    sys.path.insert(0, str(source_root))

    captured_output = io.StringIO()
    with contextlib.redirect_stdout(captured_output):
        LCN = importlib.import_module("lcn.core.model").LCN

        model = LCN()
        ok = model.from_lcn(str(input_path), lmc=False)
        if ok is False:
            raise RuntimeError(f"Downstream parser returned False for {input_path}")
        structure = model.build_structure_graph()
        model.simplify_structure_graph()
        is_chain_graph = model.is_chain_graph()
        families = []
        if is_chain_graph:
            for family in model.process_chain_graph():
                child_atoms = _normalize_component_label(family["child"])
                parent_components = tuple(sorted(_normalize_component_label(parent) for parent in family["parents"]))
                scope_atoms = tuple(sorted({atom for component in (child_atoms,) + parent_components for atom in component}))
                families.append(
                    {
                        "child_atoms": list(child_atoms),
                        "parent_components": [list(component) for component in parent_components],
                        "scope_atoms": list(scope_atoms),
                        "sentence_labels": sorted(family["sentences"]),
                    }
                )

    payload = {
        "num_atoms": len(model.atoms),
        "num_sentences": len(model.sentences),
        "directed_edges": _normalize_edges_directed(structure),
        "undirected_edges": _normalize_edges_undirected(structure),
        "is_chain_graph": is_chain_graph,
        "families": sorted(families, key=_child_atoms_sort_key),
    }
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())