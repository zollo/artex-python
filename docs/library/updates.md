---
label: How updates behave
icon: sync
order: 300
---

# How updates behave

The ARTEX API updates resources in three different ways. `update` gives all three the same
behaviour: you pass the fields that change, and the rest of the entry stays as it is.

| Style | HTTP | What the server does | Resources |
| --- | --- | --- | --- |
| Partial | `PATCH` (and `PUT` or `POST` on a few routes) | Changes only the fields it receives. | Tasks, findings, conversations, agents and most others |
| Replace | `PUT` | Replaces the whole entry with the body. | Intercept rules, asset intercept rules, task intercept rules, traffic hooks, rewrite rules, custom tools |
| Save | `POST` to the collection, with the id in the body | Stores the body as the entry with that id. | LLM profiles, MCP servers |

The [resource table](../reference/resource-table.md) names the style of each resource.

## Merging

For the replace and save styles, a body with one field would wipe the others. So `update`
first reads the current entry, merges your fields into it and sends the result:

```python
client.intercept_rules.update(3, enabled=False)
# 1. GET the rules, find rule 3
# 2. send rule 3 with enabled set to False and every other field as it was
```

This costs one extra request. For the partial style there is no merge and no extra request.

## Secrets survive the round trip

Resources such as LLM profiles hold secrets, for example an API key. The server masks them
in listings, and keeps the stored value when it receives the mask back. Merging therefore
does not overwrite a secret with its mask:

```python
client.llm_profiles.update(4, model="another-model")   # the API key is unchanged
```

To change a secret, pass the new value as a field.

## Sending exactly what you give

Pass `merge=False` to skip the read and send your body as it is. Use it when you already
hold the full entry, or when you mean to clear the fields you leave out.

```python
rule = client.intercept_rules.get(3)
rule["enabled"] = False
client.intercept_rules.update(3, rule, merge=False)
```

`merge=True` forces a merge on a partial resource, which is rarely useful.

On the command line the same switch is `--no-merge`:

```bash
artex-cli intercept-rules update 3 -d @rule.json --no-merge
```

## Concurrent changes

A merge reads and then writes. If someone else changes the same entry between the two, the
write puts back the older values of the fields you did not pass. For replace and save
resources that several people edit at once, keep the window short or coordinate the change.

## Updates that go to a different route

A few resources are updated through a route of their own. `update` handles this, and the
resource classes add clearer methods on top:

| Resource | `update` sends | Clearer method |
| --- | --- | --- |
| `companies` | `POST /companies/{id}/scope` | `client.companies.set_scope(id, scope, reason="", reset=False)` |
| `skills` | `PUT /skills/{id}/meta` | `client.skills.update(name, description=...)` for metadata, `write_file` for content |

## Settings

`client.settings` is a single document, not a collection. `client.settings.update(...)`
changes the settings you pass and leaves the others as they are.

```python
client.settings.update(worker_count=2)
```
