"""Find MCP tool input changes that reject requests existing callers already send.

Every reported change carries a sample request that the previous schema accepts and the new
schema refuses. A difference that no request can demonstrate isn't a break, so it isn't reported.
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Any

from jsonschema import Draft202012Validator
from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from collections.abc import Iterator


class McpInputChangeKind(str, Enum):
    REQUIRED_FIELD_ADDED = "required_field_added"
    FIELD_BECAME_REQUIRED = "field_became_required"
    ENUM_VALUES_REMOVED = "enum_values_removed"
    ACCEPTED_VALUES_NARROWED = "accepted_values_narrowed"


class McpInputChange(BaseModel):
    """One change to a tool's input that breaks callers of the previous schema."""

    kind: McpInputChangeKind
    field: str
    removed_values: list[Any] = Field(
        default_factory=list,
        description="Enum values the field no longer accepts. Empty for every other kind of change.",
    )
    sample_request: dict[str, Any] = Field(
        description="Tool arguments that the previous schema accepts and the new schema rejects."
    )


class McpCompatibilityRead(BaseModel):
    """Result of comparing the MCP tool input of two states of a flow."""

    compatible: bool
    changes: list[McpInputChange]


_SAMPLES_BY_TYPE: dict[str, tuple[Any, ...]] = {
    "string": ("example",),
    "integer": (1,),
    # The fraction shows that a field narrowed from number to integer; the whole number
    # stays usable as filler for a field that did not change.
    "number": (1, 1.5),
    "boolean": (True,),
    "object": ({},),
    "null": (None,),
}


def _accepts(schema: dict[str, Any], value: Any) -> bool:
    return Draft202012Validator(schema).is_valid(value)


def _sample_values(schema: dict[str, Any]) -> Iterator[Any]:
    """Yield representative values that ``schema`` accepts."""
    if "enum" in schema:
        candidates = list(schema["enum"])
    else:
        declared = schema.get("type", list(_SAMPLES_BY_TYPE))
        candidates = []
        for type_name in [declared] if isinstance(declared, str) else declared:
            if type_name == "array":
                candidates.extend([item] for item in _sample_values(schema.get("items", {})))
                candidates.append([])
            else:
                candidates.extend(_SAMPLES_BY_TYPE.get(type_name, ()))
    yield from (value for value in candidates if _accepts(schema, value))


def _minimal_request(previous: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Build the smallest request ``previous`` accepts, using values ``new`` also accepts where it can."""
    new_properties = new.get("properties", {})
    request = {}
    for name in previous.get("required", []):
        values = list(_sample_values(previous.get("properties", {}).get(name, {})))
        if values:
            request[name] = next((v for v in values if _accepts(new_properties.get(name, {}), v)), values[0])
    return request


def find_breaking_input_changes(previous: dict[str, Any], new: dict[str, Any]) -> list[McpInputChange]:
    """Return the changes from ``previous`` to ``new`` that reject requests ``previous`` accepted.

    Both arguments are tool input schemas as ``json_schema_from_flow`` produces them. Removing a
    field is not a break: those schemas allow undeclared arguments, so the old request still passes.
    """
    previous_properties = previous.get("properties", {})
    new_properties = new.get("properties", {})
    previous_required = set(previous.get("required", []))
    base_request = _minimal_request(previous, new)
    changes: list[McpInputChange] = []

    def report(kind: McpInputChangeKind, field: str, request: dict[str, Any], removed: list[Any] | None = None) -> None:
        if _accepts(previous, request) and not _accepts(new, request):
            changes.append(McpInputChange(kind=kind, field=field, removed_values=removed or [], sample_request=request))

    # Two input nodes can expose the same field name, which repeats it in ``required``.
    for name in dict.fromkeys(new.get("required", [])):
        if name in previous_required:
            continue
        kind = (
            McpInputChangeKind.FIELD_BECAME_REQUIRED
            if name in previous_properties
            else McpInputChangeKind.REQUIRED_FIELD_ADDED
        )
        report(kind, name, base_request)

    for name, new_schema in new_properties.items():
        previous_schema = previous_properties.get(name)
        if previous_schema is None:
            continue
        rejected = [value for value in _sample_values(previous_schema) if not _accepts(new_schema, value)]
        if not rejected:
            continue
        request = {**base_request, name: rejected[0]}
        if "enum" in previous_schema and "enum" in new_schema:
            report(McpInputChangeKind.ENUM_VALUES_REMOVED, name, request, rejected)
        else:
            report(McpInputChangeKind.ACCEPTED_VALUES_NARROWED, name, request)

    return changes
