---
label: Traffic and interception
icon: shield
order: 200
---

# Traffic and interception

Five resources control what agents may do and what happens to the traffic they send. All
five are updated with the replace style, so `update` merges your fields into the current
rule before sending it. See [How updates behave](../library/updates.md).

| Attribute | CLI name | Holds |
| --- | --- | --- |
| `client.intercept_rules` | `intercept-rules` | Command interception (approval) rules |
| `client.asset_intercept_rules` | `asset-intercept-rules` | Global asset interception rules |
| `client.tasks.intercept_rules(task_id)` | `task-intercept-rules` | Asset interception rules of one task |
| `client.traffic_hooks` | `traffic-hooks` | Traffic tamper hooks |
| `client.rewrite_rules` | `rewrite-rules` | Traffic rewrite rules |

## The common pattern

```python
rules = client.intercept_rules

rules.list()
rule = rules.get(12)
rules.update(12, enabled=False)                 # one field; the rest is kept
rules.action("toggle", 12, enabled=True)        # the dedicated enable/disable route
rules.delete(12)
```

`create` takes the rule definition as the server expects it. To see the fields, read an
existing rule, or create one in the panel first and fetch it:

```python
template = rules.get(12)
template.pop("id", None)
rules.create(template, name="Copy of rule 12")
```

Every one of the five has the `toggle` action.

## Task-level asset rules

```python
task_rules = client.tasks.intercept_rules(3)
task_rules.list()
task_rules.action("toggle", 7, enabled=False)
```

## Traffic hooks

Hooks keep their earlier versions, which you can list and roll back to:

```python
client.traffic_hooks.action("versions", 4)
client.traffic_hooks.action("rollback", 4, version=2)
```

## Other traffic routes

Routes without a method of their own, such as replaying a captured request, go through
`request`:

```python
client.post("/traffic/replay", {"id": "..."})
```

## From the command line

```bash
artex-cli intercept-rules list -o table
artex-cli intercept-rules update 12 -s enabled=false
artex-cli intercept-rules action toggle 12 -s enabled=true
artex-cli intercept-rules update 12 -d @rule.json --no-merge

artex-cli task-intercept-rules list --task 3
artex-cli traffic-hooks action versions 4
artex-cli traffic-hooks action rollback 4 -s version=2
artex-cli rewrite-rules delete 9 -y
```
