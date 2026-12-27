"""Breaking-change detection between two MCP tool input schemas."""

import pytest
from jsonschema import Draft202012Validator
from langflow.helpers.mcp_compatibility import find_breaking_input_changes


def _schema(properties: dict, required: tuple[str, ...] = ()) -> dict:
    return {"type": "object", "properties": properties, "required": list(required)}


STRING = {"type": "string"}
QUERY_ONLY = _schema({"query": STRING}, ("query",))


def _summary(previous: dict, new: dict) -> list[tuple[str, str, dict]]:
    """Summarize the changes after checking that every sample shows a real break."""
    changes = find_breaking_input_changes(previous, new)
    for change in changes:
        assert Draft202012Validator(previous).is_valid(change.sample_request)
        assert not Draft202012Validator(new).is_valid(change.sample_request)
    return [(change.kind.value, change.field, change.sample_request) for change in changes]


@pytest.mark.parametrize(
    "new",
    [
        pytest.param(QUERY_ONLY, id="unchanged"),
        pytest.param(_schema({"query": STRING, "region": STRING}, ("query",)), id="optional-field-added"),
        pytest.param(_schema({"query": STRING}), id="required-field-became-optional"),
        pytest.param(_schema({}), id="field-removed"),
        pytest.param(_schema({"query": {"type": ["string", "null"]}}, ("query",)), id="type-widened"),
    ],
)
def test_compatible_changes_are_not_reported(new):
    assert _summary(QUERY_ONLY, new) == []


def test_new_required_field():
    new = _schema({"query": STRING, "region": STRING}, ("query", "region"))
    assert _summary(QUERY_ONLY, new) == [("required_field_added", "region", {"query": "example"})]


def test_optional_field_became_required():
    previous = _schema({"query": STRING, "region": STRING}, ("query",))
    new = _schema({"query": STRING, "region": STRING}, ("query", "region"))
    assert _summary(previous, new) == [("field_became_required", "region", {"query": "example"})]


def test_field_required_by_two_input_nodes_is_reported_once():
    new = _schema({"query": STRING, "region": STRING}, ("query", "region", "region"))
    assert len(_summary(QUERY_ONLY, new)) == 1


def test_removed_enum_values():
    previous = _schema({"region": {"type": "string", "enum": ["eu", "us", "apac"]}})
    new = _schema({"region": {"type": "string", "enum": ["us", "mea"]}})

    assert _summary(previous, new) == [("enum_values_removed", "region", {"region": "eu"})]
    assert find_breaking_input_changes(previous, new)[0].removed_values == ["eu", "apac"]


def test_added_enum_values_are_compatible():
    previous = _schema({"region": {"enum": ["eu"]}})
    assert _summary(previous, _schema({"region": {"enum": ["eu", "us"]}})) == []


@pytest.mark.parametrize(
    ("previous_type", "new_type", "rejected_value"),
    [
        pytest.param(STRING, {"type": "integer"}, "example", id="type-replaced"),
        pytest.param({"type": "number"}, {"type": "integer"}, 1.5, id="number-to-integer"),
        pytest.param(STRING, {"enum": ["eu"]}, "example", id="free-text-to-enum"),
        pytest.param(STRING, {"type": "array", "items": STRING}, "example", id="single-value-to-list"),
        pytest.param(
            {"type": "array", "items": STRING},
            {"type": "array", "items": {"type": "integer"}},
            ["example"],
            id="list-item-type",
        ),
    ],
)
def test_narrowed_values(previous_type, new_type, rejected_value):
    changes = _summary(_schema({"limit": previous_type}), _schema({"limit": new_type}))
    assert changes == [("accepted_values_narrowed", "limit", {"limit": rejected_value})]


def test_integer_to_number_is_compatible():
    assert _summary(_schema({"limit": {"type": "integer"}}), _schema({"limit": {"type": "number"}})) == []


def test_samples_fill_other_required_fields_with_values_both_schemas_accept():
    """The sample must fail because of the change it illustrates, not because of its filler."""
    previous = _schema({"region": {"enum": ["eu", "us"]}, "limit": STRING}, ("region",))
    new = _schema({"region": {"enum": ["us"]}, "limit": {"type": "integer"}}, ("region",))

    assert _summary(previous, new) == [
        ("enum_values_removed", "region", {"region": "eu"}),
        ("accepted_values_narrowed", "limit", {"region": "us", "limit": "example"}),
    ]


def test_every_break_is_reported():
    previous = _schema({"query": STRING, "limit": STRING})
    new = _schema({"query": STRING, "limit": {"type": "integer"}, "region": STRING}, ("query", "region"))

    assert [(kind, field) for kind, field, _ in _summary(previous, new)] == [
        ("field_became_required", "query"),
        ("required_field_added", "region"),
        ("accepted_values_narrowed", "limit"),
    ]
