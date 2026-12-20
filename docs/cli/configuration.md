---
label: Configuration
icon: tools
order: 100
---

# Configuration

`artex-cli` needs two things: the server's address and a session token. Each can come from
an option, an environment variable or the saved login.

## Where values come from

The first source that has a value wins.

| Value | 1 | 2 | 3 | 4 |
| --- | --- | --- | --- | --- |
| Server address | `--url` | `ARTEX_URL` | Saved login | `http://127.0.0.1:8787` |
| Session token | `--token` | `ARTEX_TOKEN` | Saved login, if it is for this server | none |
| Password (`login`, `init`) | `--password-stdin` | `ARTEX_PASSWORD` | Prompt | |

## Environment variables

| Variable | Meaning |
| --- | --- |
| `ARTEX_URL` | Server address. |
| `ARTEX_TOKEN` | Session token. |
| `ARTEX_PASSWORD` | Password for `login` and `init`, instead of the prompt. |
| `ARTEX_CONFIG` | Path of the config file. |
| `XDG_CONFIG_HOME` | Base directory of the config file when `ARTEX_CONFIG` is not set. |
| `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` | Proxy settings, honoured as usual. |

## The config file

`login` writes a small JSON file:

```json
{
  "url": "http://127.0.0.1:8787",
  "token": "..."
}
```

Its location is the path in `ARTEX_CONFIG`, or `$XDG_CONFIG_HOME/artex/config.json`, or
`~/.config/artex/config.json`.

- The file is created with mode `0600`: readable and writable by you only.
- `logout` removes the token and keeps the address.
- A missing or unreadable file is treated as empty.

### The saved token stays with its server

The saved token is sent only when the address in use equals the saved address. If you run
`artex-cli --url https://other.example tasks list`, the tool does not send the token saved
for another server, and the request is anonymous.

## Several servers

The config file holds one login. To work with several servers, give each its own file:

```bash
ARTEX_CONFIG=~/.config/artex/staging.json artex-cli --url https://staging.example login
ARTEX_CONFIG=~/.config/artex/prod.json    artex-cli --url https://artex.example login

alias artex-staging='ARTEX_CONFIG=~/.config/artex/staging.json artex-cli'
alias artex-prod='ARTEX_CONFIG=~/.config/artex/prod.json artex-cli'

artex-staging tasks list -o table
```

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
