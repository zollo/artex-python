---
label: Exporting findings
icon: file-zip
order: 250
---

# Exporting findings

ARTEX can hand you its findings as a file in four formats. This guide shows how to fetch
that file three ways: with `artex-cli`, with the Python library, and with plain Python and
no library at all.

All three call the same route:

```
GET /api/exploration/findings/export?format=<format>&scope=<scope>
```

| Parameter | Values |
| --- | --- |
| `format` | `json`, `csv`, `md-single` (one Markdown file), `md-zip` (a zip of Markdown files) |
| `scope` | `all`, `filtered` (together with filter parameters such as `task` or `severity`), `selected` (together with `ids`, comma separated) |

Ready-to-run versions of the examples are in the repository's
[`examples/`](https://github.com/zollo/artex-python/tree/main/examples) directory.

## Command line

The export is a file download, so use `api` with `--output-file`.

```bash
# Everything, as CSV
artex-cli api GET /exploration/findings/export \
  -p format=csv -p scope=all --output-file findings.csv

# One task, high severity only, as JSON
artex-cli api GET /exploration/findings/export \
  -p format=json -p scope=filtered -p task=3 -p severity=high \
  --output-file task-3-high.json

# Three findings you picked, as one Markdown report
artex-cli api GET /exploration/findings/export \
  -p format=md-single -p scope=selected -p ids=17,18,23 \
  --output-file report.md

# The Markdown zip, unpacked into a folder
artex-cli api GET /exploration/findings/export \
  -p format=md-zip -p scope=all --output-file findings.zip
unzip -o findings.zip -d findings/
```

Without `--output-file` the body goes to standard output, which suits a pipe:

```bash
artex-cli api GET /exploration/findings/export -p format=csv -p scope=all | gzip > findings.csv.gz
```

### Without the export route

`findings list` returns the findings as JSON, which you can reshape yourself:

```bash
# A table to read
artex-cli findings list -p task=3 -o table

# Your own CSV, with the columns you choose
artex-cli findings list -p task=3 \
  | jq -r '.[] | [.id, .severity, .title] | @csv' > findings.csv
```

The field names (`severity`, `title`) come from the server. Run
`artex-cli findings get <id>` to see the fields your version returns.

### In a scheduled job

```bash
#!/usr/bin/env bash
set -euo pipefail
export ARTEX_URL=https://artex.example
export ARTEX_TOKEN="$(cat /run/secrets/artex-token)"

artex-cli api GET /exploration/findings/export -p format=csv -p scope=all \
  --output-file "/var/backups/artex/findings-$(date +%F).csv"
```

The command exits with 1 when the server refuses the request and 3 when it cannot be
reached, so `set -e` stops the job. See
[`examples/export_findings.sh`](https://github.com/zollo/artex-python/blob/main/examples/export_findings.sh)
for a script that writes every format.

### In a container

The [container image](../getting-started/container.md) runs the same commands with no
Python on the machine. Mount the directory the file should land in on `/work`, and run as
yourself so the file belongs to you:

```bash
mkdir -p exports

docker run --rm -e ARTEX_URL -e ARTEX_TOKEN --user "$(id -u):$(id -g)" -v "$PWD/exports:/work" \
  ghcr.io/zollo/artex-python:latest \
  api GET /exploration/findings/export -p format=csv -p scope=all \
  --output-file "findings-$(date +%F).csv"
```

Or skip the mount and let the shell write the file:

```bash
docker run --rm -e ARTEX_URL -e ARTEX_TOKEN ghcr.io/zollo/artex-python:latest \
  api GET /exploration/findings/export -p format=csv -p scope=all > findings.csv
```

The container page has more: [a nightly job, Compose and GitHub Actions](../getting-started/container.md#examples).

## Python, with the library

`client.findings.export(format="json", scope="all", *, ids=None, **filters)` returns the
raw [`Response`](../library/requests.md#raw-responses): `content` is the file's bytes and
`filename` is the name the server suggests.

```python
from pathlib import Path
from artex_client import ArtexClient

client = ArtexClient.from_env()        # ARTEX_URL and ARTEX_TOKEN

# Everything, as CSV
export = client.findings.export("csv")
Path(export.filename or "findings.csv").write_bytes(export.content)

# One task, high severity only, as JSON
export = client.findings.export("json", "filtered", task=3, severity="high")
Path("task-3-high.json").write_bytes(export.content)

# Three findings you picked, as one Markdown report
export = client.findings.export("md-single", "selected", ids=[17, 18, 23])
Path("report.md").write_text(export.text)
```

### Use the export without writing a file

```python
import csv, io, json, zipfile

# CSV rows
rows = list(csv.DictReader(io.StringIO(client.findings.export("csv").text)))

# The JSON export, decoded
data = client.findings.export("json").json()

# The Markdown files inside the zip
archive = zipfile.ZipFile(io.BytesIO(client.findings.export("md-zip").content))
for name in archive.namelist():
    print(name, len(archive.read(name)))
```

### One file per task

```python
from pathlib import Path

out = Path("exports")
out.mkdir(exist_ok=True)

for task in client.tasks.list():
    export = client.findings.export("md-single", "filtered", task=task["id"])
    (out / f"task-{task['id']}.md").write_bytes(export.content)
```

### Handle errors

```python
from artex_client import APIError, ArtexConnectionError, AuthenticationError

try:
    export = client.findings.export("csv")
except AuthenticationError:
    raise SystemExit("the session has expired; log in again")
except APIError as err:
    raise SystemExit(f"the server refused the export: {err.status} {err.message}")
except ArtexConnectionError as err:
    raise SystemExit(f"ARTEX is not reachable: {err}")
```

A large export can take a while. `export` uses the client's timeout, so raise it for the
client (`ArtexClient(..., timeout=300)`), or call `request` directly with its own:

```python
export = client.request(
    "GET", "/exploration/findings/export",
    params={"format": "md-zip", "scope": "all"}, raw=True, timeout=300,
)
```

### Build your own export from the list

When you want columns the built-in formats do not have, read the findings and write the
file yourself:

```python
import csv

with open("findings.csv", "w", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["id", "severity", "title"])
    for finding in client.findings.list(task=3):
        writer.writerow([finding["id"], finding.get("severity"), finding.get("title")])
```

[`examples/export_findings.py`](https://github.com/zollo/artex-python/blob/main/examples/export_findings.py)
wraps this section in a small command line script.

## Plain Python, without the library

Where you cannot install the package, the export is two HTTP calls with the standard
library: log in for a token, then fetch the file with that token as a bearer credential.

```python
import json
import urllib.parse
import urllib.request

BASE = "https://artex.example"


def call(method, path, token=None, body=None):
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + "/api" + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


# 1. Log in. The answer carries the session token.
login = call("POST", "/auth/login", body={"username": "ARTEX", "password": "your-password"})
token = json.loads(login)["token"]

# 2. Fetch the export.
query = urllib.parse.urlencode({"format": "csv", "scope": "filtered", "task": 3})
content = call("GET", f"/exploration/findings/export?{query}", token=token)

with open("findings.csv", "wb") as handle:
    handle.write(content)
```

For `scope=selected`, pass the ids as one comma-separated value:

```python
query = urllib.parse.urlencode({"format": "md-zip", "scope": "selected", "ids": "17,18,23"})
```

A non-2xx answer raises `urllib.error.HTTPError`. Its `code` is the status and its body is
JSON with the reason under `error`.

!!!warning
`urllib` follows redirects and would send the token along. Point `BASE` at the panel's
final `https://` address. The library refuses redirects for this reason.
!!!

[`examples/export_findings_raw.py`](https://github.com/zollo/artex-python/blob/main/examples/export_findings_raw.py)
is a complete version with error handling.

## The same with curl

```bash
TOKEN=$(curl -s https://artex.example/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username": "ARTEX", "password": "your-password"}' | jq -r .token)

curl -s -H "Authorization: Bearer $TOKEN" \
  'https://artex.example/api/exploration/findings/export?format=csv&scope=all' \
  -o findings.csv
```

## Related

[!ref](../resources/findings.md)
[!ref](automation.md)
