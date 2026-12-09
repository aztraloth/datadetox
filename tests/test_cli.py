from __future__ import annotations

import json

from typer.testing import CliRunner

from datadetox.cli import app

runner = CliRunner()


def _dirty_file(tmp_path):
    path = tmp_path / "dirty.csv"
    path.write_text(
        " Client ;Date;Amount\n ACME ;05/01/2025;1.234,56 €\nacme;2025-01-06;99,90 €\n",
        encoding="utf-8",
    )
    return path


def test_profile_command(tmp_path):
    result = runner.invoke(app, ["profile", str(_dirty_file(tmp_path))])

    assert result.exit_code == 0
    assert "rows" in result.stdout
    assert "fixable" in result.stdout


def test_profile_json(tmp_path):
    result = runner.invoke(app, ["profile", str(_dirty_file(tmp_path)), "--json"])

    payload = json.loads(result.stdout)
    assert payload["rows"] == 2
    assert payload["issues"]


def test_profile_writes_markdown_report(tmp_path):
    report = tmp_path / "profile.md"
    result = runner.invoke(app, ["profile", str(_dirty_file(tmp_path)), "--report", str(report)])

    assert result.exit_code == 0
    assert "# Data profile" in report.read_text(encoding="utf-8")


def test_clean_command_writes_output_and_report(tmp_path):
    output = tmp_path / "clean.csv"
    report = tmp_path / "report.md"
    result = runner.invoke(
        app,
        ["clean", str(_dirty_file(tmp_path)), "-o", str(output), "--report", str(report)],
    )

    assert result.exit_code == 0
    assert output.exists()
    assert "Clean file" in report.read_text(
        encoding="utf-8"
    ) or "Cleaning report" in report.read_text(encoding="utf-8")
    text = output.read_text(encoding="utf-8-sig")
    assert "ACME" in text
    assert "1234.56" in text


def test_clean_writes_excel_when_asked(tmp_path):
    output = tmp_path / "clean.xlsx"
    result = runner.invoke(app, ["clean", str(_dirty_file(tmp_path)), "-o", str(output)])

    assert result.exit_code == 0
    assert output.exists()


def test_unsupported_file_exits_with_error(tmp_path):
    path = tmp_path / "data.json"
    path.write_text("{}", encoding="utf-8")
    result = runner.invoke(app, ["profile", str(path)])

    assert result.exit_code == 1
    assert "Cannot read" in result.stdout


def test_demo_creates_files(tmp_path):
    directory = tmp_path / "demo"
    result = runner.invoke(app, ["demo", "--out", str(directory)])

    assert result.exit_code == 0
    assert (directory / "messy_clients.csv").exists()
    assert (directory / "clean_clients.csv").exists()
    assert (directory / "report.md").exists()
