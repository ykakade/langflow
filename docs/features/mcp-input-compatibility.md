# MCP input compatibility check

Unpublished notes on the warning that appears before a flow change breaks
existing callers of its MCP tool.

An MCP client sends arguments that match the input schema the tool advertised
when the client was written. If a new state of the flow rejects those arguments,
the client's calls start to fail. The check compares the two input schemas and
lists the changes that cause this. It's advisory and never blocks publishing.

## What counts as a break

| Kind | Example |
| --- | --- |
| `required_field_added` | `region` is new and required. |
| `field_became_required` | `region` was optional and is now required. |
| `enum_values_removed` | `region` accepted `"eu"` and no longer does. |
| `accepted_values_narrowed` | `limit` was a string and is now an integer. |

Every reported change includes a sample request. Before the change is reported,
the sample is validated against both schemas: the previous schema must accept it
and the new one must reject it.

These changes aren't reported:

- Adding an optional field, or making a required field optional.
- Removing a field. The schemas allow undeclared arguments, so a request that
  still sends the field is accepted.
- A change in what a field means. Only the schema is compared.

`json_schema_from_flow` doesn't emit `enum` today, so a dropdown is advertised as
a plain string. The comparison handles `enum`, but `enum_values_removed` can't
occur for a flow until the advertised schema includes it.

## API

```text
GET /api/v1/flows/{flow_id}/versions/mcp-compatibility
```

| Query parameter | Meaning |
| --- | --- |
| `base_version_id` | The version callers use today. |
| `target_version_id` | The version about to be published. |

An omitted parameter means the saved flow. At least one is required. The caller
needs read access to the flow. Both schemas come from `json_schema_from_flow`,
the function behind `tools/list`, which reads stored data and never runs the
flow's code.

## Where the warning appears

- **Restore a version.** The MCP server serves the saved flow, so a restore
  changes the tool at once. The dialog compares the saved flow with the version
  to restore. It only does this when the flow is enabled as an MCP tool in its
  project.
- **Replace a deployed version on Fly.io.** The deployment is a Langflow server
  that advertises the flow's own inputs. The review step compares the deployed
  version with the new one.

watsonx Orchestrate deployments skip the check because their tools always take a
single `input` string, whatever the flow's inputs are.

Ordinary canvas edits aren't covered. They're saved automatically, so they have
no publish step where a warning could appear.
