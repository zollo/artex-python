---
label: Working with resources
icon: stack
order: 400
---

# Working with resources

Every resource attribute on the client is a `Collection`. All collections share the same
six methods, so what you learn on tasks works on rewrite rules.

| Method | What it does |
| --- | --- |
| `list(**filters)` | List entries. Keyword arguments become query parameters. |
| `get(id)` | Fetch one entry. |
| `create(data=None, **fields)` | Create an entry from a mapping, keyword fields or both. |
| `update(id, data=None, **fields)` | Change the given fields. |
| `delete(id, **options)` | Delete an entry. |
| `action(name, id=None, **fields)` | Run another operation, such as `control` on a task. |

Results are plain Python data: dictionaries, lists, strings and numbers, exactly as the
server's JSON decodes. The client does not wrap them in model classes, so a new field on
the server shows up without a client release.

## List

```python
tasks = client.tasks.list()
high = client.findings.list(task=3, severity="high")
```

Most ARTEX list routes wrap the list in an envelope such as `{"tasks": [...]}`. `list()`
removes the envelope and returns the list. `list_raw()` returns the response as the server
sent it, which you need when the envelope carries more than the list:

```python
page = client.assets.list_raw(limit=50, offset=0)
print(page["total"], len(page["assets"]))
```

Query parameter values are encoded for you: `None` is dropped, `True` and `False` become
`true` and `false`, and a list sends the parameter once per item.

## Get

```python
task = client.tasks.get(3)
agent = client.agents.get("recon")
```

Some resources have no route for a single entry. `get` then fetches the list and returns
the matching entry, and raises `NotFoundError` when there is none, so the call behaves the
same either way. The [resource table](../reference/resource-table.md) shows which is which.

Most resources are identified by `id`. Agents and custom tools use `key`, and skills use
`name`.

## Create

A mapping, keyword fields, or both. Keyword fields win when a key appears twice.

```python
client.task_categories.create(name="External")
client.task_categories.create({"name": "External"})

template = {"name": "Web baseline", "goal": "..."}
client.task_templates.create(template, name="Web baseline (copy)")
```

## Update

```python
client.tasks.update(3, name="Acme web (week 2)", pinned=True)
client.intercept_rules.update(12, enabled=False)
```

You pass only the fields that change, on every resource. The API itself updates resources
in three different ways, and `update` hides the difference. [How updates
behave](updates.md) explains what happens underneath and when to pass `merge=False`.

## Delete

```python
client.task_categories.delete(4)
client.tasks.delete(3, delete_findings=True)
client.companies.delete(2, delete_assets=True)
```

Options, where a route takes any, are sent in the request body.

## Actions

Operations beyond the five above are named actions on the resource's spec.

```python
client.tasks.action("control", 3, action="pause")
client.tasks.action("outcome", 3)                 # a GET action
client.findings.action("stats")                   # an action that needs no id
client.proxy_pool.action("check", 5)
```

For a `GET` action the fields are sent as query parameters, otherwise as the JSON body.
An unknown action name raises `UnsupportedOperationError` and lists the known ones.

The common actions also have methods of their own, so you rarely call `action` directly:

```python
client.tasks.pause(3)
client.findings.retest(17)
client.llm_profiles.activate(2)
```

To see what a resource offers at runtime:

```python
spec = client.tasks.spec
print(spec.operations)             # ('list', 'get', 'create', 'update', 'delete')
for name, action in spec.actions.items():
    print(name, action.method, action.path, action.help)
```

## Nested resources

Some resources belong to a task or an agent. You reach them through the owner:

```python
goals = client.tasks.goals(3)
goals.create(text="Check the password reset flow")
goals.list()

client.tasks.scope(3).list()
client.tasks.credentials(3).list()
client.agents.triggers("recon").create(interval_sec=600)
```

Each call returns a `Collection` bound to that owner, with the same six methods.

## Operations a resource does not have

Where the API has no route for an operation, the method raises
`UnsupportedOperationError` and says what the resource does support:

```python
client.findings.create(title="x")
# UnsupportedOperationError: findings cannot be created through the ARTEX API
# (supported: list, get, update, delete)
```

| Resource | Missing | Why |
| --- | --- | --- |
| `findings` | `create` | ARTEX agents record findings. The API lets you review, edit and delete them. |
| `assets` | `get`, `update` | Assets are created and deleted in batches and read through `list`. |
| `task-scope`, `task-credentials` | `update` | Delete the row and create a new one. |
| `task-archives` | `create`, `update` | Archive a task with `client.tasks.archive(id)`. |

## The resource table

`artex_client.SPECS` maps each resource name to a `ResourceSpec`. It is the single
description of the API that both the library and the command line are built from.

```python
from artex_client import SPECS

for name, spec in SPECS.items():
    print(name, spec.path, spec.operations, list(spec.actions))
```

[!ref](../reference/resource-table.md)
