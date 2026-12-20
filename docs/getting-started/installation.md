---
label: Installation
icon: download
order: 300
---

# Installation

## Requirements

- Python 3.12, 3.13 or 3.14.
- A running ARTEX server that you can reach over HTTP or HTTPS. The default address is
  `http://127.0.0.1:8787`.

The package has no dependencies outside the standard library, so it installs anywhere the
interpreter does.

## Install from GitHub

```bash
pip install git+https://github.com/zollo/artex-python
```

This installs the `artex_client` package and the `artex-cli` command.

To pin a version, install from a tag or a commit:

```bash
pip install git+https://github.com/zollo/artex-python@<tag-or-commit>
```

## Install as a standalone tool

If you only want the command line tool, [pipx](https://pipx.pypa.io/) or
[uv](https://docs.astral.sh/uv/) keeps it in its own environment:

+++ pipx
```bash
pipx install git+https://github.com/zollo/artex-python
```
+++ uv
```bash
uv tool install git+https://github.com/zollo/artex-python
```
+++

## Run in a container

No Python on the machine? The repository has a `Dockerfile` for the command line tool.

[!ref](container.md)

## Check the install

```bash
artex-cli --version
python -m artex_client --version
python -c "import artex_client; print(artex_client.__version__)"
```

`python -m artex_client` runs the same tool as `artex-cli`, which helps when the scripts
directory is not on your `PATH`.

## Install for development

```bash
git clone https://github.com/zollo/artex-python && cd artex-python
pip install -e ".[dev]"
pytest
```

See [Contributing](../project/contributing.md) for the test and lint setup.

## Next

[!ref](quickstart.md)
