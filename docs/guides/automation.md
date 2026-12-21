---
label: Automation recipes
icon: zap
order: 200
templating: false
---

# Automation recipes

Short patterns for scripts and scheduled jobs.

## Keep a token between runs

Log in once, store the token somewhere private and reuse it. Log in again only when the
server says the session is gone.

```python
import os
from pathlib import Path
from artex_client import ArtexClient, AuthenticationError

TOKEN_FILE = Path.home() / ".cache" / "artex-token"

def connect() -> ArtexClient:
    client = ArtexClient(os.environ["ARTEX_URL"])
    if TOKEN_FILE.exists():
        client.token = TOKEN_FILE.read_text().strip()
        try:
            client.me()
            return client
        except AuthenticationError:
            pass
    client.login("ARTEX", os.environ["ARTEX_PASSWORD"])
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.touch(mode=0o600)
    TOKEN_FILE.write_text(client.token)
    return client
```

## Start a task from a template file

```python
import json

template = json.loads(Path("task-template.json").read_text())
task = client.tasks.create(template, name="Acme web, March", company_ids=[4])
```

```bash
artex-cli tasks create -d @task-template.json -s name="Acme web, March" -s 'company_ids=[4]'
```

## Pause everything

```python
for task in client.tasks.list():
    client.tasks.pause(task["id"])
```

```bash
artex-cli tasks list | jq -r '.[].id' | while read -r id; do
  artex-cli tasks action control "$id" -s action=pause
done
```

## Nightly findings export

```python
from datetime import date

export = client.findings.export("csv")
Path(f"findings-{date.today()}.csv").write_bytes(export.content)
```

```bash
artex-cli api GET /exploration/findings/export -p format=csv -p scope=all \
  --output-file "findings-$(date +%F).csv"
```

## Copy configuration between servers

Resources are plain dictionaries, so copying is a `list` on one server and a `create` on
the other.

```python
source = ArtexClient("https://staging.example", token=os.environ["STAGING_TOKEN"])
target = ArtexClient("https://artex.example", token=os.environ["PROD_TOKEN"])

for category in source.task_categories.list():
    category.pop("id", None)
    target.task_categories.create(category)
```

!!!warning
Secrets are masked in listings. A copied LLM profile or MCP server arrives with a mask in
place of its key, so set the secret again on the target.
!!!

## Walk every asset

```python
import csv, sys

writer = csv.writer(sys.stdout)
for asset in client.assets.iter(company_id=1, page_size=500):
    writer.writerow([asset["id"], asset.get("type")])
```

## Turn a rule off for a maintenance window

```python
from contextlib import contextmanager

@contextmanager
def rule_disabled(client, rule_id):
    client.intercept_rules.update(rule_id, enabled=False)
    try:
        yield
    finally:
        client.intercept_rules.update(rule_id, enabled=True)

with rule_disabled(client, 12):
    ...
```

## Work on any resource by name

`client.collection` and `SPECS` let one function handle every resource, which is how the
command line tool itself works.

```python
from artex_client import SPECS

def dump_all(client) -> dict:
    out = {}
    for name, spec in SPECS.items():
        if spec.parent:
            continue            # nested resources need an owner id
        out[name] = client.collection(name).list()
    return out
```

## Wait for the server in a deployment

```bash
until artex-cli --url "$ARTEX_URL" status > /dev/null 2>&1; do
  sleep 2
done
```

`status` exits with 3 while the server cannot be reached.

## GitHub Actions

```yaml
jobs:
  export:
    runs-on: ubuntu-latest
    env:
      ARTEX_URL: ${{ secrets.ARTEX_URL }}
      ARTEX_TOKEN: ${{ secrets.ARTEX_TOKEN }}
    steps:
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
      - run: pip install git+https://github.com/zollo/artex-python
      - run: artex-cli api GET /exploration/findings/export -p format=csv -p scope=all --output-file findings.csv
      - uses: actions/upload-artifact@v4
        with:
          name: findings
          path: findings.csv
```

The runner must be able to reach the ARTEX server, which usually means a self-hosted
runner inside your network.

To start a task, wait for it and report on its findings in one job, see
[Scan from GitHub Actions](scan-in-github-actions.md).
