---
label: Sync between instances
icon: sync
order: 160
---

# Sync settings between instances

`artex-cli sync` makes the configuration of one or more instances match another. Each
instance is a [profile](profiles.md) with a saved session.

```bash
artex-cli sync --to lab --dry-run            # what would change on lab
artex-cli sync --to lab                      # show the changes, ask, then make them
artex-cli sync --from prod --to lab --to staging --yes
```

The source is the profile in use unless you pass `--from`. The sync is one way: nothing on
the source changes.

## What you see

`sync` prints its plan first, one line per change, and asks before it changes anything:

```
prod (https://artex.example) -> lab (http://127.0.0.1:8787)
  update settings workers=5, noise_profile="quiet"
  create task-categories "Web apps"
  create task-templates "Web baseline"
  update intercept-rules "ask curl" (action, priority)
  skip   rewrite-rules "auth": it holds a sensitive value the API does not return; create it on the target by hand
Apply these changes? [y/N]
```

The plan goes to standard error. Standard output gets the same as JSON, for scripts, with
`"applied": true` once the changes were made. `-o table` prints the plan only.

## What is synced

| Kind | Matched by | What is copied |
| --- | --- | --- |
| `settings` | | The server settings that mean the same everywhere: traffic capture and retention, workers and the task concurrency cap, the LLM pool switches, web search on/off and backend, constraint injection, the notification switch and limits, the noise profile and the like. |
| `task-categories` | Name | The name. |
| `task-templates` | Name | Name, description, goal, intercept rules and the category, which is looked up by name on the target. |
| `intercept-rules` | Name | Command approval rules, built-in ones included. |
| `asset-intercept-rules` | Kind and pattern | Global asset rules you added. Built-in ones are left alone. |
| `rewrite-rules` | Name | Traffic rewrite rules. |
| `traffic-hooks` | Name | Traffic tamper hooks, with their source. |

Ids differ between instances, so entries are matched by name, ignoring case and extra
spaces. A name that more than one entry has, on either side, is skipped and reported.

Kinds are written in the order of the table, so a template finds its category.

## What is not synced

- **Secrets and anything the API masks.** LLM profiles, MCP servers, notification channels,
  the proxy pool, custom tools and skills are not synced: the API never returns their keys,
  so a copy would arrive without them. The same goes for the search API keys and proxies in
  the settings.
- **Settings that belong to one instance**: `triage_profile_id` (an id of that instance),
  `python_interpreter` (a path on that host) and `notify_public_base_url` (its own address).
- **A rewrite rule with a sensitive action that the target does not have yet.** It is
  skipped with a note. Once you have created it on the target, later syncs update it and
  the target keeps its own stored value.
- **Work data**: tasks, findings, assets, companies, agents and conversations.
- A setting that the target's version does not know is left out.

## Options

| Option | Meaning |
| --- | --- |
| `--to PROFILE` | Target profile. Required. Repeat it for several targets. |
| `--from PROFILE` | Source profile. Default: the profile in use. |
| `--only KINDS` | Sync only these kinds, comma separated: `--only settings,intercept-rules`. |
| `--skip KINDS` | Leave these kinds out. |
| `--prune` | Also delete entries that exist only on the target. Without it, `sync` only creates and updates. |
| `-n`, `--dry-run` | Show the changes and make none. |
| `-y`, `--yes` | Do not ask. Needed when there is no terminal. |

`--prune` never deletes a built-in asset rule, and it deletes a template before its
category. Read the plan before you confirm it: deleting a category on the target also
takes it off the tasks that use it there.

## When something fails

- Every profile involved needs a saved session. Otherwise `sync` stops before it changes
  anything and names the profile to log in to.
- Two profiles with the same address are refused.
- If the target refuses one change, for example a value its version does not allow, the
  line is printed with `FAILED` and the reason, the other changes still run, and the exit
  code is 1.

Run the command again at any time. A second run right after a successful one reports
`already in sync`.

## From Python

The same is available as a module:

```python
from artex_client import ArtexClient, sync

source = ArtexClient("https://artex.example", token=...)
target = ArtexClient("http://127.0.0.1:8787", token=...)

changes = sync.plan(source, target, sync.select_kinds(only=["settings", "intercept-rules"]))
for change in changes:
    print(change.describe())
failed = sync.apply(target, changes)
```

`plan` reads both instances and changes nothing. `apply` returns the changes the target
refused, each with its `error`.
