"""The version endpoint that reports MCP tool input changes which break existing callers."""

import copy
import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import langflow
import pytest
from fastapi import status
from httpx import AsyncClient
from jsonschema import Draft202012Validator
from langflow.helpers.flow import json_schema_from_flow
from langflow.services.database.models.flow.model import Flow
from langflow.services.deps import session_scope

_STARTER = Path(langflow.__file__).parent / "initial_setup" / "starter_projects" / "Basic Prompting.json"


def _graph(**fields: dict) -> dict:
    """Return a real chat flow whose Chat Input also exposes ``fields``."""
    data = copy.deepcopy(json.loads(_STARTER.read_text(encoding="utf-8"))["data"])
    chat_input = next(node for node in data["nodes"] if node["data"]["type"] == "ChatInput")
    for name, overrides in fields.items():
        chat_input["data"]["node"]["template"][name] = {
            "name": name,
            "type": "str",
            "show": True,
            "advanced": False,
            "required": False,
            "value": "",
            **overrides,
        }
    return data


async def _create_flow(client: AsyncClient, headers: dict, data: dict) -> str:
    response = await client.post(
        "api/v1/flows/", json={"name": f"mcp-compat-{uuid.uuid4().hex}", "data": data}, headers=headers
    )
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return response.json()["id"]


async def _snapshot(client: AsyncClient, headers: dict, flow_id: str, data: dict) -> str:
    response = await client.post(f"api/v1/flows/{flow_id}/versions/", json={"data": data}, headers=headers)
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return response.json()["id"]


async def _check(client: AsyncClient, headers: dict, flow_id: str, **params: str):
    return await client.get(f"api/v1/flows/{flow_id}/versions/mcp-compatibility", params=params, headers=headers)


async def test_reports_a_new_required_input_between_two_versions(client: AsyncClient, logged_in_headers):
    published, draft = _graph(), _graph(region={"required": True})
    flow_id = await _create_flow(client, logged_in_headers, published)
    base = await _snapshot(client, logged_in_headers, flow_id, published)
    target = await _snapshot(client, logged_in_headers, flow_id, draft)

    response = await _check(client, logged_in_headers, flow_id, base_version_id=base, target_version_id=target)

    assert response.status_code == status.HTTP_200_OK, response.text
    body = response.json()
    assert body["compatible"] is False
    assert [(c["kind"], c["field"]) for c in body["changes"]] == [("required_field_added", "region")]
    # The sample must behave as described against the schemas tools/list really advertises.
    sample = body["changes"][0]["sample_request"]
    assert Draft202012Validator(json_schema_from_flow(SimpleNamespace(data=published))).is_valid(sample)
    assert not Draft202012Validator(json_schema_from_flow(SimpleNamespace(data=draft))).is_valid(sample)


async def test_an_added_optional_input_is_compatible(client: AsyncClient, logged_in_headers):
    flow_id = await _create_flow(client, logged_in_headers, _graph())
    target = await _snapshot(client, logged_in_headers, flow_id, _graph(region={}))

    response = await _check(client, logged_in_headers, flow_id, target_version_id=target)

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json() == {"compatible": True, "changes": []}


async def test_an_omitted_version_means_the_saved_flow(client: AsyncClient, logged_in_headers):
    """The saved flow is the base when restoring a version, and the target when checking a draft."""
    flow_id = await _create_flow(client, logged_in_headers, _graph(region={"required": True}))
    without_region = await _snapshot(client, logged_in_headers, flow_id, _graph(region={}))

    restoring = await _check(client, logged_in_headers, flow_id, target_version_id=without_region)
    publishing = await _check(client, logged_in_headers, flow_id, base_version_id=without_region)

    assert restoring.json()["compatible"] is True
    assert [c["kind"] for c in publishing.json()["changes"]] == ["field_became_required"]


async def test_at_least_one_version_is_needed(client: AsyncClient, logged_in_headers):
    flow_id = await _create_flow(client, logged_in_headers, _graph())
    response = await _check(client, logged_in_headers, flow_id)
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


async def test_a_version_of_another_flow_is_not_found(client: AsyncClient, logged_in_headers):
    flow_id = await _create_flow(client, logged_in_headers, _graph())
    other_flow_id = await _create_flow(client, logged_in_headers, _graph())
    foreign = await _snapshot(client, logged_in_headers, other_flow_id, _graph())

    response = await _check(client, logged_in_headers, flow_id, target_version_id=foreign)
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_someone_elses_flow_is_not_found(client: AsyncClient, logged_in_headers, user_two):
    async with session_scope() as session:
        flow = Flow(name=f"private-{uuid.uuid4().hex}", user_id=user_two.id, data=_graph())
        session.add(flow)
        await session.flush()
        flow_id = str(flow.id)

    response = await _check(client, logged_in_headers, flow_id, target_version_id=str(uuid.uuid4()))
    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize("broken", [{"nodes": [{"id": "broken"}], "edges": []}])
async def test_an_unreadable_graph_is_reported_without_internals(client: AsyncClient, logged_in_headers, broken):
    flow_id = await _create_flow(client, logged_in_headers, _graph())
    target = await _snapshot(client, logged_in_headers, flow_id, broken)

    response = await _check(client, logged_in_headers, flow_id, target_version_id=target)
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    assert response.json()["detail"] == "The flow's MCP tool input could not be read."
