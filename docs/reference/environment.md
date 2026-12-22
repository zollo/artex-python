---
label: Environment and exit codes
icon: list-unordered
order: 200
---

# Environment and exit codes

## Environment variables

| Variable | Used by | Meaning |
| --- | --- | --- |
| `ARTEX_PROFILE` | `artex-cli` | Saved profile to use instead of the active one. |
| `ARTEX_URL` | `artex-cli`, `ArtexClient.from_env()` | Server address. |
| `ARTEX_TOKEN` | `artex-cli`, `ArtexClient.from_env()` | Session token. |
| `ARTEX_FLAVOR` | `artex-cli`, `ArtexClient.from_env()` | Which ARTEX the server is: `official` or `artex070`. Default: ask the server. |
| `ARTEX_PASSWORD` | `artex-cli login`, `init`, `setup` | Password, instead of the prompt. |
| `ARTEX_CONFIG` | `artex-cli` | Path of the config file. |
| `XDG_CONFIG_HOME` | `artex-cli` | Base directory of the config file when `ARTEX_CONFIG` is not set. |
| `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` | both | Proxy settings. The library ignores them with `trust_env=False`. |

`ArtexClient(...)` itself reads no ARTEX variable. Only `from_env()` does.

## Defaults

| Setting | Default |
| --- | --- |
| Server address | `http://127.0.0.1:8787` |
| Timeout | 30 seconds |
| User name | `ARTEX` |
| Config file | `~/.config/artex/config.json` |
| Output format | `json` |
| TLS verification | On, with the system certificate store |

## Exit codes of `artex-cli`

| Code | Meaning | Library exception |
| --- | --- | --- |
| 0 | Success | |
| 1 | The server returned an error, or a `sync` target refused a change | `APIError` and its subclasses |
| 2 | Bad usage, including an unknown profile | `UnsupportedOperationError`, `ValueError`, invalid arguments |
| 3 | The server could not be reached | `ArtexConnectionError` |
| 130 | Interrupted | |

## HTTP status to exception

| Status | Exception |
| --- | --- |
| 400 | `BadRequestError` |
| 401 | `AuthenticationError` |
| 403 | `ForbiddenError` |
| 404 | `NotFoundError` |
| 409 | `ConflictError` |
| 429 | `RateLimitError` |
| 500 and above | `ServerError` |
| Any other non-2xx | `APIError` |

## What every request carries

| Header | Value |
| --- | --- |
| `Accept` | `application/json` |
| `User-Agent` | `artex-client/<version>`, or the `user_agent` you set |
| `Authorization` | `Bearer <token>`, when a token is set |
| `Content-Type` | `application/json` for a JSON body, `multipart/form-data` for an upload |
