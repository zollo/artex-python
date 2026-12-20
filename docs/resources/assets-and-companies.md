---
label: Assets and companies
icon: globe
order: 600
---

# Assets and companies

## Companies

A company groups tasks and owns a scope: the rules that say which assets belong to it.

```python
company = client.companies.create(
    name="Acme",
    scope=[{"kind": "domain", "value": "acme.example"}],
)
client.companies.list()
client.companies.get(company["id"])
```

### Scope

The only thing the API updates on a company is its scope, so `update` and `set_scope` both
post to the scope route.

```python
rules = [{"kind": "domain", "value": "shop.acme.example"}]

client.companies.set_scope(company["id"], rules, reason="added after kickoff")
client.companies.set_scope(company["id"], rules, reason="rescoped", reset=True)
```

Without `reset` the rules are added to the scope. With `reset=True` they replace it.

After a scope change you can re-run asset attribution:

```python
client.companies.action("reattribute")
```

### Delete

```python
client.companies.delete(company["id"])                      # keep its assets
client.companies.delete(company["id"], delete_assets=True)  # remove them too
```

## Assets

The asset graph holds what ARTEX knows about targets: domains, IP addresses, web services
and apps. Assets are created and deleted in batches, and read one page at a time.

### List

```python
page = client.assets.list(type="subdomain", limit=50, offset=0)
client.assets.list(task_id=3)
client.assets.list(company_id=1)
client.assets.list(dsl="...")      # an ARTEX asset search expression
```

| Argument | Meaning |
| --- | --- |
| `type` | Only assets of this type. |
| `dsl` | An ARTEX asset search expression. |
| `task_id`, `company_id` | Only assets of this task or company. |
| `limit`, `offset` | The page. `limit` defaults to 50. |

`iter` walks every page for you:

```python
for asset in client.assets.iter(type="subdomain", page_size=200):
    print(asset["id"])
```

`list_raw` returns the page with its envelope, including `total`.

### Create

Each asset is a mapping with a `type` and that type's fields. The types are `root_domain`,
`subdomain`, `ip`, `app`, `service` and `endpoint`.

```python
# one asset, from keyword fields
client.assets.create(type="root_domain", domain="acme.example")

# a batch, attached to a task
result = client.assets.create(
    [
        {"type": "ip", "ip": "192.0.2.1"},
        {"type": "ip", "ip": "192.0.2.2"},
    ],
    task_id=3,
)
```

!!!warning Check `errors`
The server answers 200 even when it rejects an entry. `result["errors"]` lists each
rejected entry by its index in the batch.
!!!

### Delete

```python
client.assets.delete(41, 42)
client.assets.delete([41, 42])
```

### Counts

```python
client.assets.counts()            # asset counts per type
client.assets.counts(task_id=3)
```

### What assets do not have

There is no route to fetch or change a single asset, so `client.assets.get` and
`client.assets.update` raise `UnsupportedOperationError`. Read assets through `list` and
replace one by deleting and creating it.

## From the command line

```bash
artex-cli companies create -s name="Acme" -s 'scope=[{"kind":"domain","value":"acme.example"}]'
artex-cli companies update 1 -s 'scope=[{"kind":"domain","value":"shop.acme.example"}]' -s reason="kickoff"

artex-cli assets list -p type=subdomain -p limit=100 -o table
artex-cli assets create -d @assets.json --task-id 3
artex-cli assets delete 41 42 -y
artex-cli assets action counts
```

`assets create -d` accepts one asset object or a list of them.
