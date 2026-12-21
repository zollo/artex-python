---
label: Python API
icon: code-square
order: 400
---

# Python API

Everything below is importable from `artex_client`.

```python
from artex_client import (
    ArtexClient, Response,
    SPECS, ResourceSpec, Action, Collection,
    ArtexError, ArtexConnectionError, UnsupportedOperationError,
    APIError, BadRequestError, AuthenticationError, ForbiddenError,
    NotFoundError, ConflictError, RateLimitError, ServerError,
    __version__,
)
```

The package ships a `py.typed` marker, so type checkers read its annotations.

Two modules back the command line tool and can be used on their own:
`artex_client.sync` ([Sync between instances](../cli/sync.md#from-python)) with `plan`,
`apply`, `select_kinds`, `KINDS` and `Change`, and `artex_client.profiles`, which reads and
writes the [profiles file](../cli/configuration.md#the-config-file).

## ArtexClient

```python
ArtexClient(base_url="http://127.0.0.1:8787", *, token=None, timeout=30.0,
            verify=True, trust_env=True, user_agent=None)
ArtexClient.from_env(**kwargs)
```

| Member | Signature | Returns |
| --- | --- | --- |
| `request` | `(method, path, *, params=None, json=None, data=None, headers=None, raw=False, timeout=None)` | Decoded response, or `Response` with `raw=True` |
| `get` | `(path, **params)` | Decoded response |
| `post`, `put`, `patch`, `delete` | `(path, json=None, **kwargs)` | Decoded response |
| `upload` | `(path, files, *, field="file", params=None)` | Decoded response |
| `collection` | `(name, parent=None)` | `Collection` |
| `auth_status` | `()` | `dict` |
| `login` | `(username, password)` | The token, `str` |
| `init_password` | `(password, setup_token)` | The token, or `None` |
| `change_password` | `(old_password, new_password)` | Decoded response |
| `logout` | `()` | `None` |
| `me` | `()` | `dict` |
| `health` | `()` | `dict` |
| `ready` | `()` | Decoded response |
| `stats` | `(task=None)` | `dict` |
| `set_active_task` | `(task_id)` | Decoded response |

Attributes: `base_url`, `token`, `timeout`, `user_agent`, and one per resource, listed in
[The client](../library/client.md#resources).

## Response

A frozen dataclass returned by `request(..., raw=True)` and by `findings.export`.

| Member | Type | Meaning |
| --- | --- | --- |
| `status` | `int` | HTTP status code |
| `headers` | `Mapping[str, str]` | Response headers |
| `content` | `bytes` | The body |
| `text` | `str` | The body decoded as UTF-8, with undecodable bytes replaced |
| `json()` | any | The body decoded as JSON, or `None` when empty |
| `filename` | `str \| None` | The file name from `Content-Disposition` |

## Collection

```python
Collection(client, spec, parent=None)
```

| Member | Signature |
| --- | --- |
| `list` | `(**params)` |
| `list_raw` | `(**params)` |
| `get` | `(id, **params)` |
| `create` | `(data=None, /, **fields)` |
| `update` | `(id, data=None, /, *, merge=None, **fields)` |
| `delete` | `(id, data=None, /, **options)` |
| `action` | `(name, id=None, data=None, /, **fields)` |
| `spec` | The `ResourceSpec` |
| `parent` | The owner's id for a nested resource, else `None` |

An id is a `str` or an `int`.

### Methods some resources add

| Resource | Methods |
| --- | --- |
| `tasks` | `control`, `pause`, `resume`, `extend`, `archive`, `set_llm`, `set_category`, `goals`, `constraints`, `scope`, `credentials`, `intercept_rules`, `attach_assets`, `detach_asset` |
| `task_archives` | `restore` |
| `assets` | `iter`, `counts`; `create` and `delete` work on batches |
| `companies` | `set_scope` |
| `findings` | `set_status`, `set_severity`, `retest`, `stats`, `export` |
| `conversations` | `send`, `messages`, `stop` |
| `agents` | `triggers` |
| `llm_profiles` | `activate` |
| `mcp_servers` | `tools`, `refresh` |
| `skills` | `files`, `read_file`, `write_file`, `delete_file` |
| `settings` | `get`, `update` |
| `workspace` | `list`, `read`, `write`, `mkdir`, `upload`, `download`, `delete` |

## ResourceSpec

A frozen dataclass that says how one resource maps onto the HTTP API. Paths are templates
relative to `/api`.

| Field | Default | Meaning |
| --- | --- | --- |
| `name` | | Registry name, also the command line name |
| `help` | | One-line description |
| `path` | | Collection path |
| `parent` | `None` | `"task"` or `"agent"` for a nested resource |
| `list_key` | `None` | Key that wraps the list in the response |
| `id_field` | `"id"` | Field that identifies an entry |
| `item_path` | `None` | Path of one entry. Defaults to `<path>/{id}` |
| `get` | `"list"` | `"item"` to fetch the entry, `"list"` to find it in the list, `None` if unsupported |
| `create` | `"POST"` | HTTP method, or `None` if unsupported |
| `create_path` | `None` | Path for create, when it differs from `path` |
| `update` | `"PATCH"` | HTTP method, or `None` if unsupported |
| `update_path` | `None` | Path for update, when it differs from `item_path` |
| `update_style` | `"partial"` | `"partial"`, `"replace"` or `"upsert"` |
| `delete` | `"DELETE"` | HTTP method, or `None` if unsupported |
| `actions` | `{}` | Mapping of action name to `Action` |
| `operations` | (property) | Tuple of the supported operation names |

## Action

| Field | Default | Meaning |
| --- | --- | --- |
| `method` | | HTTP method |
| `path` | | Path template |
| `help` | `""` | What it does or what body it expects |
| `needs_id` | `True` | Whether the action works on one entry |

## SPECS

`dict[str, ResourceSpec]`, keyed by resource name, in the order the command line lists
them. See the [resource table](resource-table.md).

## Exceptions

See [Errors](../library/errors.md).
