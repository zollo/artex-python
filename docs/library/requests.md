---
label: Raw requests and files
icon: code
order: 200
---

# Raw requests and files

The ARTEX API has about 340 routes. The resource methods cover the ones you use most. Every
other route is one call away through the same client, with the same authentication and
error handling.

## request

```python
client.request(
    method,
    path,
    *,
    params=None,    # query parameters
    json=None,      # a JSON body
    data=None,      # a raw bytes body (not together with json)
    headers=None,   # extra headers
    raw=False,      # return the Response itself
    timeout=None,   # override the client's timeout for this call
)
```

`path` is relative to `/api`, so `/tasks` means `/api/tasks`. A path that already starts
with `/api` is accepted too.

```python
client.request("GET", "/exploration/graph", params={"task": 3})
client.request("POST", "/traffic/replay", json={"id": "..."})
```

### What comes back

| Response | Returned as |
| --- | --- |
| JSON | The decoded value |
| Empty body | `None` |
| `text/*` | `str` |
| Anything else | `bytes` |

### Shortcuts

```python
client.get("/stats", task=3)             # keyword arguments are query parameters
client.post("/traffic/replay", {"id": "..."})
client.put(path, body)
client.patch(path, body)
client.delete(path, body)
```

`post`, `put`, `patch` and `delete` take the JSON body as the second argument and pass any
other keyword argument to `request`.

## Raw responses

With `raw=True` you get a `Response` with the status, headers and body. Use it for
downloads and exports, or when you need a header.

```python
response = client.request("GET", "/exploration/findings/export",
                          params={"format": "csv", "scope": "all"}, raw=True)
response.status       # 200
response.headers      # a mapping of header names to values
response.content      # bytes
response.text         # the body decoded as UTF-8
response.json()       # the body decoded as JSON, or None when empty
response.filename     # the file name from Content-Disposition, or None
```

## Uploads

`client.upload` posts files as `multipart/form-data`. Each entry is a path on disk or a
`(filename, content)` pair.

```python
client.upload("/workspace/upload", ["notes.txt", ("scope.csv", b"host\nacme.example\n")],
              params={"path": "engagements/acme"})
```

The form field is named `file` by default. Pass `field="..."` for a route that expects
another name.

## Workspace files

`client.workspace` wraps the workspace routes, so you seldom need `upload` directly.

```python
client.workspace.list("engagements")
client.workspace.mkdir("engagements/acme")
client.workspace.write("engagements/acme/notes.md", "# Notes\n")
client.workspace.read("engagements/acme/notes.md")["content"]
client.workspace.upload("engagements/acme", ["report.pdf"])
data = client.workspace.download("engagements/acme/report.pdf")   # bytes
client.workspace.delete("engagements/acme/notes.md")
```

See [Settings and workspace](../resources/settings-and-workspace.md).

## Timeouts

The client's `timeout` applies to every request. Long operations can take their own:

```python
client.request("GET", "/exploration/findings/export",
               params={"format": "md-zip", "scope": "all"}, raw=True, timeout=300)
```

## From the command line

`artex-cli api` is the same escape hatch:

```bash
artex-cli api GET /stats -p task=3
artex-cli api POST /traffic/replay -s id=...
artex-cli api GET /exploration/findings/export -p format=csv -p scope=all --output-file findings.csv
```
