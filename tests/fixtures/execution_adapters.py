from __future__ import annotations

from lcn_chain_graph.execution import ExecutionSubproblem


def counting_hook(subproblem: ExecutionSubproblem, *, note: str = "") -> dict[str, object]:
    diagnostics = [f"python-callable adapter executed for {subproblem.identifier}"]
    if note:
        diagnostics.append(f"note={note}")
    return {
        "status": "executed",
        "diagnostics": diagnostics,
        "payload": {
            "adapter": "counting_hook",
            "scope_size": len(subproblem.scope),
            "sentence_count": len(subproblem.sentences),
            "note": note,
        },
    }