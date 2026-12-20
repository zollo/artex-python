---
label: Troubleshooting
icon: question
order: 100
---

# Troubleshooting

## Start here

```bash
artex-cli status
```

It needs no login and tells you three things: whether the server answers, whether its
password is set, and whether your session is valid.

## Connection problems

### `cannot reach the server` (exit code 3, `ArtexConnectionError`)

No answer arrived.

- Check the address: `artex-cli --url http://host:8787 status`. The default port is 8787.
- Check that the server is running and that the port is reachable from where you are.
- If you sit behind a proxy, check `HTTPS_PROXY` and `NO_PROXY`. A proxy that cannot reach
  an internal panel is a common cause. In the library, `trust_env=False` ignores them.
- A timeout shows up here too. Raise it with `--timeout 120` or `timeout=120`.

### Certificate errors

The panel uses a certificate your system does not trust. Pass the certificate authority:
`--ca-bundle ca.pem` or `verify="ca.pem"`. `--insecure` and `verify=False` turn
verification off and belong on test servers only.

### `unexpected redirect to ...`

The client refuses redirects so that the token is never sent to another address. Set the
address to the final one: usually `https://` in place of `http://`, or the right path
prefix.

## Authentication problems

### `error 401` on every command

The session is missing or has expired. Run `artex-cli login`.

### Logged in, but still 401 with `--url`

The saved token is sent only to the server it was issued by. If the `--url` you pass
differs from the saved address, even by scheme or port, the request goes out without a
token. Log in to that server, or use `ARTEX_TOKEN`.

### `init` fails

The setup token is printed in the server log at startup, and only while no password is set.
On a server that already has a password, use `login`.

### Sessions end unexpectedly

Changing the password ends every session. Log in again.

## Requests the server rejects

A 400 answer carries the server's reason in `err.message` and on the command line. Some
rules that are easy to trip over:

| Symptom | Cause |
| --- | --- |
| Creating a task fails with a message about the goal | The `goal` must be at least 80 characters. |
| Creating an LLM profile fails on `base_url` | The address must resolve and must not be a loopback address. |
| Creating a webhook notification channel fails | The URL must not be a loopback address. |
| A task does not start on a server without a sandbox runner | The server needs a sandbox runner, or must be started with sandboxing turned off. This is server configuration. |

## Surprising results

### `assets.create` succeeded but the asset is not there

The route answers 200 even for rejected entries. Look at `errors` in the result.

### A new scope row has `id` 0

`tasks.scope(id).create` returns the row before the id is assigned. Read it from `list()`.

### An update wiped fields

You passed `merge=False` or `--no-merge` on a resource the server replaces as a whole. Leave
merging on, or send the complete entry. See [How updates behave](../library/updates.md).

### A secret was replaced by a mask

Secrets are masked in listings. The server keeps the stored value when it receives its own
mask back, but a mask sent to a different server or a different entry is stored as it is.
Set the secret again.

### `UnsupportedOperationError`

The API has no route for that operation on that resource. The message lists what the
resource supports, and `artex-cli resources -o table` shows the same for every resource.

### `-s` sent a number where I wanted text

`-s` reads the value as JSON when it parses. Wrap the value in JSON quotes:
`-s 'name="123"'`.

### `delete` refuses to run in a script

Without a terminal it will not prompt. Pass `-y`.

## See what is sent

Use `raw=True` to look at a response in full:

```python
response = client.request("GET", "/tasks", raw=True)
print(response.status, response.headers.get("Content-Type"))
print(response.text[:500])
```

An `APIError` carries the same detail:

```python
try:
    client.tasks.create(name="x")
except APIError as err:
    print(err.method, err.path, err.status, err.message)
    print(err.body)
```

## Report a problem

Open an issue at
[github.com/zollo/artex-python](https://github.com/zollo/artex-python/issues) with the
client version (`artex-cli --version`), the server version (`artex-cli status`), the
command or code, and the error. Remove tokens and target details first.
