---
label: Server flavors
icon: git-branch
order: 150
---

# Server flavors

The client works with two ARTEX servers:

| Flavor | Server |
| --- | --- |
| `official` | [ARTEX](https://github.com/BaaRai/artex), the upstream project. |
| `artex070` | [ARTEX070](https://github.com/linminer/ARTEX070), a distribution built on it. |

Most of the API is the same on both. The client knows the differences and needs to know
which server it talks to only where they matter.

## How the flavor is found

The client asks the server, once, the first time the answer matters. `GET /api/auth/status`
needs no login on either server, and only ARTEX070 reports `sso_enabled` there.

`artex-cli login` and `artex-cli setup` save the answer in the [profile](../cli/profiles.md),
so later runs do not ask again. `artex-cli status` shows it:

```bash
artex-cli status | jq .flavor
```

To say it yourself, for example behind a proxy that rewrites that response:

```bash
artex-cli --flavor artex070 status
export ARTEX_FLAVOR=artex070
```

```python
from artex_client import ArtexClient

client = ArtexClient("https://artex.example", flavor="artex070")
client.flavor  # "artex070", without asking the server
```

## What differs

| | `official` | `artex070` |
| --- | --- | --- |
| `client.me()`, the user in `artex-cli status` | `GET /api/me`: `id`, `username`, `auth_method`, `issued_at`, `expires_at` | `GET /api/auth/me`: `id`, `username`, `display_name`, `email`, `role` |
| `tasks action clear-timeout` | yes | no |
| `proxy-pool action check` | yes | no |

An action the server does not have fails before any request is sent:

```text
artex-cli: tasks clear-timeout is only available on official ARTEX; this server is ARTEX070
```

In Python it raises `UnsupportedOperationError`.

## ARTEX070 notes

- ARTEX070 has several users, each `operator` or `manager`. User administration, SSO
  settings and LLM record reclaim need `manager`; an `operator` gets a 403 (`ForbiddenError`).
- Session tokens last 7 days and cannot be renewed. Log in again after a 401.
- Routes that only ARTEX070 has, such as the retest queue, WAFIR rules and clusters, have no
  resource in the client yet. Reach them with `client.request()` or `artex-cli api`:

```bash
artex-cli api GET /exploration/retests -p page=1 -p limit=50
```
