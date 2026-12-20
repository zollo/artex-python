---
label: Tasks
icon: tasklist
order: 700
---

# Tasks

A task is one penetration test: a target, a goal and the agents working on it.
`client.tasks` has the usual methods plus lifecycle controls and the task's nested
resources.

## Create, read, update, delete

```python
task = client.tasks.create(
    name="Acme web",
    description="External test of the Acme shop",
    goal="Assess shop.acme.example for authentication bypass. Success is a reproducible "
    "request that reaches an authenticated page without valid credentials.",
    company_ids=[1],
)

client.tasks.list()
client.tasks.list(company=1)        # only the tasks of one company
client.tasks.get(task["id"])
client.tasks.update(task["id"], name="Acme web (week 2)", pinned=True)
```

!!!
The server rejects a `goal` shorter than 80 characters.
!!!

### Delete

Deleting a task keeps the data it produced unless you say otherwise. Each flag removes one
kind:

```python
client.tasks.delete(
    3,
    delete_assets=False,
    delete_traffic=False,
    delete_files=False,
    delete_findings=True,
    delete_llm_records=False,
)
```

All flags default to `False`. A flag the method does not know raises `TypeError`, so a typo
cannot silently keep data you meant to remove.

## Lifecycle

| Method | What it does |
| --- | --- |
| `pause(id)` | Pause the task. |
| `resume(id)` | Resume a paused task. |
| `control(id, action)` | `action` is `pause`, `resume` or `resume_planning`. |
| `extend(id, seconds)` | Add time to the task's deadline. |
| `archive(id)` | Queue the task for archiving. |
| `set_category(id, category_id)` | Move the task into a category, or out of one with `None`. |
| `set_llm(id, profile_ids, active_profile_id=None, rotate=None)` | Set the ordered LLM profile chain. `rotate=None` keeps the current switch. |

```python
client.tasks.pause(3)
client.tasks.extend(3, seconds=3600)
client.tasks.set_llm(3, [2, 5], active_profile_id=2, rotate=True)
client.set_active_task(3)      # on the client: make it the active task
```

## Actions

These have no method of their own. Call them with `action`:

| Action | What it does |
| --- | --- |
| `outcome` | Outcome summary |
| `coverage` | Asset coverage estimate |
| `egress` | Sandbox egress allowlist and decisions |
| `lessons` | Lessons extracted from the task |
| `retarget` | Point the task at a new target |
| `rerun-blocked` | Rerun blocked intents |
| `clear-timeout` | Remove the task deadline |

```python
client.tasks.action("outcome", 3)
client.tasks.action("clear-timeout", 3)
```

```bash
artex-cli tasks action outcome 3
artex-cli tasks action extend 3 -s seconds=3600
```

## Nested resources

Each call returns a collection bound to the task.

| Call | CLI name | Holds | Operations |
| --- | --- | --- | --- |
| `client.tasks.goals(task_id)` | `task-goals` | Goals of the task | list, get, create, update, delete |
| `client.tasks.constraints(task_id)` | `task-constraints` | Allow and deny constraints | list, get, create, update, delete |
| `client.tasks.scope(task_id)` | `task-scope` | Test scope rows | list, get, create, delete |
| `client.tasks.credentials(task_id)` | `task-credentials` | Test accounts declared for the task | list, get, create, delete |
| `client.tasks.intercept_rules(task_id)` | `task-intercept-rules` | Asset interception rules of the task | list, get, create, update, delete, toggle |

```python
goals = client.tasks.goals(3)
goal = goals.create(text="Check the password reset flow")
goals.update(goal["id"], text="Check the password reset and invite flows")
goals.delete(goal["id"])
```

```bash
artex-cli task-goals list --task 3 -o table
artex-cli task-goals create --task 3 -s text="Check the password reset flow"
```

!!!warning
`client.tasks.scope(id).create(...)` returns the new row with `id` 0. Read the real id from
`list()`.
!!!

Scope rows and credentials cannot be updated. Delete the row and create a new one.

## Assets of a task

```python
client.tasks.attach_assets(3, [41, 42], source_summary="imported from the kickoff sheet")
client.tasks.detach_asset(3, 41)
client.assets.list(task_id=3)
```

## Categories, templates and archives

```python
category = client.task_categories.create(name="External")
client.tasks.set_category(3, category["id"])

client.task_templates.create(name="Web baseline", goal="...")
client.task_templates.list()

client.tasks.archive(3)             # queue the task for archiving
client.task_archives.list()
client.task_archives.restore(7)     # queue a restore
client.task_archives.delete(7)
```

Archives are created by archiving a task, so `task_archives` has no `create` or `update`.
