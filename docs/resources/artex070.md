---
label: ARTEX070 features
icon: shield-check
order: 100
---

# ARTEX070 features

These resources exist only on the [ARTEX070](https://github.com/linminer/ARTEX070)
distribution. On official ARTEX each of them raises `UnsupportedOperationError` (the CLI
prints `... is only available on ARTEX070`) before any request is sent. See
[Server flavors](../guides/server-flavors.md) for how the client tells the servers apart.

| Feature | Python | Command line |
| --- | --- | --- |
| Retest queue | `client.retests` | `artex-cli retests` |
| Retest batches | `client.retest_batches` | `artex-cli retest-batches` |
| WAFIR rules | `client.wafir` | `artex-cli wafir` |
| Root-cause clusters | `client.clusters` | `artex-cli clusters` |
| Attack paths and judged links | `client.attack_paths` | `artex-cli attack-paths` |
| Users | `client.users` | `artex-cli users` |
| Sessions of a user | `client.users.sessions(user_id)` | `artex-cli user-sessions --user ID` |
| More findings actions | `client.findings` | `artex-cli findings action ...` |
| Database backups | `client.backups` | `artex-cli api` |
| Single sign-on settings | `client.sso` | `artex-cli api` |
| Reporting overview, token rate | `client.reporting_overview()`, `client.token_rate()` | `artex-cli api` |

The routes behind each one are in the [resource table](../reference/resource-table.md).

## Retests

```python
page = client.retests.list(page=1, limit=50, scope="active")   # items, total, queue, metrics
client.retests.pause()
client.retests.resume()
client.retests.cancel_pending()

client.retests.start_batch([12, 15, 19], notes="after the hotfix")
client.retest_batches.list()
client.retest_batches.delete(4)

client.findings.retest_chain(19)   # the findings its credential came from first, then 19
```

```bash
artex-cli retests list -p scope=active -p page=1 -p limit=50
artex-cli retests action pause
artex-cli retest-batches create --data '{"finding_ids": [12, 15, 19], "notes": "after the hotfix"}'
artex-cli findings action retest-chain 19
```

## WAFIR rules

A WAFIR rule is a signed, vendor-neutral WAF rule that ARTEX070 derives from a proven
finding. Generation is off until the `wafir_enabled` setting is on.

```python
client.wafir.list()
client.wafir.action("generate", limit=20)   # every eligible finding
client.findings.generate_wafir(19)          # one finding
client.findings.wafir(19)
```

```bash
artex-cli wafir list
artex-cli wafir action generate --set limit=20
artex-cli findings action generate-wafir 19
```

## Clusters and attack paths

```python
client.clusters.action("generate", company_id=3)
for cluster in client.clusters.list(include_dismissed=1):
    print(cluster["id"], cluster["status"])
client.clusters.update(2, status="confirmed")
client.clusters.action("synthesize", 2)

client.attack_paths.list()
client.attack_paths.action("infer")
client.attack_paths.action("adjudicate", limit=50)
client.attack_paths.action("adjudications")
```

Clustering needs the `root_cause_clustering_enabled` setting, and link adjudication needs
`edge_adjudication_enabled`.

## More findings actions

| Action | Python | What it does |
| --- | --- | --- |
| `bulk-delete` | `findings.bulk_delete(ids)` | Delete several findings. |
| `bulk-affected-party` | `findings.set_affected_party(ids, "external")` | Mark who a finding affects: `self`, `external` or `unknown`. |
| `dedupe` | `findings.action("dedupe")` | Merge duplicate findings. |
| `remediation` | `findings.action("remediation")` | The remediation worklist. |
| `attack-path`, `cluster`, `skills` | `findings.action("cluster", 19)` | What a finding belongs to and how it was reached. |
| none | `findings.import_files(["export.md"], company_id=3)` | Import findings from Markdown exports. Library only. |

`findings.list()` also takes the filters `retest_verdict`, `category` and `affected_party`.

## Users

Every call here needs the `manager` role. An `operator` gets a 403 (`ForbiddenError`).

```python
client.users.list()
client.users.create(username="ann", display_name="Ann", email="ann@example.com",
                    password="...", role="operator")
client.users.update(2, role="manager")
client.users.update(2, disabled=True)
client.users.set_password(2, "...")

sessions = client.users.sessions(2)
sessions.list()
sessions.delete("session-id")      # revoke it
```

```bash
artex-cli users list -o table
artex-cli users update 2 --set role=manager
artex-cli user-sessions list --user 2
artex-cli user-sessions delete --user 2 SESSION_ID --yes
```

Users cannot be deleted through the API. Disable them instead.

## Backups and single sign-on

```python
import time
from pathlib import Path

job = client.backups.start()
while job["state"] == "running":
    time.sleep(2)
    job = client.backups.status(job["id"])
Path("artex.dump").write_bytes(client.backups.download(job["id"]))

client.backups.restore("artex.dump")     # replaces the server's data

client.sso.get()
client.sso.update(enabled=True, tenant_id="...", client_id="...", client_secret="...")
client.sso.test()
```

!!!warning
`backups.restore()` replaces the whole database of the server.
!!!

From the command line, use `artex-cli api`:

```bash
artex-cli api POST /db-backups
artex-cli api GET /db-backups/JOB_ID/download --output-file artex.dump
artex-cli api GET /settings/oidc
```
