---
label: Findings
icon: bug
order: 500
---

# Findings

Findings are what a test turns up. ARTEX agents record them. Through the API you review,
edit, retest, export and delete them, so `client.findings` has no `create`.

!!!
The field names in the examples on this page show the pattern of a call. The ARTEX server
defines which fields and values each resource takes. To see the current shape, read an
existing entry, for example with `artex-cli findings get 17`.
!!!

## List and read

```python
client.findings.list()
client.findings.list(task=3)
client.findings.list(company=1, severity="high")
client.findings.get(17)
```

Other keyword arguments are passed as query parameters. Pass `page` and `limit` for a
paginated response, which is returned whole with its paging fields.

## Review

```python
client.findings.set_status(17, "confirmed")
client.findings.set_severity(17, "high")
client.findings.update(17, title="Auth bypass on /account", severity="critical")
```

`set_status` and `set_severity` are shorthands for `update`. The accepted values are the
ones the ARTEX panel offers for these fields.

Change many at once with the `bulk-status` action:

```python
client.findings.action("bulk-status", ids=[17, 18, 19], status="confirmed")
```

## Retest and deepen

```python
client.findings.retest(17)                      # queue a retest
client.findings.action("retests", 17)           # retest history
client.findings.action("deepen", 17, description="Try the same on the admin API")
```

## Evidence

```python
client.findings.action("lineage", 17)    # how the finding was reached
client.findings.action("traffic", 17)    # the traffic bound to it as evidence
```

## Statistics

```python
client.findings.stats()            # counts by severity
client.findings.stats(company=1)
```

## Export

```python
export = client.findings.export("csv")
with open(export.filename or "findings.csv", "wb") as handle:
    handle.write(export.content)
```

| Argument | Values |
| --- | --- |
| `format` | `json` (default), `csv`, `md-single`, `md-zip` |
| `scope` | `all` (default), `filtered` with filter keywords, `selected` with `ids` |

```python
client.findings.export("md-zip", "selected", ids=[17, 18])
client.findings.export("csv", "filtered", task=3, severity="high")
```

`export` returns the raw [`Response`](../library/requests.md#raw-responses): `content` is
the file's bytes and `filename` is the name the server suggests.

[!ref text="Exporting findings: command line, library and plain Python examples"](../guides/exporting-findings.md)

## Delete

```python
client.findings.delete(17)
```

## From the command line

```bash
artex-cli findings list -p task=3 -p severity=high -o table
artex-cli findings get 17
artex-cli findings update 17 -s status=confirmed
artex-cli findings action retest 17
artex-cli findings action stats
artex-cli findings action bulk-status -s 'ids=[17,18]' -s status=confirmed
artex-cli api GET /exploration/findings/export \
  -p format=csv -p scope=all --output-file findings.csv
```
