---
label: Quickstart
icon: play
order: 200
---

# Quickstart

This page takes you from a fresh ARTEX server to a running task, first with the command
line and then with the library.

## 1. Set the first password

A fresh ARTEX server has no admin password. While that is the case it prints a one-time
setup token at startup. Use it once:

```bash
artex-cli --url http://127.0.0.1:8787 init --setup-token <token>
```

The command prompts for the new password. Skip this step on a server that is already set up.

## 2. Log in

```bash
artex-cli --url http://127.0.0.1:8787 login
artex-cli status
```

`login` saves the server address and session token, so later commands need neither `--url`
nor a password. `status` shows the server's health and whether your session is valid.

`artex-cli setup` does the same step by step, asking for the address and the password. It
is also how you add a second server: see [Profiles](../cli/profiles.md).

## 3. Create a company and a task

+++ Command line
```bash
artex-cli companies create \
  -s name="Acme" \
  -s 'scope=[{"kind": "domain", "value": "acme.example"}]'

artex-cli tasks create \
  -s name="Acme web" \
  -s description="External test of the Acme shop" \
  -s goal="Assess shop.acme.example for authentication bypass. Success is a reproducible request that reaches an authenticated page without valid credentials." \
  -s 'company_ids=[1]'
```
+++ Python
```python
from artex_client import ArtexClient

client = ArtexClient("http://127.0.0.1:8787")
client.login("ARTEX", "your-password")

company = client.companies.create(
    name="Acme",
    scope=[{"kind": "domain", "value": "acme.example"}],
)
task = client.tasks.create(
    name="Acme web",
    description="External test of the Acme shop",
    goal="Assess shop.acme.example for authentication bypass. Success is a reproducible "
    "request that reaches an authenticated page without valid credentials.",
    company_ids=[company["id"]],
)
print(task["id"])
```
+++

!!!
ARTEX rejects a task whose `goal` is shorter than 80 characters. Describe the target and
what success looks like.
!!!

## 4. Watch and steer the task

+++ Command line
```bash
artex-cli tasks list -o table
artex-cli tasks get 3
artex-cli tasks action control 3 -s action=pause
artex-cli tasks action control 3 -s action=resume
artex-cli task-goals create --task 3 -s text="Check the password reset flow"
```
+++ Python
```python
task = client.tasks.get(3)
print(task["status"])

client.tasks.pause(3)
client.tasks.resume(3)
client.tasks.goals(3).create(text="Check the password reset flow")
```
+++

## 5. Read the findings

+++ Command line
```bash
artex-cli findings list -p task=3 -o table
artex-cli api GET /exploration/findings/export \
  -p format=csv -p scope=all --output-file findings.csv
```
+++ Python
```python
for finding in client.findings.list(task=3):
    print(finding["id"], finding.get("severity"), finding.get("title"))

export = client.findings.export("csv")
with open(export.filename or "findings.csv", "wb") as handle:
    handle.write(export.content)
```
+++

## 6. Clean up

+++ Command line
```bash
artex-cli tasks delete 3 -s delete_findings=true
artex-cli logout
```
+++ Python
```python
client.tasks.delete(3, delete_findings=True)
client.logout()
```
+++

## Next

[!ref](authentication.md)
[!ref](../guides/first-engagement.md)
