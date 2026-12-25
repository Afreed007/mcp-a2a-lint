"""Tests for MCP schema linting and trace validation."""

import json
from pathlib import Path

from typer.testing import CliRunner

from mcp_a2a_lint.cli import app
from mcp_a2a_lint.mcp_rules import lint_mcp

FIXTURES = Path(__file__).parent / "fixtures"
runner = CliRunner()


def test_mcp_valid_fixture() -> None:
    data = json.loads((FIXTURES / "mcp_valid.json").read_text(encoding="utf-8"))
    diags = lint_mcp(data)
    assert diags == []


def test_mcp_jsonrpc_wrapped_manifest() -> None:
    raw = json.loads((FIXTURES / "mcp_valid.json").read_text(encoding="utf-8"))
    wrapped = {"jsonrpc": "2.0", "id": 1, "result": raw}
    assert lint_mcp(wrapped) == []


def test_mcp_invalid_fixture() -> None:
    data = json.loads((FIXTURES / "mcp_invalid.json").read_text(encoding="utf-8"))
    diags = lint_mcp(data)
    rules = {d.rule for d in diags}
    assert "missing-description" in rules
    assert "missing-required-property" in rules
    assert "duplicate-tool-name" in rules
    assert "invalid-json-schema" in rules


def test_mcp_non_object_root_schema_error() -> None:
    data = {
        "tools": [
            {
                "name": "bad_root",
                "description": "Root schema is array instead of object.",
                "inputSchema": {"type": "array", "items": {"type": "string"}},
            }
        ]
    }
    diags = lint_mcp(data)
    assert any(d.severity == "error" and d.rule == "invalid-root-schema-type" for d in diags)


def test_mcp_token_bloat_warning() -> None:
    data = {
        "tools": [
            {
                "name": "verbose_tool",
                "description": "x" * 600,
                "inputSchema": {"type": "object", "properties": {}},
            }
        ]
    }
    diags = lint_mcp(data, max_description_chars=500)
    assert any(d.severity == "warning" and d.rule == "token-bloat" for d in diags)


def test_cli_trace_mcp_valid_and_invalid(tmp_path: Path) -> None:
    valid_payload = tmp_path / "valid_call.json"
    valid_payload.write_text(
        json.dumps({"name": "search_docs", "arguments": {"query": "mcp", "limit": 5}}),
        encoding="utf-8",
    )
    res_ok = runner.invoke(app, ["trace", str(FIXTURES / "mcp_valid.json"), str(valid_payload)])
    assert res_ok.exit_code == 0

    bad_payload = tmp_path / "bad_call.json"
    bad_payload.write_text(
        json.dumps({"name": "search_docs", "arguments": {"query": 123}}),
        encoding="utf-8",
    )
    res_fail = runner.invoke(
        app,
        ["trace", str(FIXTURES / "mcp_valid.json"), str(bad_payload), "--format", "json"],
    )
    assert res_fail.exit_code == 1
    parsed = json.loads(res_fail.stdout)
    assert parsed["passed"] is False
    assert parsed["mismatches"][0]["path"] == "query"
