---
label: Configuration
icon: tools
order: 100
---

# Configuration

`artex-cli` needs two things: the server's address and a session token. Each can come from
an option, an environment variable or a saved [profile](profiles.md).

## Where values come from

The first source that has a value wins.

| Value | 1 | 2 | 3 | 4 |
| --- | --- | --- | --- | --- |
| Profile | `--profile` | `ARTEX_PROFILE` | The active profile | |
| Server address | `--url` | `ARTEX_URL` | The profile | `http://127.0.0.1:8787` |
| Session token | `--token` | `ARTEX_TOKEN` | The profile, if it is for this server | none |
| Password (`login`, `init`) | `--password-stdin` | `ARTEX_PASSWORD` | Prompt | |
| Server flavor | `--flavor` | `ARTEX_FLAVOR` | The profile, if it is for this server | Ask the server |
| TLS verification | `--insecure`, `--ca-bundle` | The profile | On | |

## Environment variables

| Variable | Meaning |
| --- | --- |
| `ARTEX_PROFILE` | Profile to use instead of the active one. |
| `ARTEX_URL` | Server address. |
| `ARTEX_TOKEN` | Session token. |
| `ARTEX_FLAVOR` | `official` or `artex070`. See [Server flavors](../guides/server-flavors.md). |
| `ARTEX_PASSWORD` | Password for `login` and `init`, instead of the prompt. |
| `ARTEX_CONFIG` | Path of the config file. |
| `XDG_CONFIG_HOME` | Base directory of the config file when `ARTEX_CONFIG` is not set. |
| `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` | Proxy settings, honoured as usual. |

## The config file

`setup` and `login` write a small JSON file with one entry per profile:

```json
{
  "version": 2,
  "active": "prod",
  "profiles": {
    "prod": {"url": "https://artex.example", "token": "...", "username": "ARTEX"},
    "lab": {"url": "http://127.0.0.1:8787", "token": "...", "username": "ARTEX"}
  }
}
```

A profile can also hold `"insecure": true` or `"ca_bundle": "/path/to/ca.pem"`, saved when
you logged in with that option.

Its location is the path in `ARTEX_CONFIG`, or `$XDG_CONFIG_HOME/artex/config.json`, or
`~/.config/artex/config.json`.

- The file is created with mode `0600`: readable and writable by you only.
- `logout` removes the token of the profile in use and keeps the profile.
- A missing or unreadable file is treated as empty.
- A file from a version before profiles, which held one `url` and `token`, is read as a
  profile named `default` and rewritten in the new shape the next time something is saved.
  An older `artex-cli` cannot read the new shape.

### The saved token stays with its server

A profile's token is sent only when the address in use equals the profile's address. If you
run `artex-cli --url https://other.example tasks list`, the tool does not send the token
saved for another server, and the request is anonymous.

## Several servers

Give each server a profile:

```bash
artex-cli setup                                      # asks for each one
artex-cli profiles use staging                       # switch
artex-cli --profile prod tasks list -o table         # or name it per command
artex-cli sync --from prod --to staging --dry-run    # compare their settings
```

See [Profiles](profiles.md) and [Sync between instances](sync.md).

## Scripts and CI

Use environment variables and no config file at all:

```bash
export ARTEX_URL=https://artex.example
export ARTEX_TOKEN="$(cat /run/secrets/artex-token)"

artex-cli tasks list
artex-cli task-categories delete 4 -y      # -y: never prompt
```

Or log in at the start of the job with a password from a secret:

```bash
export ARTEX_CONFIG="$(mktemp)"
printf '%s\n' "$ARTEX_ADMIN_PASSWORD" | artex-cli --url "$ARTEX_URL" login --password-stdin
artex-cli tasks list
artex-cli logout
```

!!!warning
A value passed with `--token` can show up in your shell history and in the process list.
Prefer `ARTEX_TOKEN` or a saved login.
!!!

## TLS

```bash
artex-cli --ca-bundle /etc/ssl/private-ca.pem tasks list
artex-cli --insecure tasks list
```

`--insecure` turns off certificate verification. Use it only for a test server.
