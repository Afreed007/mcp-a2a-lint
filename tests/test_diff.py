"""Tests for breaking-change detection (diff_engine)."""

from mcp_a2a_lint.diff_engine import diff_schemas


def test_diff_mcp_breaking_changes() -> None:
    old = {
        "tools": [
            {
                "name": "search",
                "description": "Search",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "q": {"type": "string"},
                        "mode": {"type": "string", "enum": ["fast", "deep"]},
                    },
                    "required": ["q"],
                },
            },
            {
                "name": "legacy_tool",
                "description": "Old",
                "inputSchema": {"type": "object", "properties": {}},
            },
        ]
    }
    new = {
        "tools": [
            {
                "name": "search",
                "description": "Search",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "q": {"type": "integer"},
                        "mode": {"type": "string", "enum": ["fast"]},
                        "workspace": {"type": "string"},
                    },
                    "required": ["q", "workspace"],
                },
            }
        ]
    }

    changes = diff_schemas(old, new)
    kinds = {c.kind for c in changes}
    assert "removed-tool" in kinds
    assert "added-required-param" in kinds
    assert "incompatible-type-change" in kinds
    assert "removed-enum-value" in kinds


def test_diff_a2a_breaking_changes() -> None:
    old = {
        "name": "Agent",
        "url": "https://example.com",
        "capabilities": {"streaming": True},
        "defaultInputModes": ["text/plain", "application/json"],
        "skills": [{"id": "s1", "name": "S1", "description": "d"}],
    }
    new = {
        "name": "Agent",
        "url": "https://example.com",
        "capabilities": {"streaming": False},
        "defaultInputModes": ["text/plain"],
        "skills": [],
    }
    changes = diff_schemas(old, new)
    kinds = {c.kind for c in changes}
    assert "removed-skill" in kinds
    assert "removed-capability" in kinds
    assert "removed-input-mode" in kinds
