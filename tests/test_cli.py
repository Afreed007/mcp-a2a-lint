"""Tests for CLI options, JSON output formatting, and directory scanning."""

import json
from pathlib import Path

from typer.testing import CliRunner

from mcp_a2a_lint.cli import app

FIXTURES = Path(__file__).parent / "fixtures"
runner = CliRunner()


def test_cli_check_directory_json_output() -> None:
    res = runner.invoke(app, ["check", str(FIXTURES), "--format", "json"])
    assert res.exit_code == 1
    payload = json.loads(res.stdout)
    assert payload["errors"] > 0
    assert len(payload["files"]) == 4


def test_cli_diff_json_output(tmp_path: Path) -> None:
    old_f = tmp_path / "old.json"
    new_f = tmp_path / "new.json"
    old_f.write_text(
        json.dumps(
            {
                "tools": [
                    {
                        "name": "ping",
                        "description": "Ping",
                        "inputSchema": {"type": "object", "properties": {}},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    new_f.write_text(json.dumps({"tools": []}), encoding="utf-8")

    res = runner.invoke(app, ["diff", str(old_f), str(new_f), "--format", "json"])
    assert res.exit_code == 1
    payload = json.loads(res.stdout)
    assert payload["count"] == 1
    assert payload["breaking_changes"][0]["kind"] == "removed-tool"


def test_cli_version() -> None:
    res = runner.invoke(app, ["version"])
    assert res.exit_code == 0
    assert "mcp-a2a-lint 0.1.1" in res.stdout
