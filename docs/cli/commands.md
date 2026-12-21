---
label: Commands
icon: command-palette
order: 300
---

# Commands

## Session and server

### login

```bash
artex-cli --url http://127.0.0.1:8787 login
artex-cli login -u ARTEX
echo "$PASSWORD" | artex-cli login --password-stdin
```

Logs in and saves the server address and session token to the [profile](profiles.md) in
use. With `--profile NAME` it creates that profile if it does not exist. The password comes
from `--password-stdin`, then `ARTEX_PASSWORD`, then a prompt.

| Option | Meaning |
| --- | --- |
| `-u`, `--username NAME` | User name. Default: the profile's, then `ARTEX`. |
| `--password-stdin` | Read the password from standard input. |

### logout

```bash
artex-cli logout
```

Ends the session on the server and removes the saved token of the profile in use. It
succeeds even when the session has already expired.

### setup, profiles and sync

```bash
artex-cli setup
artex-cli profiles list -o table
artex-cli profiles use lab
artex-cli sync --to lab --dry-run
```

`setup` adds a profile step by step, `profiles` shows the saved profiles and sets the active
one, and `sync` copies settings from one profile's instance to others. See
[Profiles](profiles.md) and [Sync between instances](sync.md).

### init

```bash
artex-cli --url http://127.0.0.1:8787 init --setup-token <token>
```

Sets the first admin password on a fresh server, using the one-time setup token the server
prints at startup. It prompts for the new password, or reads it like `login` does. If the
server issues a session, it is saved. Otherwise run `login` next.

### status

```bash
artex-cli status
```

Prints the server address, its health information, whether the password is set and whether
you are logged in. It needs no login, which makes it a good first check.

### resources

```bash
artex-cli resources -o table
artex-cli resources               # JSON, with the actions of each resource
```

Lists every resource with its operations. It does not contact the server.

### api

```bash
artex-cli api GET /stats -p task=3
artex-cli api POST /traffic/replay -s id=...
artex-cli api GET /exploration/findings/export \
  -p format=csv -p scope=all --output-file findings.csv
```

Calls any API route. The method is `GET`, `POST`, `PUT`, `PATCH` or `DELETE`. The path is
relative to `/api`.

| Option | Meaning |
| --- | --- |
| `-p`, `--param KEY=VALUE` | Query parameter. Repeatable. |
| `-d`, `--data JSON` | Request body. |
| `-s`, `--set KEY=VALUE` | One body field. Repeatable. |
| `--output-file FILE` | Write the response body to a file. |

## Resource commands

Every resource has the same operations, as far as the API supports them. `artex-cli
resources -o table` shows which ones each resource has.

### list

```bash
artex-cli tasks list -o table
artex-cli findings list -p task=3 -p severity=high
```

`-p KEY=VALUE` adds a query parameter. The values are sent as text.

### get

```bash
artex-cli tasks get 3
artex-cli agents get recon
```

### create

```bash
artex-cli tasks create -d @task.json
artex-cli tasks create -d @task.json -s name="Acme web"
artex-cli task-categories create -s name=External
cat task.json | artex-cli tasks create -d -
```

The body comes from `-d`, from `-s` fields, or from both. A `-s` field overrides the same
key in `-d`.

`assets create` also takes `--task-id ID` to attach the new assets to a task, and accepts a
list of assets as its body.

### update

```bash
artex-cli tasks update 3 -s pinned=true
artex-cli intercept-rules update 12 -s enabled=false
artex-cli intercept-rules update 12 -d @rule.json --no-merge
```

Pass only the fields that change. Where the server replaces the whole entry on update, the
tool merges your fields into the current entry first. `--no-merge` sends exactly what you
give. See [How updates behave](../library/updates.md).

### delete

```bash
artex-cli task-categories delete 4
artex-cli task-categories delete 4 5 6 -y
artex-cli tasks delete 3 -s delete_findings=true
```

`delete` takes one or more ids and asks for confirmation. Pass `-y` (`--yes`) to skip the
question. When standard input is not a terminal, `delete` refuses to run without `-y`, so a
script cannot hang on the prompt.

Options for the route go in the body, with `-s` or `-d`.

### action

```bash
artex-cli tasks action control 3 -s action=pause
artex-cli tasks action outcome 3
artex-cli findings action stats
artex-cli llm-profiles action activate -s id=4
```

Runs a named operation beyond the five above. The id is required for actions on one entry
and left out for actions on the whole collection. For an action that reads (a `GET`), `-s`
fields are sent as query parameters.

```bash
artex-cli tasks action --help     # the actions and what each expects
```

## Nested resources

Resources that belong to a task or an agent take the owner's id as an option:

```bash
artex-cli task-goals list --task 3
artex-cli task-goals create --task 3 -s text="Check the password reset flow"
artex-cli task-goals update g1 --task 3 -s text="Check the reset and invite flows"
artex-cli task-scope delete 9 --task 3 -y

artex-cli agent-triggers list --agent recon
artex-cli agent-triggers create --agent recon -s interval_sec=600
artex-cli agent-triggers update 2 -s interval_sec=900     # by its own id; no --agent
```

| Resource | Owner option |
| --- | --- |
| `task-goals`, `task-constraints`, `task-scope`, `task-credentials`, `task-intercept-rules` | `--task ID`, on every operation |
| `agent-triggers` | `--agent KEY`, on `list`, `get` and `create` |

## Resource names

| Command | Operations |
| --- | --- |
| `tasks` | list, get, create, update, delete |
| `task-goals` | list, get, create, update, delete |
| `task-constraints` | list, get, create, update, delete |
| `task-scope` | list, get, create, delete |
| `task-credentials` | list, get, create, delete |
| `task-intercept-rules` | list, get, create, update, delete |
| `task-categories` | list, get, create, update, delete |
| `task-templates` | list, get, create, update, delete |
| `task-archives` | list, get, delete |
| `assets` | list, create, delete |
| `companies` | list, get, create, update, delete |
| `findings` | list, get, update, delete |
| `conversations` | list, get, create, update, delete |
| `agents` | list, get, create, update, delete |
| `agent-triggers` | list, get, create, update, delete |
| `llm-profiles` | list, get, create, update, delete |
| `mcp-servers` | list, get, create, update, delete |
| `skills` | list, get, create, update, delete |
| `custom-tools` | list, get, create, update, delete |
| `notify-channels` | list, get, create, update, delete |
| `proxy-pool` | list, get, create, update, delete |
| `intercept-rules` | list, get, create, update, delete |
| `asset-intercept-rules` | list, get, create, update, delete |
| `traffic-hooks` | list, get, create, update, delete |
| `rewrite-rules` | list, get, create, update, delete |

The routes and actions behind each are in the [resource
table](../reference/resource-table.md).
