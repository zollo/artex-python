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
artex-cli sync --to lab --all                # also the kinds that hold secrets, without the secrets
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
| `skills` | Name | Agent skills, file by file. Only files that differ are written. Files that are not text are left out and counted in the plan. |

Ids differ between instances, so entries are matched by name, ignoring case and extra
spaces. A name that more than one entry has, on either side, is skipped and reported.

Kinds are written in the order of the table, so a template finds its category.

## Kinds that hold secrets: `--all`

Five more kinds hold secrets: API keys, tokens, proxy addresses. The ARTEX API never returns
a stored secret, so `sync` cannot copy one, and it leaves these kinds out unless you ask
for them with `--all` or name them in `--only`. It then copies everything **but** the
secret.

| Kind | Matched by | What is copied | What is not |
| --- | --- | --- | --- |
| `llm-profiles` | Name | Provider format, address, model, limits, prices and the other options. | The API key, the proxy and custom headers. |
| `mcp-servers` | Name | Transport, command, arguments, address, options. | The value of every env entry that has one. |
| `notify-channels` | Name | Kind, mode, filter, rate limit and the open part of the configuration. | Webhook addresses, signing secrets and passwords. |
| `proxy-pool` | Label | The label and whether the entry is enabled, for entries the target already has. | The address. A new entry cannot be created. |
| `custom-tools` | Key | Description, schema, agents and how the tool runs. | Header values, the proxy and the body of an HTTP tool. |

`sync` warns before the plan, and every new entry lists what it comes without:

```
WARNING: llm-profiles, mcp-servers, notify-channels, proxy-pool, custom-tools hold secrets, and the API never returns a stored secret.
  They are copied WITHOUT their secrets: API keys, tokens, env values, header values,
  proxies and webhook addresses. A new entry will not work until you enter its secret
  on the target. A secret the target already has is kept as it is.
prod (https://artex.example) -> lab (http://127.0.0.1:8787)
  create llm-profiles "primary": WITHOUT proxy, api_key
  create mcp-servers "scanner": WITHOUT env.API_KEY
  create notify-channels "slack ops": WITHOUT config.webhook
  skip   proxy-pool "exit1": its address is a secret the API does not return; add it on the target by hand
  create custom-tools "lookup_ip": WITHOUT exec.headers.X-API-Key
  update custom-tools "say_hi" (description)
```

What that means in practice:

- **A new entry is incomplete.** Enter its secret on the target, in the panel or with
  `artex-cli --profile lab llm-profiles update ID -s api_key=...`, before anything uses it.
- **A secret the target already has is never changed.** Once an entry exists on both sides,
  `sync` updates its other fields and the target keeps its own key, which may differ from
  the source's.
- **The target can refuse an entry that makes no sense without its secret.** A Slack channel
  is nothing but its webhook, so the target answers `missing Webhook address`. The line is
  printed with `FAILED`, the rest still runs and the exit code is 1. Create that entry on
  the target by hand once, and later syncs keep it up to date.
- **The target can refuse to keep a secret for a new destination.** If you change an LLM
  profile's address on the source, the target will not send its stored key to the new
  address and asks for the key again. That change is reported as `FAILED` too.
- Which LLM profile is the default and which proxy is active are not synced.

!!!warning
With `--prune`, `--all` also deletes LLM profiles, MCP servers, channels, proxies and tools
that exist only on the target, together with the secrets stored in them. Read the plan.
!!!

## What is never synced

- **Secrets**, as above. The same goes for the search API keys and proxies in the settings.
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
| `--all` | Also sync the kinds that hold secrets, without the secrets. See [above](#kinds-that-hold-secrets---all). |
| `--prune` | Also delete entries that exist only on the target. Without it, `sync` only creates and updates. |
| `-n`, `--dry-run` | Show the changes and make none. |
| `-y`, `--yes` | Do not ask. Needed when there is no terminal. |

`--prune` never deletes a built-in asset rule or a built-in tool, and it deletes a template
before its category. For a skill both sides have, it also deletes the files that only the
target has. Read the plan before you confirm it: deleting a category on the target also
takes it off the tasks that use it there.

## When something fails

- Every profile involved needs a saved session. Otherwise `sync` stops before it changes
  anything and names the profile to log in to.
- Two profiles with the same address are refused.
- If the target refuses one change, for example a value its version does not allow, or does
  not answer in time, the line is printed with `FAILED` and the reason, the other changes
  still run, and the exit code is 1.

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

`plan` reads both instances and changes nothing. `apply` returns the changes that failed,
each with its `error`. `select_kinds(secrets=True)` adds the kinds that hold secrets, and
each change lists in `withheld` the secrets it comes without.
