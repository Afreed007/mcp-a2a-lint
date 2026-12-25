"""Pydantic data models for mcp-a2a-lint diagnostics and protocol schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Diagnostic(BaseModel):
    """A single lint diagnostic."""

    severity: Literal["error", "warning"]
    rule: str
    message: str
    path: str = ""


class BreakingChange(BaseModel):
    """Represents a detected breaking change between two schema versions."""

    kind: str
    message: str
    path: str = ""
    breaking: bool = True


class MCPToolModel(BaseModel):
    """Structural model for an MCP tool definition."""

    model_config = ConfigDict(extra="allow")

    name: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    inputSchema: dict[str, Any]
    outputSchema: dict[str, Any] | None = None


class A2ASkillModel(BaseModel):
    """Structural model for an A2A Agent Card skill."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    inputModes: list[str] | None = None
    outputModes: list[str] | None = None
    inputSchema: dict[str, Any] | None = None


class A2ACardModel(BaseModel):
    """Structural model for an A2A Agent Card."""

    model_config = ConfigDict(extra="allow")

    name: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    url: str = Field(..., min_length=1)
    version: str = Field(..., min_length=1)
    skills: list[dict[str, Any]]
    capabilities: dict[str, Any] | None = None
    defaultInputModes: list[str] | None = None
    defaultOutputModes: list[str] | None = None
