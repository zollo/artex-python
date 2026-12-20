---
label: Errors
icon: alert
order: 100
---

# Errors

Every error the package raises derives from `ArtexError`, so one `except` clause can catch
them all.

```
ArtexError
├── ArtexConnectionError          the server could not be reached
├── UnsupportedOperationError     the API has no route for this operation
└── APIError                      the server answered with a non-2xx status
    ├── BadRequestError           400
    ├── AuthenticationError       401
    ├── ForbiddenError            403
    ├── NotFoundError             404
    ├── ConflictError             409
    ├── RateLimitError            429
    └── ServerError               5xx
```

All of them can be imported from `artex_client`.

## APIError

A non-2xx answer raises `APIError` or the subclass for its status. A status without a
subclass of its own, such as 422, raises plain `APIError`.

| Attribute | Meaning |
| --- | --- |
| `status` | The HTTP status code. |
| `message` | The server's `{"error": ...}` text when it sent one, otherwise a short description. |
| `body` | The decoded response body. |
| `method`, `path` | The request that failed. |

```python
from artex_client import APIError, NotFoundError

try:
    client.tasks.get(999)
except NotFoundError as err:
    print(err.status, err.message)      # 404 task not found
except APIError as err:
    print(err.status, err.message, err.body)
```

`str(err)` is the status followed by the message.

## Rate limits

`RateLimitError` has `retry_after`, in seconds, when the server sent a `Retry-After`
header, and `None` otherwise.

```python
import time
from artex_client import RateLimitError

def with_retry(call, attempts=5):
    for attempt in range(attempts):
        try:
            return call()
        except RateLimitError as err:
            time.sleep(err.retry_after or 2 ** attempt)
    return call()

tasks = with_retry(client.tasks.list)
```

The client does not retry on its own. A request is sent once.

## Connection errors

`ArtexConnectionError` means no answer arrived: the address is wrong, the server is down,
the TLS handshake failed or the request timed out. The message names the method, the URL
and the reason.

```python
from artex_client import ArtexConnectionError

try:
    client.health()
except ArtexConnectionError as err:
    print(f"ARTEX is not reachable: {err}")
```

## Unsupported operations

`UnsupportedOperationError` is raised before any request is sent, when a resource has no
route for the operation or no action with the given name. See [Operations a resource does
not have](resources.md#operations-a-resource-does-not-have).

## Other exceptions

A few mistakes in the call itself raise built-in exceptions:

| Exception | When |
| --- | --- |
| `ValueError` | `base_url` is not an http(s) URL, an id is missing, `json` and `data` are both given, or there is nothing to upload. |
| `TypeError` | `client.tasks.delete` got an option it does not know. |
| `KeyError` | `client.collection(name)` got an unknown resource name. |

## Server habits to know about

Two routes answer in a way that is easy to misread:

- **`assets.create` answers 200 even when it rejects an entry.** Check `errors` in the
  result, which lists each rejected entry by its index.
- **`tasks.scope(id).create` returns the new row with `id` 0.** Read the real id from
  `list()`.

```python
result = client.assets.create([
    {"type": "root_domain", "domain": "acme.example"},
    {"type": "ip", "ip": "not-an-ip"},
])
for problem in result.get("errors") or []:
    print("rejected:", problem)
```

## Command line exit codes

`artex-cli` turns these errors into exit codes. See
[Exit codes](../cli/input-and-output.md#exit-codes).
