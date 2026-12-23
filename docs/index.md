---
label: Home
icon: home
order: 1000
---

# artex-client

A Python client and command line tool for [ARTEX](https://github.com/BaaRai/artex), the
self-hosted penetration testing platform. It talks to the JSON API that the ARTEX panel
serves under `/api`.

- **Python 3.12, 3.13 and 3.14**, with type hints throughout.
- **No dependencies** outside the standard library.
- **32 resources** with create, read, update and delete, from tasks and findings to LLM
  profiles and traffic rules.
- **`artex-cli`**, a command line tool generated from the same resource table as the library.

```python
from artex_client import ArtexClient

client = ArtexClient("http://127.0.0.1:8787")
client.login("ARTEX", "your-password")

for task in client.tasks.list():
    print(task["id"], task["name"], task["status"])
```

```bash
artex-cli --url http://127.0.0.1:8787 login
artex-cli tasks list -o table
```

## Where to go next

[!ref icon="rocket" text="Install the package"](getting-started/installation.md)
[!ref icon="play" text="Quickstart: log in and run a task"](getting-started/quickstart.md)
[!ref icon="package" text="Use the library"](library/client.md)
[!ref icon="terminal" text="Use the command line"](cli/overview.md)
[!ref icon="table" text="Every resource and its API routes"](reference/resource-table.md)

## How the pieces fit

| Piece | What it is |
| --- | --- |
| `ArtexClient` | Holds the server address and session token, sends requests, and has one attribute per resource. |
| `Collection` | The object behind each attribute. It gives every resource the same `list`, `get`, `create`, `update`, `delete` and `action` methods. |
| `SPECS` | One table that describes each resource: its path, how its list is wrapped, how it is updated and which actions it has. |
| `artex-cli` | A command line tool built from `SPECS`, so it always covers the same resources as the library. |

!!!warning Authorised testing only
ARTEX runs offensive tooling. Only point tasks at systems you are authorised to test.
!!!

## Licence

AGPL-3.0, the same licence as ARTEX. See
[LICENSE](https://github.com/zollo/artex-python/blob/main/LICENSE).
