# Schema `se-x/v1` (vault Markdown frontmatter)

Status: **draft/contract reference** for current implementation (`save_source_to_md`, `save_research_note`). Existing files without `schema` remain readable (legacy v0 behavior).

## Scope

- Applies to Markdown notes saved by Se-X MCP tools into `vault/<topic>/`.
- `vault/<topic>/_index.md` is a generated index (derived artifact), not a source note.

## Common fields (current writes)

| Field | Type | Required (writer) | Notes |
|---|---|---:|---|
| `schema` | string | yes | Current writer value: `se-x/v1` |
| `kind` | string | yes | `source` or `synthesis` (current tools) |
| `title` | string | yes | Human title |
| `topic` | string | yes | Topic slug / topic name used by tool |
| `fetched_at` | string (ISO-8601 UTC) | yes | Current writer emits UTC ISO format |
| `tags` | string | no | Comma-separated tags (may be empty) |
| `query` | string | no | Query/context; may be empty |

## Source notes (`save_source_to_md`)

Required by current writer:
- `schema`, `kind=source`, `title`, `topic`, `source_url`, `normalized_url`, `url_hash`, `fetched_at`, `tags`, `query`

Optional / compatibility:
- legacy v0 notes may omit `schema` and/or some fields
- readers/search should tolerate missing/extra fields

## Synthesis notes (`save_research_note`)

Required by current writer:
- `schema`, `kind=synthesis`, `title`, `topic`, `fetched_at`, `tags`, `query`

Optional:
- `sources` (string, optional)

## Compatibility rules

- Missing `schema` => treat as legacy note (do not reject on read/search).
- Unknown extra fields => ignore (forward-compatible).
- Missing optional fields => tolerate; do not crash listing/search.
- `se-x/v2` (future): add explicit migration notes; keep backward read for `v1`/legacy where practical.

## Validation guidance (tests)

- Valid fixture: all writer-required fields present.
- Legacy fixture: no `schema` but parseable frontmatter/body.
- Invalid-ish fixture: malformed/missing frontmatter should not break vault scans/search (best-effort behavior).
