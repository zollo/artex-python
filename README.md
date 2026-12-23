# artex-client

A Python client and command line tool for [ARTEX](https://github.com/BaaRai/artex), the
self-hosted penetration testing platform. It talks to the JSON API that the ARTEX panel
serves under `/api`.

- Python 3.12, 3.13 and 3.14
- No dependencies outside the standard library
- Create, read, update and delete for 32 resources, from tasks and findings to LLM
  profiles and traffic rules
- `artex-cli`, a command line tool generated from the same resource table as the library
- Works with official ARTEX and with the [ARTEX070](https://github.com/linminer/ARTEX070)
  distribution, and tells the two apart by itself
- Profiles for several ARTEX instances, a setup wizard, and `sync` to copy settings from
  one instance to another

Full documentation: <https://zollo.github.io/artex-python/>

## Install

```bash
pip install git+https://github.com/zollo/artex-python
```

For development:

```bash
git clone https://github.com/zollo/artex-python && cd artex-python
pip install -e ".[dev]"
pytest
```

### Container

`artex-cli` is published as a container image, `ghcr.io/zollo/artex-python`, for
`linux/amd64` and `linux/arm64`. It is public, so no registry login is needed.

```bash
docker pull ghcr.io/zollo/artex-python:latest
docker run --rm -e ARTEX_URL -e ARTEX_TOKEN ghcr.io/zollo/artex-python:latest tasks list -o table
```

Tags: `latest` is the current `main`, `X.Y.Z` and `X.Y` are releases (from the first release
on), and `sha-<commit>` is one commit. To build it yourself, run `docker build -t artex-cli .`

The entry point is `artex-cli`, so everything after the image name goes to the tool. It runs
as an unprivileged user (uid 10001) in `/work`, and `login` saves the session to
`/config/config.json`.

Pass the server address and credentials with `-e`, an env file, or a saved login in a volume:

```bash
# An env file: ARTEX_URL=... and ARTEX_TOKEN=..., one per line, no quotes
docker run --rm --env-file artex.env ghcr.io/zollo/artex-python:latest tasks list

# Log in once, keep the session in a volume
docker volume create artex-config
docker run --rm -it -v artex-config:/config ghcr.io/zollo/artex-python:latest --url https://artex.example login
docker run --rm     -v artex-config:/config ghcr.io/zollo/artex-python:latest tasks list
```

Export findings into a directory on the host. `--user` makes the file belong to you:

```bash
mkdir -p exports
docker run --rm --env-file artex.env --user "$(id -u):$(id -g)" -v "$PWD/exports:/work" \
  ghcr.io/zollo/artex-python:latest \
  api GET /exploration/findings/export -p format=csv -p scope=all --output-file findings.csv
```

Inside a container `127.0.0.1` is the container itself. To reach a server on your own
machine, add `--network host` on Linux, or set `ARTEX_URL=http://host.docker.internal:8787`
with Docker Desktop.

The [container page](https://zollo.github.io/artex-python/getting-started/container/) covers
tags, credentials, file ownership, a private CA, and examples for cron, Compose and GitHub
Actions.

## Library

```python
from artex_client import ArtexClient, NotFoundError

client = ArtexClient("http://127.0.0.1:8787")
client.login("ARTEX", "your-password")  # keeps the session token on the client

# Create
company = client.companies.create(name="Acme", scope=[{"kind": "domain", "value": "acme.example"}])
task = client.tasks.create(
    name="Acme web",
    description="External test of the Acme shop",
    goal="Assess shop.acme.example for authentication bypass. Success is a reproducible "
    "request that reaches an authenticated page without valid credentials.",
    company_ids=[company["id"]],
)

# Read
for t in client.tasks.list():
    print(t["id"], t["name"], t["status"])
task = client.tasks.get(task["id"])

# Update
client.tasks.update(task["id"], name="Acme web (week 2)", pinned=True)
client.tasks.pause(task["id"])

# Delete
client.tasks.delete(task["id"], delete_findings=True)

try:
    client.tasks.get(task["id"])
except NotFoundError as err:
    print(err.status, err.message)  # 404 task not found
```

`ArtexClient.from_env()` reads `ARTEX_URL`, `ARTEX_TOKEN` and `ARTEX_FLAVOR`. Pass `verify=False` or
`verify="/path/to/ca.pem"` for a panel behind a private certificate.

### Resources

Every resource has the same five methods. Where the API has no route for one, the method
raises `UnsupportedOperationError`.

| Method | What it does |
| --- | --- |
| `list(**filters)` | List entries. Keyword arguments become query parameters. |
| `get(id)` | Fetch one entry. |
| `create(data=None, **fields)` | Create an entry from a mapping, keyword fields or both. |
| `update(id, data=None, **fields)` | Change the given fields. |
| `delete(id, **options)` | Delete an entry. |
| `action(name, id=None, **fields)` | Run another operation, such as `control` on a task. |

| Attribute | CLI name | Supports |
| --- | --- | --- |
| `client.tasks` | `tasks` | list, get, create, update, delete |
| `client.tasks.goals(task_id)` | `task-goals` | list, get, create, update, delete |
| `client.tasks.constraints(task_id)` | `task-constraints` | list, get, create, update, delete |
| `client.tasks.scope(task_id)` | `task-scope` | list, get, create, delete |
| `client.tasks.credentials(task_id)` | `task-credentials` | list, get, create, delete |
| `client.tasks.intercept_rules(task_id)` | `task-intercept-rules` | list, get, create, update, delete |
| `client.task_categories` | `task-categories` | list, get, create, update, delete |
| `client.task_templates` | `task-templates` | list, get, create, update, delete |
| `client.task_archives` | `task-archives` | list, get, delete, restore |
| `client.assets` | `assets` | list, create, delete (in batches) |
| `client.companies` | `companies` | list, get, create, update (scope), delete |
| `client.findings` | `findings` | list, get, update, delete, export |
| `client.conversations` | `conversations` | list, get, create, update, delete |
| `client.agents` | `agents` | list, get, create, update, delete |
| `client.agents.triggers(agent_key)` | `agent-triggers` | list, get, create, update, delete |
| `client.llm_profiles` | `llm-profiles` | list, get, create, update, delete |
| `client.mcp_servers` | `mcp-servers` | list, get, create, update, delete |
| `client.skills` | `skills` | list, get, create, update, delete, plus files |
| `client.custom_tools` | `custom-tools` | list, get, create, update, delete |
| `client.notify_channels` | `notify-channels` | list, get, create, update, delete |
| `client.proxy_pool` | `proxy-pool` | list, get, create, update, delete |
| `client.intercept_rules` | `intercept-rules` | list, get, create, update, delete |
| `client.asset_intercept_rules` | `asset-intercept-rules` | list, get, create, update, delete |
| `client.traffic_hooks` | `traffic-hooks` | list, get, create, update, delete |
| `client.rewrite_rules` | `rewrite-rules` | list, get, create, update, delete |

Also: `client.settings.get()` and `.update(...)`, and `client.workspace` for files
(`list`, `read`, `write`, `mkdir`, `upload`, `download`, `delete`).

Findings have no `create`: ARTEX agents record them, and the API lets you review, edit and
delete them. Assets have no single-entry `get` or `update`.

### How updates behave

The ARTEX API updates resources in three different ways, and `update` hides the difference:

- **Partial** (`PATCH`): only the fields you pass are sent. Tasks, findings and most others.
- **Replace** (`PUT`): the server replaces the whole entry. Intercept rules, traffic hooks,
  rewrite rules and custom tools.
- **Save** (`POST` with the id): LLM profiles and MCP servers.

For the last two, `update` first reads the current entry and merges your fields into it, so
`client.intercept_rules.update(3, enabled=False)` changes one field and keeps the rest.
Secrets are safe through this round trip: the server masks them in listings and keeps the
stored value when it receives the mask back. Pass `merge=False` to send exactly what you give.

### Anything else

The API has about 340 routes. Those without a method of their own are one call away:

```python
client.request("GET", "/exploration/graph", params={"task": 3})
client.post("/traffic/replay", {"id": "..."})
```

### Errors

All errors derive from `ArtexError`. A non-2xx answer raises `APIError` or a subclass
(`BadRequestError`, `AuthenticationError`, `ForbiddenError`, `NotFoundError`, `ConflictError`,
`RateLimitError`, `ServerError`) with `status`, `message` and `body`. A server that cannot be
reached raises `ArtexConnectionError`.

Two server habits to know about:

- `assets.create` answers 200 even when it rejects an entry. Check `errors` in the result.
- `tasks.scope(id).create` returns the new row with `id` 0. Read the real id from `list()`.

## Command line

```bash
artex-cli --url http://127.0.0.1:8787 login          # prompts for the password
artex-cli status
artex-cli resources -o table                         # every resource and what it supports

artex-cli tasks list -o table
artex-cli tasks get 3
artex-cli tasks create -d @task.json -s name="Acme web"
artex-cli tasks update 3 -s pinned=true
artex-cli tasks action control 3 -s action=pause
artex-cli tasks delete 3 -s delete_findings=true

artex-cli task-goals create --task 3 -s text="Check the password reset flow"
artex-cli intercept-rules update 12 -s enabled=false
artex-cli findings list -p task=3 -p severity=high
artex-cli api GET /exploration/findings/export -p format=csv -p scope=all --output-file findings.csv
```

- `-d/--data` takes inline JSON, `@file`, or `-` for standard input.
- `-s/--set key=value` sets one field. The value is read as JSON when it parses (`true`,
  `5`, `[1,2]`) and as text otherwise.
- `-p/--param key=value` adds a query parameter.
- `delete` asks for confirmation. Pass `-y` in scripts.
- `python -m artex_client` runs the same tool.

`login` saves the server address and session token to `~/.config/artex/config.json`,
readable by you only. The saved token is sent only to the server that issued it. The
environment variables `ARTEX_PROFILE`, `ARTEX_URL`, `ARTEX_TOKEN`, `ARTEX_PASSWORD` and
`ARTEX_CONFIG` override the file, and `--password-stdin` reads the password from a pipe.

### Several instances: profiles

A profile is one ARTEX instance: its address, your session and its TLS options. Save as
many as you need. One is the active profile, which every command uses unless you name
another.

```bash
artex-cli setup                              # wizard: name, address, login, active profile
artex-cli profiles list -o table             # see the profiles; the token is never shown
artex-cli profiles show                      # the profile in use
artex-cli profiles use lab                   # make another one active
artex-cli --profile prod tasks list          # use one for a single command
artex-cli profiles remove lab
```

`setup` asks for each value, checks the server and logs in. Run it again to add or change
a profile. In a script, `artex-cli --profile staging --url https://staging.example login
--password-stdin` creates a profile without questions. `ARTEX_PROFILE` picks a profile for
a whole shell. A config file from an earlier version becomes a profile named `default`.

### Sync settings between instances

```bash
artex-cli sync --to lab --dry-run            # what would change on lab
artex-cli sync --to lab                      # show the changes, ask, then make them
artex-cli sync --from prod --to lab --to staging --only settings,intercept-rules --yes
artex-cli sync --to lab --all                # also the kinds that hold secrets, without the secrets
```

`sync` makes the targets match the source (the profile in use, or `--from`). It prints
every change before it makes any, and asks unless you pass `--yes`.

| Kind | Matched by |
| --- | --- |
| `settings` (the ones that are not secrets and not tied to one instance) | |
| `task-categories`, `task-templates` | Name |
| `intercept-rules`, `rewrite-rules`, `traffic-hooks` | Name |
| `asset-intercept-rules` (not the built-in ones) | Kind and pattern |
| `skills` (text files) | Name |
| With `--all`: `llm-profiles`, `mcp-servers`, `notify-channels`, `proxy-pool`, `custom-tools` | Name, label or key |

- It only creates and updates. `--prune` also deletes what exists only on the target.
- `--only` and `--skip` choose kinds.
- `--all` adds the kinds that hold secrets. The API never returns a stored secret, so they
  are copied **without** it: no API key, token, env value, header value, proxy or webhook
  address. `sync` warns about this and lists what each new entry comes without. A new entry
  does not work until you enter its secret on the target, and a secret the target already
  has is kept. A proxy pool entry is only its address, so it is never created, and the
  target refuses a channel that is only a webhook.
- Search keys and proxies in the settings are never copied, for the same reason.
- If a target refuses a change, the rest still run and the exit code is 1.

On a fresh server, set the first password with the setup token it prints at startup:

```bash
artex-cli --url http://127.0.0.1:8787 init --setup-token <token>
```

Exit codes: 0 success, 1 the server returned an error, 2 bad usage, 3 the server could not
be reached.

## Examples

Runnable scripts are in [`examples/`](examples):

- [`export_findings.py`](examples/export_findings.py): export findings with the library
- [`export_findings_raw.py`](examples/export_findings_raw.py): the same with only the
  standard library, without this package
- [`export_findings.sh`](examples/export_findings.sh): the same with `artex-cli`
- [`scan_and_report.py`](examples/scan_and_report.py): start a task, wait for it to
  finish and report on its findings
- [`github-actions/scan-and-report.yml`](examples/github-actions/scan-and-report.yml): a
  sample GitHub Actions workflow that runs that script

### Scan from GitHub Actions

Copy [`examples/github-actions/scan-and-report.yml`](examples/github-actions/scan-and-report.yml)
to `.github/workflows/` in your repository and add the secrets `ARTEX_URL` and
`ARTEX_TOKEN`. Run it from the Actions tab with a task name and goal. The job starts the
task, waits until it is `done`, `failed` or `timeout`, writes a table of the findings to
the job summary, keeps `summary.md`, `findings.json` and ARTEX's own `report.md` as an
artifact, and fails when an open finding is `high` or worse (`--fail-on`).

```bash
# The same from a shell
python examples/scan_and_report.py --name "Acme web" --goal "Assess shop.acme.example ..." \
  --wait-minutes 120 --fail-on high --report-dir artex-report
```

Exit codes: 0 done and clean, 1 a finding reached `--fail-on`, 2 bad usage, 3 server
error, 4 the task failed or timed out, 5 still going when the wait ran out. The
[guide](https://zollo.github.io/artex-python/guides/scan-in-github-actions/) has the
options, the outputs and a scheduled variant.

## Security notes

- The session token is a bearer credential. Use `https://` for any panel that is not on
  localhost.
- Redirects are refused, so the token is never replayed to another address.
- ARTEX runs offensive tooling. Only point tasks at systems you are authorised to test.

## Documentation

The documentation site is built with [Retype](https://retype.com) from the pages under
`docs/` and published to GitHub Pages by `.github/workflows/docs.yml`. To preview it:

```bash
npm install --global retypeapp
retype start
```

`docs/reference/resource-table.md` is generated. After changing `resources.SPECS`, run
`python scripts/gen_resource_docs.py`.

## Versions and releases

Versions follow [Semantic Versioning](https://semver.org) and are worked out from the commit
history, so pull request titles are [conventional commits](https://www.conventionalcommits.org):
`feat: ...` raises the minor version, `fix: ...` the patch version, and `feat!: ...` marks a
breaking change. A workflow keeps a release pull request open with the next version and the
changelog. Merging it tags the release, publishes it on GitHub and publishes the container
image. See [CHANGELOG.md](CHANGELOG.md) and `docs/project/releasing.md`.

## Licence

AGPL-3.0, the same licence as ARTEX. See [LICENSE](LICENSE).
