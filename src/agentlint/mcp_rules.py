"""Linting rules for Model Context Protocol (MCP) tool schemas."""

from __future__ import annotations

from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from jsonschema.validators import validator_for
from pydantic import ValidationError

from agentlint.models import Diagnostic, MCPToolModel


def is_mcp_manifest(data: Any) -> bool:
    """Return True if data looks like an MCP tools/list manifest."""
    if not isinstance(data, dict):
        return False
    if "tools" in data and isinstance(data["tools"], list):
        return True
    result = data.get("result")
    if isinstance(result, dict) and isinstance(result.get("tools"), list):
        return True
    return False


def extract_tools(data: dict[str, Any]) -> list[Any]:
    """Extract the tools list from a raw or JSON-RPC wrapped MCP manifest."""
    if "tools" in data and isinstance(data["tools"], list):
        return data["tools"]
    result = data.get("result")
    if isinstance(result, dict) and isinstance(result.get("tools"), list):
        return result["tools"]
    return []


def get_json_schema_validator(schema: dict[str, Any]) -> type[Any]:
    """Return the appropriate jsonschema validator class for the given schema."""
    return validator_for(schema, default=Draft202012Validator)


def _check_json_schema(
    schema: dict[str, Any],
    tool_label: str | int,
    schema_path: str,
    require_object_root: bool = False,
) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    validator_cls = get_json_schema_validator(schema)
    try:
        validator_cls.check_schema(schema)
    except SchemaError as exc:
        diagnostics.append(
            Diagnostic(
                severity="error",
                rule="invalid-json-schema",
                message=f"Invalid JSON Schema in '{tool_label}': {exc.message}",
                path=schema_path,
            )
        )
        return diagnostics

    if require_object_root:
        root_type = schema.get("type")
        if root_type is None:
            diagnostics.append(
                Diagnostic(
                    severity="warning",
                    rule="missing-schema-type",
                    message=(
                        f"Tool '{tool_label}' inputSchema should explicitly set "
                        "\"type\": \"object\"."
                    ),
                    path=f"{schema_path}.type",
                )
            )
        elif root_type != "object":
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="invalid-root-schema-type",
                    message=(
                        f"Tool '{tool_label}' inputSchema root type must be 'object', "
                        f"got '{root_type}'."
                    ),
                    path=f"{schema_path}.type",
                )
            )

    return diagnostics


def lint_mcp(data: Any, max_description_chars: int = 500) -> list[Diagnostic]:
    """Validate an MCP tools/list manifest and return diagnostics."""
    diagnostics: list[Diagnostic] = []

    if not is_mcp_manifest(data):
        diagnostics.append(
            Diagnostic(
                severity="error",
                rule="invalid-mcp-manifest",
                message="Expected a JSON object with a 'tools' array.",
                path="$",
            )
        )
        return diagnostics

    tools = extract_tools(data)
    seen_names: set[str] = set()
    total_desc_chars = 0

    for idx, tool in enumerate(tools):
        tool_path = f"$.tools[{idx}]"
        if not isinstance(tool, dict):
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="invalid-tool-entry",
                    message="Tool entry must be a JSON object.",
                    path=tool_path,
                )
            )
            continue

        # Validate baseline structural fields via Pydantic when possible
        try:
            MCPToolModel.model_validate(tool)
        except ValidationError:
            pass  # Detailed per-field diagnostics are emitted below

        name = tool.get("name")
        if not isinstance(name, str) or not name.strip():
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="missing-tool-name",
                    message="Tool is missing a non-empty 'name' string.",
                    path=f"{tool_path}.name",
                )
            )
        else:
            if name in seen_names:
                diagnostics.append(
                    Diagnostic(
                        severity="error",
                        rule="duplicate-tool-name",
                        message=f"Duplicate tool name '{name}'.",
                        path=f"{tool_path}.name",
                    )
                )
            seen_names.add(name)

        description = tool.get("description")
        if not isinstance(description, str) or not description.strip():
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="missing-description",
                    message=f"Tool '{name or idx}' is missing a non-empty 'description'.",
                    path=f"{tool_path}.description",
                )
            )
        else:
            total_desc_chars += len(description)
            if len(description) > max_description_chars:
                est_tokens = max(1, len(description) // 4)
                diagnostics.append(
                    Diagnostic(
                        severity="warning",
                        rule="token-bloat",
                        message=(
                            f"Tool '{name or idx}' description is {len(description)} chars "
                            f"(~{est_tokens} tokens, >{max_description_chars} chars), "
                            "which wastes LLM context tokens."
                        ),
                        path=f"{tool_path}.description",
                    )
                )

        input_schema = tool.get("inputSchema")
        if not isinstance(input_schema, dict):
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="missing-input-schema",
                    message=f"Tool '{name or idx}' is missing an 'inputSchema' object.",
                    path=f"{tool_path}.inputSchema",
                )
            )
            continue

        schema_diags = _check_json_schema(
            input_schema,
            name or idx,
            f"{tool_path}.inputSchema",
            require_object_root=True,
        )
        diagnostics.extend(schema_diags)
        if any(d.rule == "invalid-json-schema" for d in schema_diags):
            continue

        output_schema = tool.get("outputSchema")
        if output_schema is not None:
            if not isinstance(output_schema, dict):
                diagnostics.append(
                    Diagnostic(
                        severity="error",
                        rule="invalid-output-schema",
                        message=f"Tool '{name or idx}' outputSchema must be a JSON object.",
                        path=f"{tool_path}.outputSchema",
                    )
                )
            else:
                diagnostics.extend(
                    _check_json_schema(
                        output_schema,
                        name or idx,
                        f"{tool_path}.outputSchema",
                        require_object_root=False,
                    )
                )

        properties = input_schema.get("properties", {})
        required = input_schema.get("required", [])
        if isinstance(required, list) and isinstance(properties, dict):
            for req_field in required:
                if req_field not in properties:
                    diagnostics.append(
                        Diagnostic(
                            severity="error",
                            rule="missing-required-property",
                            message=(
                                f"Required field '{req_field}' is not defined in "
                                f"'properties' for tool '{name or idx}'."
                            ),
                            path=f"{tool_path}.inputSchema.required",
                        )
                    )

        if isinstance(properties, dict):
            for prop_name, prop_schema in properties.items():
                if not isinstance(prop_schema, dict):
                    continue
                prop_desc = prop_schema.get("description")
                if not isinstance(prop_desc, str) or not prop_desc.strip():
                    diagnostics.append(
                        Diagnostic(
                            severity="warning",
                            rule="missing-property-description",
                            message=(
                                f"Property '{prop_name}' in tool '{name or idx}' "
                                "is missing a 'description'."
                            ),
                            path=f"{tool_path}.inputSchema.properties.{prop_name}",
                        )
                    )
                else:
                    total_desc_chars += len(prop_desc)
                    if len(prop_desc) > max_description_chars:
                        diagnostics.append(
                            Diagnostic(
                                severity="warning",
                                rule="token-bloat",
                                message=(
                                    f"Property '{prop_name}' description in tool '{name or idx}' "
                                    f"is {len(prop_desc)} chars (>{max_description_chars})."
                                ),
                                path=(
                                    f"{tool_path}.inputSchema.properties.{prop_name}.description"
                                ),
                            )
                        )

    if total_desc_chars > max_description_chars * 8:
        est_total_tokens = total_desc_chars // 4
        diagnostics.append(
            Diagnostic(
                severity="warning",
                rule="manifest-token-bloat",
                message=(
                    f"Manifest descriptions total {total_desc_chars} chars "
                    f"(~{est_total_tokens} tokens); consider trimming verbose prompts."
                ),
                path="$.tools",
            )
        )

    return diagnostics
