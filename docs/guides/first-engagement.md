---
label: A first engagement
icon: milestone
order: 300
---

# A first engagement

This guide walks through one engagement from start to finish with the library: set up the
company and its scope, start a task, steer it, and collect the findings.

!!!warning Authorised testing only
Only point tasks at systems you are authorised to test, and keep the scope you enter here
in line with the scope you agreed in writing.
!!!

## 1. Connect

```python
import os
from artex_client import ArtexClient

client = ArtexClient(os.environ.get("ARTEX_URL", "http://127.0.0.1:8787"))
client.login("ARTEX", os.environ["ARTEX_PASSWORD"])
print(client.health())
```

## 2. Create the company and its scope

```python
company = client.companies.create(
    name="Acme",
    scope=[
        {"kind": "domain", "value": "acme.example"},
    ],
)
```

## 3. Seed the assets you already know

```python
result = client.assets.create(
    [
        {"type": "root_domain", "domain": "acme.example"},
        {"type": "ip", "ip": "192.0.2.10"},
    ]
)
if result.get("errors"):
    raise SystemExit(f"some assets were rejected: {result['errors']}")
```

The server answers 200 even when it rejects an entry, so always check `errors`.

## 4. Create the task

```python
task = client.tasks.create(
    name="Acme web",
    description="External test of the Acme shop",
    goal=(
        "Assess shop.acme.example for authentication bypass. Success is a reproducible "
        "request that reaches an authenticated page without valid credentials."
    ),
    company_ids=[company["id"]],
)
task_id = task["id"]
```

Write the goal as a target plus a test for success. The server rejects goals under 80
characters.

## 5. Narrow it down

```python
client.tasks.goals(task_id).create(text="Check the password reset flow")
client.tasks.scope(task_id).list()
client.tasks.constraints(task_id).list()
```

The fields of constraints, scope rows and credentials are defined by the server. Read the
existing rows, or add one in the panel and fetch it, to see their shape.

## 6. Follow progress

```python
import time

while True:
    task = client.tasks.get(task_id)
    stats = client.stats(task=task_id)
    print(task["status"], stats)
    if task["status"] in ("done", "failed", "timeout"):
        break
    time.sleep(30)
```

A task is `created`, `queued`, `running` or `paused` while it can still change, and ends
as `done`, `failed` or `timeout`. To do this in CI, see
[Scan from GitHub Actions](scan-in-github-actions.md).

Steer the task while it runs:

```python
client.tasks.pause(task_id)
client.tasks.goals(task_id).create(text="Also cover the invite flow")
client.tasks.resume(task_id)
client.tasks.extend(task_id, seconds=2 * 3600)
```

## 7. Review the findings

```python
for finding in client.findings.list(task=task_id):
    print(finding["id"], finding.get("severity"), finding.get("title"))

client.findings.retest(17)
client.findings.action("lineage", 17)
```

## 8. Export

```python
export = client.findings.export("md-zip", "filtered", task=task_id)
with open(export.filename or "findings.zip", "wb") as handle:
    handle.write(export.content)

print(client.tasks.action("outcome", task_id))
```

## 9. Wrap up

```python
client.tasks.archive(task_id)       # keep it, out of the way
# or
client.tasks.delete(task_id, delete_traffic=True, delete_files=True)

client.logout()
```

## The same from a shell

```bash
artex-cli login
artex-cli companies create -s name=Acme -s 'scope=[{"kind":"domain","value":"acme.example"}]'
artex-cli tasks create -d @task.json
artex-cli tasks list -o table
artex-cli findings list -p task=3 -o table
artex-cli api GET /exploration/findings/export -p format=md-zip -p scope=filtered -p task=3 \
  --output-file findings.zip
artex-cli tasks action archive 3
```
