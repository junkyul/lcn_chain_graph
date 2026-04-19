from __future__ import annotations

import csv
import json
from pathlib import Path

from lcn_chain_graph.cli import main
from lcn_chain_graph.supreme_court import (
    SUPREME_COURT_JUSTICES,
    SupremeCourtJudicialPowerArtifacts,
    build_supreme_court_source_verification_report,
)


FAKE_SUPREME_COURT_EDGES = (
    ("WHRehnquist", "SDOConnor"),
    ("WHRehnquist", "AScalia"),
    ("WHRehnquist", "AMKennedy"),
    ("WHRehnquist", "CThomas"),
    ("JPStevens", "DHSouter"),
    ("JPStevens", "RBGinsburg"),
    ("JPStevens", "SGBreyer"),
    ("SDOConnor", "AMKennedy"),
    ("SDOConnor", "DHSouter"),
    ("SDOConnor", "SGBreyer"),
    ("AScalia", "AMKennedy"),
    ("AScalia", "CThomas"),
    ("AMKennedy", "DHSouter"),
    ("AMKennedy", "CThomas"),
    ("AMKennedy", "RBGinsburg"),
    ("DHSouter", "RBGinsburg"),
    ("DHSouter", "SGBreyer"),
    ("RBGinsburg", "SGBreyer"),
)


def _fake_shifted_fit_vector(shift: float) -> dict[str, float]:
    values: dict[str, float] = {}
    for index in range(1, 10):
        values[f"h_Y{index}"] = (index - 5) * 0.08 + shift
        values[f"gamma_Y{index}"] = (index - 5) * 0.02 - shift / 2.0

    for left_code, right_code in FAKE_SUPREME_COURT_EDGES:
        left_index = _justice_index(left_code)
        right_index = _justice_index(right_code)
        values[f"k_Y{left_index}.Y{right_index}"] = 0.11 + 0.01 * left_index + 0.005 * right_index + shift
    return values


def _fake_bootstrap_vectors(shift: float = 0.0) -> tuple[dict[str, float], ...]:
    base = _fake_shifted_fit_vector(shift)
    offsets = (-0.03, 0.0, 0.03)
    samples = []
    for offset in offsets:
        sample = {}
        for name, value in base.items():
            sample[name] = value + offset
        samples.append(sample)
    return tuple(samples)


def _fake_artifacts(
    *,
    parameter_source: str = "hiton",
    missing_parameter: str | None = None,
) -> SupremeCourtJudicialPowerArtifacts:
    shift = 0.0 if parameter_source == "hiton" else 0.02
    fit = _fake_shifted_fit_vector(shift)
    bootstrap = _fake_bootstrap_vectors(shift)
    if missing_parameter is not None:
        fit.pop(missing_parameter)
        bootstrap = tuple(
            {name: value for name, value in sample.items() if name != missing_parameter}
            for sample in bootstrap
        )

    edges: tuple[tuple[str, str], ...] = FAKE_SUPREME_COURT_EDGES
    if parameter_source == "xmrf":
        edges = FAKE_SUPREME_COURT_EDGES + (("JPStevens", "SDOConnor"),)
        fit["k_Y2.Y3"] = 0.19
        bootstrap = tuple(
            {
                **sample,
                "k_Y2.Y3": 0.19 + 0.01 * index,
            }
            for index, sample in enumerate(bootstrap)
        )
    return SupremeCourtJudicialPowerArtifacts(
        edges=edges,
        fit=fit,
        bootstrap=bootstrap,
        parameter_source=parameter_source,
    )


def _justice_index(code: str) -> int:
    order = {
        "WHRehnquist": 1,
        "JPStevens": 2,
        "SDOConnor": 3,
        "AScalia": 4,
        "AMKennedy": 5,
        "DHSouter": 6,
        "CThomas": 7,
        "RBGinsburg": 8,
        "SGBreyer": 9,
    }
    return order[code]


def _write_longdata_csv(path: Path) -> None:
    issue_rows = (
        (1, 231),
        (2, 161),
        (8, 145),
        (9, 133),
        (14, 223),
    )
    columns = ["case.issue", *[justice.code for justice in SUPREME_COURT_JUSTICES]]
    row_index = 0
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for issue_id, count in issue_rows:
            for _ in range(count):
                row = {"case.issue": str(issue_id)}
                for justice in SUPREME_COURT_JUSTICES:
                    row[justice.code] = "1" if (row_index + justice.y_index) % 2 == 0 else "2"
                writer.writerow(row)
                row_index += 1


def _write_adjacency_csv(path: Path, edges: tuple[tuple[str, str], ...]) -> None:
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


def _write_hiton_placeholders(data_dir: Path) -> None:
    _write_adjacency_csv(data_dir / "supreme_hiton_adj.csv", FAKE_SUPREME_COURT_EDGES)
    (data_dir / "supreme_hiton_fit9.RData").write_text("placeholder\n", encoding="utf-8")
    (data_dir / "supreme_hiton_boot9.RData").write_text("placeholder\n", encoding="utf-8")


def _write_xmrf_placeholders(artifact_dir: Path) -> None:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    _write_adjacency_csv(artifact_dir / "supreme_xmrf_issue9_adj.csv", FAKE_SUPREME_COURT_EDGES)
    (artifact_dir / "supreme_xmrf_issue9_fit.json").write_text("{}\n", encoding="utf-8")
    (artifact_dir / "supreme_xmrf_issue9_boot.json").write_text("{}\n", encoding="utf-8")
    (artifact_dir / "supreme_xmrf_issue9_metadata.json").write_text("{}\n", encoding="utf-8")


def test_build_supreme_court_source_verification_report_for_hiton(monkeypatch, tmp_path: Path) -> None:
    data_dir = tmp_path / "Data"
    data_dir.mkdir()
    _write_longdata_csv(data_dir / "longdata.csv")
    _write_hiton_placeholders(data_dir)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source=parameter_source or "hiton"
        ),
    )

    report = build_supreme_court_source_verification_report(
        data_dir=data_dir,
        parameter_source="bnlearn_hiton",
    )

    assert report["valid"] is True
    assert report["parameter_source"] == "hiton"
    assert report["artifact_files"]["all_expected_files_present"] is True
    assert report["data_verification"]["total_cases"] == 893
    assert report["data_verification"]["focus_issue_counts"]["1"]["observed"] == 231
    assert report["data_verification"]["focus_issue_counts"]["9"]["matches_expected"] is True
    assert report["graph_verification"]["edge_count"] == 18
    assert report["graph_verification"]["connected_all_justices"] is True
    assert report["parameter_verification"]["matches_requested_source"] is True
    assert report["parameter_verification"]["missing_required_parameters"] == []
    assert report["parameter_verification"]["bootstrap_sample_count"] == 3


def test_build_supreme_court_source_verification_report_flags_missing_parameter(
    monkeypatch,
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "Data"
    data_dir.mkdir()
    _write_longdata_csv(data_dir / "longdata.csv")
    _write_hiton_placeholders(data_dir)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source=parameter_source or "hiton",
            missing_parameter="gamma_Y9",
        ),
    )

    report = build_supreme_court_source_verification_report(data_dir=data_dir, parameter_source="hiton")

    assert report["valid"] is False
    assert "gamma_Y9" in report["parameter_verification"]["missing_required_parameters"]
    assert report["parameter_verification"]["all_bootstrap_samples_match_fit_schema"] is True


def test_build_supreme_court_source_verification_report_for_xmrf(monkeypatch, tmp_path: Path) -> None:
    data_dir = tmp_path / "Data"
    artifact_dir = tmp_path / "xmrf"
    data_dir.mkdir()
    _write_longdata_csv(data_dir / "longdata.csv")
    _write_xmrf_placeholders(artifact_dir)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source=parameter_source or "xmrf"
        ),
    )

    report = build_supreme_court_source_verification_report(
        data_dir=data_dir,
        parameter_source="paper_xmrf",
        artifact_dir=artifact_dir,
    )

    assert report["valid"] is True
    assert report["parameter_source"] == "xmrf"
    assert report["paths"]["artifact_dir"] == str(artifact_dir)
    assert report["artifact_files"]["expected_files"]["metadata"]["exists"] is True
    assert report["graph_verification"]["edge_count"] == 19
    assert report["parameter_verification"]["loaded_parameter_source"] == "xmrf"


def test_cli_verify_supreme_court_source_writes_json(monkeypatch, tmp_path: Path) -> None:
    data_dir = tmp_path / "Data"
    data_dir.mkdir()
    _write_longdata_csv(data_dir / "longdata.csv")
    _write_hiton_placeholders(data_dir)
    monkeypatch.setattr(
        "lcn_chain_graph.supreme_court.load_supreme_court_judicial_power_artifacts",
        lambda data_dir=None, parameter_source=None, artifact_dir=None: _fake_artifacts(
            parameter_source=parameter_source or "hiton"
        ),
    )

    output_json = tmp_path / "source_verification.json"
    assert (
        main(
            [
                "verify-supreme-court-source",
                "--data-dir",
                str(data_dir),
                "--parameter-source",
                "hiton",
                "--output-json",
                str(output_json),
            ]
        )
        == 0
    )

    payload = json.loads(output_json.read_text(encoding="utf-8"))
    assert payload["valid"] is True
    assert payload["graph_verification"]["edge_count"] == 18
    assert payload["parameter_verification"]["bootstrap_sample_count"] == 3