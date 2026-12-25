"""Breaking-change detector for MCP manifests and A2A Agent Cards."""

from __future__ import annotations

from typing import Any

from agentlint.a2a_rules import is_a2a_card
from agentlint.mcp_rules import extract_tools, is_mcp_manifest
from agentlint.models import BreakingChange


def _diff_mcp(old_data: dict[str, Any], new_data: dict[str, Any]) -> list[BreakingChange]:
    changes: list[BreakingChange] = []
    old_tools = {
        t["name"]: t for t in extract_tools(old_data) if isinstance(t, dict) and "name" in t
    }
    new_tools = {
        t["name"]: t for t in extract_tools(new_data) if isinstance(t, dict) and "name" in t
    }

    for name in old_tools:
        if name not in new_tools:
            changes.append(
                BreakingChange(
                    kind="removed-tool",
                    message=f"Tool '{name}' was removed.",
                    path=f"$.tools[{name}]",
                )
            )
            continue

        old_schema = old_tools[name].get("inputSchema") or {}
        new_schema = new_tools[name].get("inputSchema") or {}

        old_req = set(old_schema.get("required") or [])
        new_req = set(new_schema.get("required") or [])
        for added_req in sorted(new_req - old_req):
            changes.append(
                BreakingChange(
                    kind="added-required-param",
                    message=f"Tool '{name}' added new required parameter '{added_req}'.",
                    path=f"$.tools[{name}].inputSchema.required",
                )
            )

        old_props = old_schema.get("properties") or {}
        new_props = new_schema.get("properties") or {}
        for prop_name, old_prop in old_props.items():
            if prop_name not in new_props:
                changes.append(
                    BreakingChange(
                        kind="removed-param",
                        message=f"Tool '{name}' removed parameter '{prop_name}'.",
                        path=f"$.tools[{name}].inputSchema.properties.{prop_name}",
                    )
                )
                continue

            new_prop = new_props[prop_name]
            if isinstance(old_prop, dict) and isinstance(new_prop, dict):
                old_type = old_prop.get("type")
                new_type = new_prop.get("type")
                if old_type and new_type and old_type != new_type:
                    # Widening integer -> number is backwards-compatible
                    if not (old_type == "integer" and new_type == "number"):
                        changes.append(
                            BreakingChange(
                                kind="incompatible-type-change",
                                message=(
                                    f"Tool '{name}' parameter '{prop_name}' changed type "
                                    f"from '{old_type}' to '{new_type}'."
                                ),
                                path=f"$.tools[{name}].inputSchema.properties.{prop_name}.type",
                            )
                        )

                old_enum = old_prop.get("enum")
                new_enum = new_prop.get("enum")
                if isinstance(old_enum, list) and isinstance(new_enum, list):
                    removed_vals = [v for v in old_enum if v not in new_enum]
                    if removed_vals:
                        changes.append(
                            BreakingChange(
                                kind="removed-enum-value",
                                message=(
                                    f"Tool '{name}' parameter '{prop_name}' removed enum "
                                    f"value(s): {removed_vals}."
                                ),
                                path=f"$.tools[{name}].inputSchema.properties.{prop_name}.enum",
                            )
                        )

    return changes


def _diff_a2a(old_data: dict[str, Any], new_data: dict[str, Any]) -> list[BreakingChange]:
    changes: list[BreakingChange] = []

    old_caps = old_data.get("capabilities") or {}
    new_caps = new_data.get("capabilities") or {}
    if isinstance(old_caps, dict) and isinstance(new_caps, dict):
        for cap_key, old_val in old_caps.items():
            if old_val is True and new_caps.get(cap_key) is not True:
                changes.append(
                    BreakingChange(
                        kind="removed-capability",
                        message=f"Agent Card capability '{cap_key}' was disabled or removed.",
                        path=f"$.capabilities.{cap_key}",
                    )
                )

    for field, kind in (
        ("defaultInputModes", "removed-input-mode"),
        ("defaultOutputModes", "removed-output-mode"),
    ):
        old_modes = set(old_data.get(field) or [])
        new_modes = set(new_data.get(field) or [])
        for removed in sorted(old_modes - new_modes):
            changes.append(
                BreakingChange(
                    kind=kind,
                    message=f"Agent Card removed '{removed}' from '{field}'.",
                    path=f"$.{field}",
                )
            )

    old_skills = {
        s["id"]: s for s in (old_data.get("skills") or []) if isinstance(s, dict) and "id" in s
    }
    new_skills = {
        s["id"]: s for s in (new_data.get("skills") or []) if isinstance(s, dict) and "id" in s
    }

    for skill_id, old_skill in old_skills.items():
        if skill_id not in new_skills:
            changes.append(
                BreakingChange(
                    kind="removed-skill",
                    message=f"Skill '{skill_id}' was removed.",
                    path=f"$.skills[{skill_id}]",
                )
            )
            continue

        new_skill = new_skills[skill_id]
        for field, kind in (
            ("inputModes", "removed-skill-input-mode"),
            ("outputModes", "removed-skill-output-mode"),
        ):
            old_m = set(old_skill.get(field) or [])
            new_m = set(new_skill.get(field) or [])
            for removed in sorted(old_m - new_m):
                changes.append(
                    BreakingChange(
                        kind=kind,
                        message=f"Skill '{skill_id}' removed '{removed}' from '{field}'.",
                        path=f"$.skills[{skill_id}].{field}",
                    )
                )

    return changes


def diff_schemas(old_data: Any, new_data: Any) -> list[BreakingChange]:
    """Compare two MCP manifests or A2A Agent Cards and return breaking changes."""
    if is_mcp_manifest(old_data) and is_mcp_manifest(new_data):
        return _diff_mcp(old_data, new_data)
    if is_a2a_card(old_data) and is_a2a_card(new_data):
        return _diff_a2a(old_data, new_data)

    return [
        BreakingChange(
            kind="schema-type-mismatch",
            message="Cannot diff: files must both be MCP manifests or both be A2A Agent Cards.",
            path="$",
        )
    ]
