---
label: Contributing
icon: git-pull-request
order: 200
---

# Contributing

## Set up

```bash
git clone https://github.com/zollo/artex-python && cd artex-python
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Test and lint

```bash
pytest -q
ruff check .
```

The tests run against a fake ARTEX server that the test suite starts in-process, so they
need no network and no real server. CI runs both commands on Python 3.12, 3.13 and 3.14.

## Layout

| Path | What it holds |
| --- | --- |
| `src/artex_client/client.py` | `ArtexClient`: HTTP, authentication, server information |
| `src/artex_client/resources.py` | `SPECS`, `Collection` and the resource classes |
| `src/artex_client/cli.py` | `artex-cli`, generated from `SPECS` |
| `src/artex_client/errors.py` | The exception classes |
| `tests/` | Tests for the client, the resources and the command line |
| `examples/` | Runnable scripts, covered by `tests/test_examples.py` and `tests/test_scan_example.py` |
| `docs/` | This site |
| `scripts/gen_resource_docs.py` | Writes the resource table page from `SPECS` |
| `scripts/check_commit_message.py` | Checks that a commit message is a conventional commit |

## Ground rules

- **No runtime dependencies.** The client uses only the standard library.
- **One description per resource.** A resource is described once, in `SPECS`. The library
  and the command line both read it.
- **Plain data in and out.** Methods take and return dictionaries and lists.
- Lines up to 110 characters. `ruff` enforces the style.

## Add a resource

1. Find the routes in the ARTEX server and note the collection path, the key that wraps
   the list, the id field, and how updates are sent.
2. Add a `ResourceSpec` to `_SPEC_LIST` in `resources.py`:

   ```python
   ResourceSpec(
       name="widgets",
       help="Widgets",
       path="/widgets",
       list_key="widgets",
       get="item",
       actions={"test": Action("POST", "/widgets/{id}/test", "Run a self-test")},
   ),
   ```

3. Add the attribute in `ArtexClient.__init__`:

   ```python
   self.widgets = res.Collection(self, res.SPECS["widgets"])
   ```

4. If it needs methods beyond the generic six, subclass `Collection` and use the subclass
   in step 3.
5. Add tests, then regenerate the resource table:

   ```bash
   python scripts/gen_resource_docs.py
   ```

The command line picks the new resource up by itself.

## Add an action

Add an `Action` to the resource's `actions` mapping. It is then available through
`collection.action(name, ...)` and `artex-cli <resource> action <name>`. Add a method on the
resource class when the action deserves a clearer name.

## Commit messages and releases

Pull request titles are [conventional commits](https://www.conventionalcommits.org), such as
`feat(cli): add a --json flag` or `fix: retry on a dropped connection`. A check on the pull
request enforces it, because the version number and the changelog are worked out from those
titles. See [Versions and releases](releasing.md).

## Documentation

Change the pages under `docs/` in the same pull request as the code. See
[This site](docs-site.md) for how to preview them.

## Licence

Contributions are accepted under AGPL-3.0, the licence of the project.
