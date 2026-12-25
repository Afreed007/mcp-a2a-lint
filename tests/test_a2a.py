"""Tests for A2A Agent Card linting, trace validation, and CLI check."""

import json
from pathlib import Path

from typer.testing import CliRunner

from mcp_a2a_lint.a2a_rules import lint_a2a
from mcp_a2a_lint.cli import app

FIXTURES = Path(__file__).parent / "fixtures"
runner = CliRunner()


def test_a2a_valid_fixture() -> None:
    data = json.loads((FIXTURES / "a2a_valid.json").read_text(encoding="utf-8"))
    diags = lint_a2a(data)
    assert diags == []


def test_a2a_invalid_fixture() -> None:
    data = json.loads((FIXTURES / "a2a_invalid.json").read_text(encoding="utf-8"))
    diags = lint_a2a(data)
    rules = {d.rule for d in diags}
    assert "missing-description" in rules
    assert "duplicate-skill-id" in rules
    assert "missing-skill-name" in rules
    assert "missing-skill-description" in rules


def test_a2a_invalid_url_and_capabilities() -> None:
    data = {
        "name": "BadUrlAgent",
        "description": "Valid desc",
        "url": "ftp://invalid-scheme",
        "version": "1.0.0",
        "capabilities": {"streaming": "yes"},
        "defaultInputModes": ["text/plain", ""],
        "skills": [],
    }
    diags = lint_a2a(data)
    rules = {d.rule for d in diags}
    assert "invalid-url" in rules
    assert "invalid-capability-type" in rules
    assert "invalid-modes" in rules


def test_cli_check_a2a_exit_codes() -> None:
    res_ok = runner.invoke(app, ["check", str(FIXTURES / "a2a_valid.json")])
    assert res_ok.exit_code == 0

    res_fail = runner.invoke(app, ["check", str(FIXTURES / "a2a_invalid.json")])
    assert res_fail.exit_code == 1


def test_cli_trace_a2a_modes(tmp_path: Path) -> None:
    card = tmp_path / "card.json"
    card.write_text(
        json.dumps(
            {
                "name": "DocAgent",
                "description": "Processes docs",
                "url": "https://example.com/agent",
                "version": "1.0.0",
                "defaultInputModes": ["text/plain"],
                "skills": [
                    {
                        "id": "parse",
                        "name": "Parse",
                        "description": "Parses text.",
                        "inputModes": ["text/plain", "application/json"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    ok_handoff = tmp_path / "ok.json"
    ok_handoff.write_text(
        json.dumps({"skill_id": "parse", "inputMode": "application/json"}),
        encoding="utf-8",
    )
    assert runner.invoke(app, ["trace", str(card), str(ok_handoff)]).exit_code == 0

    bad_handoff = tmp_path / "bad.json"
    bad_handoff.write_text(
        json.dumps({"skill_id": "parse", "inputMode": "image/png"}),
        encoding="utf-8",
    )
    assert runner.invoke(app, ["trace", str(card), str(bad_handoff)]).exit_code == 1
