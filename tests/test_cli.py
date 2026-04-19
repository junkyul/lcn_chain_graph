from __future__ import annotations

from pathlib import Path

import pytest

from lcn_chain_graph.cli import main


def test_cli_generate_inspect_and_build_skeleton(tmp_path: Path) -> None:
    output_lcn = tmp_path / "generated_demo.lcn"
    output_graph = tmp_path / "generated_graph.json"
    output_bundle = tmp_path / "generated_bundle.json"
    output_inspect = tmp_path / "inspect.json"
    output_skeleton = tmp_path / "skeleton.json"

    assert (
        main(
            [
                "generate",
                "--name",
                "cli_demo",
                "--num-nodes",
                "6",
                "--seed",
                "13",
                "--output-lcn",
                str(output_lcn),
                "--output-graph-json",
                str(output_graph),
                "--output-skeleton-json",
                str(output_bundle),
            ]
        )
        == 0
    )

    assert output_lcn.exists()
    assert output_graph.exists()
    assert output_bundle.exists()

    assert main(["inspect-lcn", str(output_lcn), "--output-json", str(output_inspect)]) == 0
    assert main(["build-skeleton", str(output_lcn), "--output-json", str(output_skeleton)]) == 0

    assert output_inspect.exists()
    assert output_skeleton.exists()


def test_cli_invalid_input_raises_non_success_exception(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.lcn"

    with pytest.raises(FileNotFoundError):
        main(["inspect-lcn", str(missing_path)])
