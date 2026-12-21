---
label: Authentication
icon: key
order: 100
---

# Authentication

You log in to ARTEX with a user name, `ARTEX` by default, and a password. A session is a bearer token that the
server returns from `POST /api/auth/login`. The client sends it in the `Authorization`
header of every request. The server never reads it from a cookie or a URL.

## First password

While no password is set, the server prints a one-time setup token at startup.

+++ Command line
```bash
artex-cli --url http://127.0.0.1:8787 init --setup-token <token>
```
+++ Python
```python
client = ArtexClient("http://127.0.0.1:8787")
if not client.auth_status()["initialized"]:
    client.init_password("a-long-password", setup_token="<token>")
```
+++

`init_password` returns the session token when the server issues one, and `None` when it
does not. In the second case, call `login` next.

## Log in

+++ Command line
```bash
artex-cli login                       # prompts for the password
artex-cli login -u ARTEX              # name the user
echo "$PASSWORD" | artex-cli login --password-stdin
ARTEX_PASSWORD=... artex-cli login    # for scripts
```
+++ Python
```python
token = client.login("ARTEX", "your-password")
```
+++

`login` keeps the token on the client and returns it. The command line tool also saves it,
see [Saved sessions](#saved-sessions).

## Reuse a token

```python
client = ArtexClient("https://artex.example", token="...")

# or from ARTEX_URL and ARTEX_TOKEN
client = ArtexClient.from_env()
```

```bash
export ARTEX_URL=https://artex.example
export ARTEX_TOKEN=...
artex-cli tasks list
```

## Check who you are

```python
client.auth_status()   # {"initialized": True}
client.me()            # the logged-in user
client.health()        # version, build and isolation mode; needs no login
```

## Change the password

```python
client.change_password("old-password", "new-password")
client.login("ARTEX", "new-password")
```

Changing the password ends existing sessions, so log in again afterwards.

## Log out

`client.logout()` revokes the session on the server and drops the token from the client.
`artex-cli logout` does the same and removes the saved token.

## Saved sessions

`artex-cli login` writes the server address and session token to a profile in a config
file. The file can hold several profiles, one per ARTEX instance: see
[Profiles](../cli/profiles.md), or run `artex-cli setup` to be asked for each value.

| Order | Location |
| --- | --- |
| 1 | The path in `ARTEX_CONFIG` |
| 2 | `$XDG_CONFIG_HOME/artex/config.json` |
| 3 | `~/.config/artex/config.json` |

The file is created readable and writable by you only (mode `0600`).

A saved token is sent only to the server that issued it. If you pass a different `--url`,
the tool does not send the saved token there, and you need to log in to that server.

## TLS

Use `https://` for any panel that is not on localhost: the token is a bearer credential.

+++ Command line
```bash
artex-cli --ca-bundle /path/to/ca.pem tasks list   # private certificate authority
artex-cli --insecure tasks list                    # skip verification (testing only)
```
+++ Python
```python
ArtexClient("https://artex.internal", verify="/path/to/ca.pem")
ArtexClient("https://artex.internal", verify=False)        # testing only
ArtexClient("https://artex.internal", verify=my_ssl_context)
```
+++

## When a session expires

An expired or missing token raises `AuthenticationError` (status 401) in the library. The
command line tool prints the error with a hint to run `artex-cli login` and exits with
code 1.

```python
from artex_client import AuthenticationError

try:
    client.tasks.list()
except AuthenticationError:
    client.login("ARTEX", password)
    client.tasks.list()
```
