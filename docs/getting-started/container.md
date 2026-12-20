---
label: Container
icon: container
order: 250
templating: false
---

# Container

The repository has a `Dockerfile` that packs `artex-cli` into a small image: the Alpine
Python base image plus the package, about 90 MB. Use it when you do not want Python on
the machine, or to run the tool in CI.

## Get the image

+++ Pull
The [Container workflow](https://github.com/zollo/artex-python/actions/workflows/container.yml)
publishes the image to the GitHub Container Registry on each push to `main` and on each
version tag.

```bash
docker pull ghcr.io/zollo/artex-python:latest
docker tag ghcr.io/zollo/artex-python:latest artex-cli
```

| Tag | Meaning |
| --- | --- |
| `latest` | The current `main`. |
| `sha-<commit>` | One commit. |
| `<version>`, `<major>.<minor>` | A release, from a `v*` tag. |

The images are built for `linux/amd64` and `linux/arm64`.
+++ Build
```bash
git clone https://github.com/zollo/artex-python && cd artex-python
docker build -t artex-cli .
```

The image uses Python 3.14. To pick another supported version:

```bash
docker build --build-arg PYTHON_VERSION=3.12 -t artex-cli .
```
+++

The examples below use the name `artex-cli`. [Podman](https://podman.io/) works the same
way: replace `docker` with `podman`.

## Run it

The image's entry point is `artex-cli`, so everything after the image name is passed to
the tool:

```bash
docker run --rm artex-cli --version
docker run --rm -e ARTEX_URL -e ARTEX_TOKEN artex-cli tasks list -o table
```

`-e ARTEX_URL -e ARTEX_TOKEN` copies the two variables from your shell into the container.
See [Configuration](../cli/configuration.md) for all of them.

## Reach a server on your own machine

Inside a container, `127.0.0.1` is the container itself, so the default address
`http://127.0.0.1:8787` does not reach an ARTEX server that runs on the host.

+++ Linux
Share the host's network:

```bash
docker run --rm --network host -e ARTEX_TOKEN artex-cli tasks list
```
+++ Docker Desktop (macOS, Windows)
Use the host's special name:

```bash
docker run --rm -e ARTEX_URL=http://host.docker.internal:8787 -e ARTEX_TOKEN artex-cli tasks list
```
+++

If the server listens only on `127.0.0.1`, only the Linux form reaches it.

## Keep a login

The image sets `ARTEX_CONFIG=/config/config.json`. Mount a volume on `/config` and the
session that `login` saves is there on the next run:

```bash
docker volume create artex-config

docker run --rm -it -v artex-config:/config artex-cli --url https://artex.example login
docker run --rm     -v artex-config:/config artex-cli tasks list
```

`-it` gives `login` a terminal for the password prompt. Without a terminal, pass the
password on standard input:

```bash
printf '%s\n' "$ARTEX_ADMIN_PASSWORD" |
  docker run --rm -i -v artex-config:/config artex-cli --url https://artex.example login --password-stdin
```

!!!warning
The volume holds a session token. Treat it like the config file on your own machine.
!!!

## Read and write files

The working directory in the container is `/work`. Mount a directory there for commands
that read or write files, such as `--ca-bundle`:

```bash
docker run --rm -v "$PWD:/work" -e ARTEX_URL -e ARTEX_TOKEN artex-cli --ca-bundle private-ca.pem tasks list
```

Output goes to standard output, so a redirect on the host needs no mount:

```bash
docker run --rm -e ARTEX_URL -e ARTEX_TOKEN artex-cli tasks list > tasks.json
```

The tool runs as an unprivileged user with uid and gid `10001`. If it must write into a
mounted directory, run it as yourself:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/work" -e ARTEX_URL -e ARTEX_TOKEN artex-cli ...
```

## A shell alias

```bash
alias artex-cli='docker run --rm -i -v artex-config:/config -v "$PWD:/work" -e ARTEX_URL -e ARTEX_TOKEN artex-cli'

artex-cli tasks list -o table
```

## In CI

A GitHub Actions job can run in the image. The job needs a shell, which the image has:

```yaml
jobs:
  list-tasks:
    runs-on: ubuntu-latest
    container: ghcr.io/zollo/artex-python:latest
    env:
      ARTEX_URL: ${{ secrets.ARTEX_URL }}
      ARTEX_TOKEN: ${{ secrets.ARTEX_TOKEN }}
    steps:
      - run: artex-cli tasks list
```

## Use the library in the image

The image is a normal Python image with `artex_client` installed, so it can also run a
script:

```bash
docker run --rm -v "$PWD:/work" -e ARTEX_URL -e ARTEX_TOKEN --entrypoint python artex-cli script.py
```
