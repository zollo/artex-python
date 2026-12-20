---
label: Input and output
icon: arrow-switch
order: 200
---

# Input and output

## Request bodies

### `-d`, `--data`

The whole body, as JSON, in one of three forms:

```bash
artex-cli tasks create -d '{"name": "Acme web", "goal": "..."}'   # inline
artex-cli tasks create -d @task.json                              # from a file
cat task.json | artex-cli tasks create -d -                       # from standard input
```

### `-s`, `--set`

One field as `key=value`. Repeat it for more fields.

```bash
artex-cli tasks update 3 -s name="Acme web (week 2)" -s pinned=true
```

The value is read as JSON when it parses, and as text otherwise:

| You write | The field becomes |
| --- | --- |
| `-s pinned=true` | `true` (a boolean) |
| `-s seconds=3600` | `3600` (a number) |
| `-s 'company_ids=[1,2]'` | `[1, 2]` (a list) |
| `-s 'scope=[{"kind":"domain","value":"acme.example"}]'` | a list of objects |
| `-s category_id=null` | `null` |
| `-s name=Acme` | `"Acme"` (text) |
| `-s 'name="123"'` | `"123"` (text that would otherwise be a number) |

Quote values that contain spaces or characters your shell treats specially.

### Combining them

When both are given, `-s` fields are laid over the `-d` object, so a file can serve as a
template:

```bash
artex-cli tasks create -d @task-template.json -s name="Acme web" -s 'company_ids=[4]'
```

`-s` needs the `-d` body to be a JSON object.

## Query parameters

`-p`, `--param key=value` adds a query parameter on `list`, `get` and `api`. Values are
sent as text, exactly as written.

```bash
artex-cli findings list -p task=3 -p severity=high
artex-cli assets list -p type=subdomain -p limit=100 -p offset=100
```

## Output

Results go to standard output. Messages, such as the confirmation of a login, go to
standard error, so they never end up in a pipe.

### JSON

The default. The result is printed as indented JSON, ready for `jq`:

```bash
artex-cli tasks list | jq -r '.[] | "\(.id)\t\(.name)\t\(.status)"'
artex-cli tasks get 3 | jq .status
```

### Table

`-o table` prints a list as aligned columns. It works before or after the command:

```bash
artex-cli -o table tasks list
artex-cli tasks list -o table
```

The table shows up to eight columns. It prefers `id`, `key`, `name`, `title`, `type`,
`kind`, `status`, `state`, `severity` and `enabled`, then adds other simple fields in the
order they appear. Nested objects and lists are left out, and long values are shortened.
Use JSON when you need everything.

A single entry is printed as a table with one row. A result that is not made of objects,
such as a list of names, is printed as JSON in either mode.

### Files and binary data

Text responses are printed as they are, and binary responses are written to standard output
unchanged, so you can redirect them. `api` can also write to a file itself:

```bash
artex-cli api GET /workspace/download -p path=report.pdf > report.pdf
artex-cli api GET /workspace/download -p path=report.pdf --output-file report.pdf
```

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | The server returned an error |
| 2 | Bad usage: an unknown option, invalid JSON in `--data`, a delete without confirmation |
| 3 | The server could not be reached |
| 130 | Interrupted with Ctrl+C |

Errors are printed to standard error in one line, for example:

```
artex-cli: error 404: task not found
artex-cli: error 401: unauthorized (run `artex-cli login`)
artex-cli: cannot reach the server: GET http://127.0.0.1:8787/api/tasks: [Errno 111] Connection refused
```

In a script:

```bash
if ! artex-cli tasks get "$TASK" > task.json; then
  case $? in
    1) echo "the server refused the request" ;;
    3) echo "ARTEX is down" ;;
  esac
fi
```
