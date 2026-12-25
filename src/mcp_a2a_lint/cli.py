"""Typer CLI entry point for mcp-a2a-lint."""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.table import Table

from mcp_a2a_lint import __version__
from mcp_a2a_lint.a2a_rules import is_a2a_card, lint_a2a
from mcp_a2a_lint.diff_engine import diff_schemas
from mcp_a2a_lint.mcp_rules import (
    extract_tools,
    get_json_schema_validator,
    is_mcp_manifest,
    lint_mcp,
)
from mcp_a2a_lint.models import Diagnostic

app = typer.Typer(
    name="mcp-a2a-lint",
    help="Fast, offline linter, contract tester, and diff tool for MCP & A2A schemas.",
    no_args_is_help=True,
)
console = Console()


class OutputFormat(str, Enum):
    """Supported CLI output formats."""

    table = "table"
    json = "json"


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        console.print(f"[red]Invalid JSON in {path}:[/red] {exc}")
        raise typer.Exit(code=2) from exc


def _collect_json_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    if target.is_dir():
        return sorted(target.rglob("*.json"))
    console.print(f"[red]Path not found:[/red] {target}")
    raise typer.Exit(code=2)


@app.command()
def version() -> None:
    """Show the mcp-a2a-lint version."""
    console.print(f"mcp-a2a-lint {__version__}")


@app.command()
def check(
    target: Annotated[Path, typer.Argument(help="JSON file or directory to lint.")],
    max_description_chars: Annotated[
        int,
        typer.Option(
            "--max-desc-chars",
            help="Warn when descriptions exceed this character count (token bloat).",
        ),
    ] = 500,
    output_format: Annotated[
        OutputFormat,
        typer.Option("--format", help="Output format: table or json."),
    ] = OutputFormat.table,
) -> None:
    """Lint MCP tools/list manifests and A2A agent-card.json files."""
    files = _collect_json_files(target)
    if not files:
        if output_format == OutputFormat.json:
            typer.echo(json.dumps({"files": [], "errors": 0, "warnings": 0}, indent=2))
        else:
            console.print(f"[yellow]No JSON files found in {target}.[/yellow]")
        raise typer.Exit(code=0)

    total_errors = 0
    total_warnings = 0
    json_results: list[dict[str, Any]] = []

    for file_path in files:
        data = _load_json(file_path)
        diagnostics: list[Diagnostic] = []

        if is_mcp_manifest(data):
            kind = "MCP"
            diagnostics = lint_mcp(data, max_description_chars=max_description_chars)
        elif is_a2a_card(data):
            kind = "A2A"
            diagnostics = lint_a2a(data, max_description_chars=max_description_chars)
        else:
            if output_format == OutputFormat.table:
                console.print(
                    f"[dim]Skipping {file_path} "
                    "(not recognized as MCP manifest or A2A Agent Card)[/dim]"
                )
            continue

        errors = [d for d in diagnostics if d.severity == "error"]
        warnings = [d for d in diagnostics if d.severity == "warning"]
        total_errors += len(errors)
        total_warnings += len(warnings)

        if output_format == OutputFormat.json:
            json_results.append(
                {
                    "file": str(file_path),
                    "protocol": kind,
                    "diagnostics": [d.model_dump() for d in diagnostics],
                }
            )
            continue

        if not diagnostics:
            console.print(f"[green]PASS[/green] [{kind}] {file_path}")
            continue

        table = Table(title=f"[{kind}] {file_path}", show_lines=False)
        table.add_column("Severity", style="bold", width=10)
        table.add_column("Rule", width=28)
        table.add_column("Path", width=32)
        table.add_column("Message")

        for diag in diagnostics:
            sev_str = "[red]ERROR[/red]" if diag.severity == "error" else "[yellow]WARN[/yellow]"
            table.add_row(sev_str, diag.rule, diag.path, diag.message)

        console.print(table)

    if output_format == OutputFormat.json:
        typer.echo(
            json.dumps(
                {
                    "files": json_results,
                    "errors": total_errors,
                    "warnings": total_warnings,
                },
                indent=2,
            )
        )
    else:
        console.print(
            f"\nSummary: [red]{total_errors} error(s)[/red], "
            f"[yellow]{total_warnings} warning(s)[/yellow]"
        )

    if total_errors > 0:
        raise typer.Exit(code=1)


@app.command()
def trace(
    schema_path: Annotated[
        Path, typer.Argument(help="Path to MCP manifest or A2A Agent Card JSON.")
    ],
    payload_path: Annotated[
        Path, typer.Argument(help="Path to recorded tool-call or handoff JSON.")
    ],
    output_format: Annotated[
        OutputFormat,
        typer.Option("--format", help="Output format: table or json."),
    ] = OutputFormat.table,
) -> None:
    """Validate a recorded LLM tool-call or A2A handoff payload against a schema offline."""
    schema_data = _load_json(schema_path)
    payload_data = _load_json(payload_path)

    if not isinstance(payload_data, dict):
        _emit_trace_failure(output_format, "Payload must be a JSON object.", [])
        raise typer.Exit(code=1)

    if is_mcp_manifest(schema_data):
        tool_name = payload_data.get("name") or payload_data.get("tool")
        arguments = payload_data.get("arguments", {})
        if not tool_name:
            _emit_trace_failure(
                output_format, "Payload is missing 'name' (or 'tool') field.", []
            )
            raise typer.Exit(code=1)

        tools = {
            t["name"]: t
            for t in extract_tools(schema_data)
            if isinstance(t, dict) and "name" in t
        }
        if tool_name not in tools:
            _emit_trace_failure(
                output_format, f"Tool '{tool_name}' not found in {schema_path}.", []
            )
            raise typer.Exit(code=1)

        input_schema = tools[tool_name].get("inputSchema") or {}
        validator_cls = get_json_schema_validator(input_schema)
        errors = sorted(
            validator_cls(input_schema).iter_errors(arguments),
            key=lambda e: list(e.path),
        )

        if not errors:
            if output_format == OutputFormat.json:
                typer.echo(json.dumps({"passed": True, "protocol": "MCP", "target": tool_name}))
            else:
                console.print(f"[green]PASS[/green] Payload matches tool '{tool_name}' schema.")
            return

        mismatches = [
            {
                "path": ".".join(str(p) for p in err.path) or "$",
                "message": err.message,
            }
            for err in errors
        ]
        _emit_trace_failure(
            output_format,
            f"Payload mismatches for tool '{tool_name}':",
            mismatches,
        )
        raise typer.Exit(code=1)

    if is_a2a_card(schema_data):
        skill_id = payload_data.get("skill_id") or payload_data.get("skill")
        if not skill_id:
            _emit_trace_failure(
                output_format,
                "A2A handoff payload is missing 'skill_id' (or 'skill').",
                [],
            )
            raise typer.Exit(code=1)

        skills = {
            s["id"]: s
            for s in (schema_data.get("skills") or [])
            if isinstance(s, dict) and "id" in s
        }
        if skill_id not in skills:
            _emit_trace_failure(
                output_format, f"Skill '{skill_id}' not found in {schema_path}.", []
            )
            raise typer.Exit(code=1)

        skill = skills[skill_id]
        mismatches: list[dict[str, str]] = []

        input_mode = payload_data.get("inputMode") or payload_data.get("mimeType")
        allowed_modes = skill.get("inputModes") or schema_data.get("defaultInputModes")
        if input_mode and isinstance(allowed_modes, list) and input_mode not in allowed_modes:
            mismatches.append(
                {
                    "path": "inputMode",
                    "message": (
                        f"Mode '{input_mode}' is not in allowed inputModes {allowed_modes}."
                    ),
                }
            )

        skill_schema = skill.get("inputSchema")
        if isinstance(skill_schema, dict):
            skill_input = payload_data.get("input", payload_data.get("arguments", {}))
            validator_cls = get_json_schema_validator(skill_schema)
            for err in sorted(
                validator_cls(skill_schema).iter_errors(skill_input), key=lambda e: list(e.path)
            ):
                mismatches.append(
                    {
                        "path": ".".join(str(p) for p in err.path) or "$",
                        "message": err.message,
                    }
                )

        if mismatches:
            _emit_trace_failure(
                output_format,
                f"Handoff mismatches for A2A skill '{skill_id}':",
                mismatches,
            )
            raise typer.Exit(code=1)

        if output_format == OutputFormat.json:
            typer.echo(json.dumps({"passed": True, "protocol": "A2A", "target": skill_id}))
        else:
            console.print(f"[green]PASS[/green] Handoff matches A2A skill '{skill_id}'.")
        return

    console.print(f"[red]Unrecognized schema format in {schema_path}.[/red]")
    raise typer.Exit(code=2)


def _emit_trace_failure(
    output_format: OutputFormat,
    summary: str,
    mismatches: list[dict[str, str]],
) -> None:
    if output_format == OutputFormat.json:
        typer.echo(
            json.dumps(
                {"passed": False, "summary": summary, "mismatches": mismatches},
                indent=2,
            )
        )
        return
    console.print(f"[red]FAIL[/red] {summary}")
    for item in mismatches:
        console.print(f"  [red]•[/red] [bold]{item['path']}[/bold]: {item['message']}")


@app.command()
def diff(
    old_path: Annotated[Path, typer.Argument(help="Path to the old schema JSON.")],
    new_path: Annotated[Path, typer.Argument(help="Path to the new schema JSON.")],
    output_format: Annotated[
        OutputFormat,
        typer.Option("--format", help="Output format: table or json."),
    ] = OutputFormat.table,
) -> None:
    """Detect breaking changes between two versions of an MCP manifest or A2A Agent Card."""
    old_data = _load_json(old_path)
    new_data = _load_json(new_path)

    changes = diff_schemas(old_data, new_data)

    if output_format == OutputFormat.json:
        typer.echo(
            json.dumps(
                {
                    "breaking_changes": [c.model_dump() for c in changes],
                    "count": len(changes),
                },
                indent=2,
            )
        )
        if changes:
            raise typer.Exit(code=1)
        return

    if not changes:
        console.print("[green]No breaking changes detected.[/green]")
        return

    table = Table(title=f"Breaking Changes: {old_path} -> {new_path}")
    table.add_column("Kind", style="red", width=26)
    table.add_column("Path", width=36)
    table.add_column("Message")

    for ch in changes:
        table.add_row(ch.kind, ch.path, ch.message)

    console.print(table)
    raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
