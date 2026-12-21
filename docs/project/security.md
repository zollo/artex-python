---
label: Security
icon: lock
order: 300
---

# Security

## Use it only where you are authorised

ARTEX runs offensive tooling against the targets you give it. Only point tasks at systems
you are authorised to test.

## The session token

The token that `login` returns is a bearer credential: whoever holds it can do everything
you can do on that ARTEX server.

- **Use `https://`** for any panel that is not on localhost. Over plain HTTP the token and
  your password cross the network in the clear.
- **Redirects are refused.** The client never follows a redirect, so the token is never
  replayed to another address.
- **The saved token stays with its server.** `artex-cli` sends the saved token only to the
  address it was issued by.
- **The config file is private.** It is created with mode `0600`.
- **`repr(client)` does not show the token**, so it does not leak into logs that way.

## Handling secrets

| Do | Avoid |
| --- | --- |
| `ARTEX_TOKEN` and `ARTEX_PASSWORD` from a secret store | `--token` on the command line, which lands in shell history and the process list |
| `--password-stdin` in scripts | Passwords in script files |
| A profile per server (`artex-cli setup`) | Copying one config file between machines |
| `logout` at the end of a CI job | Long-lived tokens in CI logs or artifacts |

Listings mask stored secrets such as LLM API keys, and the client's merge on update keeps
them intact. See [How updates behave](../library/updates.md#secrets-survive-the-round-trip).

## TLS verification

Verification is on by default and uses the system certificate store. For a private
certificate authority, pass its bundle (`--ca-bundle`, `verify="ca.pem"`) and keep
verification on. `--insecure` and `verify=False` accept any certificate, which lets anyone
on the path read the token.

## Supply chain

The package has no dependencies outside the Python standard library, so installing it adds
no third-party code to your environment.

## Reporting a vulnerability

Please report a security problem in this client privately, through
[GitHub security advisories](https://github.com/zollo/artex-python/security/advisories/new),
and not in a public issue. Problems in the ARTEX server itself belong with the
[ARTEX project](https://github.com/BaaRai/artex).
