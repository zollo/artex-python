---
label: Settings and workspace
icon: file-directory
order: 100
---

# Settings and workspace

These two are not collections. They have methods of their own and no command line resource
name, so from `artex-cli` you reach them with `api`.

## Settings

The server's settings are one document that is read and patched.

```python
settings = client.settings.get()
client.settings.update(worker_count=2)
client.settings.update({"worker_count": 2})
```

`update` changes the settings you pass, leaves the others as they are and returns the
result.

```bash
artex-cli api GET /settings
artex-cli api PUT /settings -s worker_count=2
```

## Workspace

The workspace is a directory on the server that holds files for tasks and agents.

| Method | What it does |
| --- | --- |
| `list(path="")` | List a directory. The default is the workspace root. |
| `read(path)` | Read a text file. The result is a mapping with the text under `content`. |
| `write(path, content)` | Create or overwrite a text file. |
| `mkdir(path)` | Create a directory. |
| `upload(directory, files)` | Upload files into a directory. |
| `download(path)` | Download a file and return its bytes. |
| `delete(path)` | Delete a file or directory. |

```python
ws = client.workspace

ws.mkdir("engagements/acme")
ws.write("engagements/acme/scope.txt", "acme.example\nshop.acme.example\n")
print(ws.read("engagements/acme/scope.txt")["content"])

ws.upload("engagements/acme", ["rules-of-engagement.pdf", ("hosts.csv", b"host\nacme.example\n")])

with open("report.pdf", "wb") as handle:
    handle.write(ws.download("engagements/acme/report.pdf"))

ws.delete("engagements/acme/scope.txt")
```

Each entry of `files` is a path on your disk or a `(filename, content)` pair, where
`content` is bytes.

```bash
artex-cli api GET /workspace/list -p path=engagements
artex-cli api GET /workspace/read -p path=engagements/acme/scope.txt
artex-cli api GET /workspace/download -p path=engagements/acme/report.pdf --output-file report.pdf
artex-cli api POST /workspace/write -s path=notes.md -s content="# Notes"
```
