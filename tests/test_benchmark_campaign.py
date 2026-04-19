from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from lcn_chain_graph.cli import main
from lcn_chain_graph.benchmark_campaign import discover_downstream_algorithms


def test_discover_downstream_algorithms_reads_literal_registry() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    algorithms = discover_downstream_algorithms(repo_root / "tests" / "fixtures" / "fake_downstream_lcn")

    assert algorithms == [
        "exact",
        "ariel",
        "ibp",
        "ijgp",
        "ijgp_e",
        "ijgp_cp",
        "ijgp_cm",
        "ccte",
        "ccte_e",
        "ccte_cp",
        "ccte_cm",
        "approxlp",
    ]


def test_run_benchmark_campaign_writes_summary_and_logs(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    export_root = tmp_path / "exports"
    campaign_root = tmp_path / "campaign"

    assert (
        main(
            [
                "export-lcn-benchmark",
                "--family-id",
                "alarm_response",
                "--output-dir",
                str(export_root),
                "--benchmark-name",
                "alarm_campaign_fixture",
                "--seed",
                "112",
            ]
        )
        == 0
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(repo_root / "scripts" / "run_benchmark_campaign.py"),
            str(export_root),
            "--lcn-source-root",
            str(repo_root / "tests" / "fixtures" / "fake_downstream_lcn"),
            "--runner-script",
            str(repo_root / "tests" / "fixtures" / "fake_benchmark_runner.py"),
            "--output-dir",
            str(campaign_root),
            "--time-limit",
            "3",
            "--verbosity",
            "0",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr

    summary = json.loads((campaign_root / "summary.json").read_text(encoding="utf-8"))
    markdown = (campaign_root / "summary.md").read_text(encoding="utf-8")
    validation = json.loads(
        (campaign_root / "validation" / "alarm_campaign_fixture.validation.json").read_text(encoding="utf-8")
    )

    assert summary["benchmark_count"] == 1
    assert summary["run_count"] == 12
    assert summary["aggregate"]["run_status_counts"]["completed"] >= 1
    assert summary["aggregate"]["run_status_counts"]["completed_with_timeouts"] >= 1
    assert summary["aggregate"]["run_status_counts"]["completed_with_errors"] >= 1
    assert validation["valid"] is True
    assert "| alarm_campaign_fixture | ariel | completed |" in markdown
    assert "| alarm_campaign_fixture | ibp | completed_with_timeouts |" in markdown
    assert "| alarm_campaign_fixture | approxlp | completed_with_errors |" in markdown

    ariel_summary = json.loads((campaign_root / "logs" / "alarm_campaign_fixture" / "ariel.summary.json").read_text(encoding="utf-8"))
    ibp_summary = json.loads((campaign_root / "logs" / "alarm_campaign_fixture" / "ibp.summary.json").read_text(encoding="utf-8"))
    approxlp_summary = json.loads(
        (campaign_root / "logs" / "alarm_campaign_fixture" / "approxlp.summary.json").read_text(encoding="utf-8")
    )

    assert ariel_summary["result_summary"]["status_counts"] == {"ok": 1}
    assert ibp_summary["result_summary"]["status_counts"] == {"timeout": 1}
    assert approxlp_summary["result_summary"]["status_counts"] == {"error": 1}