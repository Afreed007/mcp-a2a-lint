# mcp-a2a-lint

[![CI](https://github.com/Afreed007/mcp-a2a-lint/actions/workflows/ci.yml/badge.svg)](https://github.com/Afreed007/mcp-a2a-lint/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/mcp-a2a-lint.svg)](https://pypi.org/project/mcp-a2a-lint/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

Fast, offline, zero-API-key linter, contract tester, and breaking-change detector for **Model Context Protocol (MCP)** tool schemas (`tools/list` JSON) and **Agent-to-Agent (A2A)** Agent Cards (`agent-card.json`).

## Why mcp-a2a-lint?

Existing agent validators typically inspect only one protocol or require running a live server. `mcp-a2a-lint` gives you a single, ultra-lightweight CLI for CI/CD and local terminals that works completely offline across both **MCP** and **A2A** schemas.

## Installation

```bash
pip install mcp-a2a-lint
```

For local development:

```bash
pip install -e ".[dev]"
```

## Quickstart

### 1. Lint MCP manifests & A2A Agent Cards (`check`)

```bash
mcp-a2a-lint check ./schemas/
mcp-a2a-lint check tools_list.json
mcp-a2a-lint check agent-card.json --format json
```

Detects:
- Missing or empty `description` fields and duplicate tool names / A2A skill IDs
- Invalid JSON Schema definitions (Draft 7 & Draft 2020-12), non-object MCP root schemas, and missing `required` properties
- Invalid A2A URLs, capabilities types, and `inputModes` / `outputModes`
- Overly verbose descriptions that waste LLM context tokens (`token-bloat` and `manifest-token-bloat` warnings)

### 2. Offline Contract Testing (`trace`)

Validate recorded LLM tool-call payloads or A2A handoff JSONs against a target schema completely offline without burning API credits:

```bash
mcp-a2a-lint trace tools_list.json tool_call_payload.json
mcp-a2a-lint trace agent-card.json a2a_handoff.json --format json
```

### 3. Breaking-Change Detection (`diff`)

Compare two versions of an MCP manifest or A2A Agent Card:

```bash
mcp-a2a-lint diff old_tools.json new_tools.json
mcp-a2a-lint diff old_agent_card.json new_agent_card.json --format json
```

Flags breaking changes such as:
- Removed tools or A2A skills
- Newly added required parameters, removed parameters, or removed enum values
- Incompatible parameter type changes
- Disabled A2A capabilities or removed `inputModes` / `outputModes`

## GitHub Actions

```yaml
- uses: actions/checkout@v4
- uses: actions/setup-python@v5
  with:
    python-version: "3.12"
- run: pip install mcp-a2a-lint
- run: mcp-a2a-lint check ./agent-schemas/
```

## Pre-commit Hook

Add to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/Afreed007/mcp-a2a-lint
    rev: v0.1.1
    hooks:
      - id: mcp-a2a-lint
        files: ^schemas/.*\.json$
```

## Example Output

```text
$ mcp-a2a-lint check tests/fixtures/mcp_invalid.json
                     [MCP] tests/fixtures/mcp_invalid.json
┌───────────┬──────────────────────────────┬─────────────────────────────────┐
│ Severity  │ Rule                         │ Path                            │
├───────────┼──────────────────────────────┼─────────────────────────────────┤
│ ERROR     │ missing-description          │ $.tools[0].description          │
│ ERROR     │ missing-required-property    │ $.tools[0].inputSchema.required │
│ WARN      │ missing-property-description │ $.tools[0].inputSchema.propert… │
│ ERROR     │ duplicate-tool-name          │ $.tools[1].name                 │
│ ERROR     │ invalid-json-schema          │ $.tools[1].inputSchema          │
└───────────┴──────────────────────────────┴─────────────────────────────────┘

Summary: 4 error(s), 1 warning(s)
```

## License

MIT
