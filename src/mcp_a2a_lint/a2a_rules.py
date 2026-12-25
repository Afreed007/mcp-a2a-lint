"""Linting rules for Agent-to-Agent (A2A) Agent Cards (agent-card.json)."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from pydantic import ValidationError

from mcp_a2a_lint.models import A2ACardModel, A2ASkillModel, Diagnostic


def is_a2a_card(data: Any) -> bool:
    """Return True if data looks like an A2A agent-card.json."""
    if not isinstance(data, dict):
        return False
    if "skills" in data and isinstance(data["skills"], list):
        return True
    return all(k in data for k in ("name", "url", "capabilities"))


def _validate_modes(
    modes: Any,
    path: str,
    owner_label: str,
) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    if modes is None:
        return diagnostics
    if not isinstance(modes, list) or not all(
        isinstance(m, str) and m.strip() for m in modes
    ):
        diagnostics.append(
            Diagnostic(
                severity="error",
                rule="invalid-modes",
                message=f"{owner_label} modes at '{path}' must be a list of non-empty strings.",
                path=path,
            )
        )
    return diagnostics


def lint_a2a(data: Any, max_description_chars: int = 500) -> list[Diagnostic]:
    """Validate an A2A agent-card.json and return diagnostics."""
    diagnostics: list[Diagnostic] = []

    if not isinstance(data, dict):
        diagnostics.append(
            Diagnostic(
                severity="error",
                rule="invalid-a2a-card",
                message="Agent Card must be a JSON object.",
                path="$",
            )
        )
        return diagnostics

    try:
        A2ACardModel.model_validate(data)
    except ValidationError:
        pass  # Granular diagnostics emitted below

    for field in ("name", "description", "url", "version"):
        val = data.get(field)
        if not isinstance(val, str) or not val.strip():
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule=f"missing-{field}",
                    message=f"Agent Card is missing a non-empty '{field}' string.",
                    path=f"$.{field}",
                )
            )

    url = data.get("url")
    if isinstance(url, str) and url.strip():
        parsed = urlparse(url.strip())
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="invalid-url",
                    message=f"Agent Card 'url' must be a valid http/https URL (got '{url}').",
                    path="$.url",
                )
            )

    description = data.get("description")
    if isinstance(description, str) and len(description) > max_description_chars:
        diagnostics.append(
            Diagnostic(
                severity="warning",
                rule="token-bloat",
                message=(
                    f"Agent Card description is {len(description)} chars "
                    f"(>{max_description_chars}), which wastes LLM context tokens."
                ),
                path="$.description",
            )
        )

    capabilities = data.get("capabilities")
    if capabilities is not None:
        if not isinstance(capabilities, dict):
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="invalid-capabilities",
                    message="Agent Card 'capabilities' must be a JSON object.",
                    path="$.capabilities",
                )
            )
        else:
            for cap_key in ("streaming", "pushNotifications", "stateTransitionHistory"):
                if cap_key in capabilities and not isinstance(capabilities[cap_key], bool):
                    diagnostics.append(
                        Diagnostic(
                            severity="error",
                            rule="invalid-capability-type",
                            message=f"Capability '{cap_key}' must be a boolean.",
                            path=f"$.capabilities.{cap_key}",
                        )
                    )

    diagnostics.extend(
        _validate_modes(
            data.get("defaultInputModes"),
            "$.defaultInputModes",
            "Agent Card defaultInputModes",
        )
    )
    diagnostics.extend(
        _validate_modes(
            data.get("defaultOutputModes"),
            "$.defaultOutputModes",
            "Agent Card defaultOutputModes",
        )
    )

    skills = data.get("skills")
    if not isinstance(skills, list):
        diagnostics.append(
            Diagnostic(
                severity="error",
                rule="missing-skills",
                message="Agent Card must contain a 'skills' array.",
                path="$.skills",
            )
        )
        return diagnostics

    seen_ids: set[str] = set()
    for idx, skill in enumerate(skills):
        skill_path = f"$.skills[{idx}]"
        if not isinstance(skill, dict):
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="invalid-skill-entry",
                    message="Skill entry must be a JSON object.",
                    path=skill_path,
                )
            )
            continue

        try:
            A2ASkillModel.model_validate(skill)
        except ValidationError:
            pass

        skill_id = skill.get("id")
        if not isinstance(skill_id, str) or not skill_id.strip():
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="missing-skill-id",
                    message="Skill is missing a non-empty 'id' string.",
                    path=f"{skill_path}.id",
                )
            )
        else:
            if skill_id in seen_ids:
                diagnostics.append(
                    Diagnostic(
                        severity="error",
                        rule="duplicate-skill-id",
                        message=f"Duplicate skill id '{skill_id}'.",
                        path=f"{skill_path}.id",
                    )
                )
            seen_ids.add(skill_id)

        skill_name = skill.get("name")
        if not isinstance(skill_name, str) or not skill_name.strip():
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="missing-skill-name",
                    message=f"Skill '{skill_id or idx}' is missing a non-empty 'name'.",
                    path=f"{skill_path}.name",
                )
            )

        skill_desc = skill.get("description")
        if not isinstance(skill_desc, str) or not skill_desc.strip():
            diagnostics.append(
                Diagnostic(
                    severity="error",
                    rule="missing-skill-description",
                    message=f"Skill '{skill_id or idx}' is missing a non-empty 'description'.",
                    path=f"{skill_path}.description",
                )
            )
        elif len(skill_desc) > max_description_chars:
            diagnostics.append(
                Diagnostic(
                    severity="warning",
                    rule="token-bloat",
                    message=(
                        f"Skill '{skill_id or idx}' description is {len(skill_desc)} chars "
                        f"(>{max_description_chars}), which wastes LLM context tokens."
                    ),
                    path=f"{skill_path}.description",
                )
            )

        diagnostics.extend(
            _validate_modes(
                skill.get("inputModes"),
                f"{skill_path}.inputModes",
                f"Skill '{skill_id or idx}'",
            )
        )
        diagnostics.extend(
            _validate_modes(
                skill.get("outputModes"),
                f"{skill_path}.outputModes",
                f"Skill '{skill_id or idx}'",
            )
        )

    return diagnostics
