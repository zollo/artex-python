---
label: Docker container
icon: container
order: 250
templating: false
---

# Docker container

`artex-cli` is published as a container image, so you can run it without Python on the
machine: on a workstation, in a scheduled job or in CI. The image is the Alpine Python
base image plus the package, about 90 MB, for `linux/amd64` and `linux/arm64`.

```bash
docker run --rm -e ARTEX_URL -e ARTEX_TOKEN ghcr.io/zollo/artex-python:latest tasks list -o table
```

[Podman](https://podman.io/) works the same way: replace `docker` with `podman`.

## Get the image

+++ Pull
The image is public on the GitHub Container Registry, so no login is needed:

```bash
docker pull ghcr.io/zollo/artex-python:latest
```

The examples on this page use the short name `artex-cli`. Give the image that name once:

```bash
docker tag ghcr.io/zollo/artex-python:latest artex-cli
```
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

### Tags

| Tag | Example | What it is | Moves? |
| --- | --- | --- | --- |
| `latest` | `:latest` | The current `main` branch. | On every change to `main`. |
| `<major>.<minor>.<patch>` | `:0.2.0` | One release. | Never. |
| `<major>.<minor>` | `:0.2` | The newest patch release of that minor version. | With each patch release. |
| `sha-<commit>` | `:sha-0142c0e` | One commit on `main`. | Never. |

The version of the image is the version of the package inside it. A release publishes the
package and the image together under one number: release `0.2.0` is the tag `v0.2.0`, the
package `artex-client 0.2.0` and the image `:0.2.0`. The publishing workflow reads the
number from the package and refuses a tag that does not match it. The image also carries
the number in its `org.opencontainers.image.version` label.

A release is made by merging the release pull request, see
[Versions and releases](../project/releasing.md). The version tags appear with the first
release. Until then, use `latest` or a `sha-` tag. The
[package page](https://github.com/zollo/artex-python/pkgs/container/artex-python) lists the
tags that exist.

Which tag to use:

- **Trying it out:** `latest`.
- **Scripts and scheduled jobs:** a release tag such as `0.2`, so a job does not change
  under you. Before 1.0.0 a new minor version can contain a breaking change.
- **Exactly the same bytes every time:** the digest.

```bash
docker pull ghcr.io/zollo/artex-python:latest
docker inspect --format '{{index .RepoDigests 0}}' ghcr.io/zollo/artex-python:latest
# ghcr.io/zollo/artex-python@sha256:...   use this name in place of a tag
```

To see which version an image holds:

```bash
docker run --rm artex-cli --version
# artex-cli 0.2.0

docker inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}}' ghcr.io/zollo/artex-python:latest
# 0.2.0
```

`latest` and `sha-` images are built from `main`, so they hold the last released version
number plus the changes made since.

## What the image sets up

| Setting | Value | Why |
| --- | --- | --- |
| Entry point | `artex-cli` | Everything after the image name goes to the tool. |
| Default command | `--help` | Running the image with no arguments prints the help. |
| User | `artex`, uid and gid `10001` | The tool does not run as root. |
| Working directory | `/work` | Relative paths in `--output-file`, `-d @file` and `--ca-bundle` start here. |
| `ARTEX_CONFIG` | `/config/config.json` | Where `login` saves the session. |
| Volume | `/config` | Mount a volume here to keep the session between runs. |

The image contains Python and the `artex_client` package. It has a POSIX shell (`sh`), and
no `bash`, `jq`, `curl` or `unzip`. Run those on the host, on the files the container wrote.

## Run it

```bash
docker run --rm artex-cli --version
docker run --rm artex-cli resources -o table
docker run --rm -e ARTEX_URL -e ARTEX_TOKEN artex-cli tasks list -o table
```

`--rm` removes the container when the command ends. A container starts with none of your
shell's settings, so the server address and the credentials must be passed in. The next
two sections show how.

## Pass the server address

The tool looks for the address in `--url`, then `ARTEX_URL`, then the saved login.

```bash
docker run --rm -e ARTEX_URL=https://artex.example -e ARTEX_TOKEN artex-cli tasks list
docker run --rm -e ARTEX_TOKEN artex-cli --url https://artex.example tasks list
```

### A server on your own machine

Inside a container, `127.0.0.1` is the container itself. So the default address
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

### A server in another container

Put both on the same Docker network and use the server container's name:

```bash
docker run --rm --network artex-net -e ARTEX_URL=http://artex:8787 -e ARTEX_TOKEN artex-cli tasks list
```

## Pass credentials

There are four ways. Pick by how long the credential should live.

| Way | Good for | The credential lives in |
| --- | --- | --- |
| [Environment variables](#environment-variables) | One command, CI | Your shell or the CI secret store |
| [An env file](#an-env-file) | Scheduled jobs, Compose | A file on the host |
| [A saved login in a volume](#a-saved-login-in-a-volume) | Daily use on a workstation | A Docker volume |
| [Your existing config file](#your-existing-config-file) | You also use `artex-cli` outside Docker | `~/.config/artex` |

### Environment variables

`-e NAME` with no value copies the variable from your shell, so the token itself is not
written in the command:

```bash
export ARTEX_URL=https://artex.example
export ARTEX_TOKEN="$(cat ~/.secrets/artex-token)"

docker run --rm -e ARTEX_URL -e ARTEX_TOKEN artex-cli tasks list
```

All the variables the tool reads work this way: `ARTEX_URL`, `ARTEX_TOKEN`,
`ARTEX_PASSWORD`, `ARTEX_CONFIG`, and `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY`. See
[Configuration](../cli/configuration.md).

### An env file

Put the settings in a file that only you can read:

```bash
cat > artex.env <<'EOF'
ARTEX_URL=https://artex.example
ARTEX_TOKEN=paste-the-token-here
EOF
chmod 600 artex.env

docker run --rm --env-file artex.env artex-cli tasks list -o table
```

Docker reads the file as it is: do not put quotes around the values.

### A saved login in a volume

Log in once. The session is saved in the volume and used by every later run:

```bash
docker volume create artex-config

docker run --rm -it -v artex-config:/config artex-cli --url https://artex.example login
docker run --rm     -v artex-config:/config artex-cli tasks list -o table
```

`-it` gives `login` a terminal for the password prompt. Without a terminal, pass the
password on standard input:

```bash
printf '%s\n' "$ARTEX_ADMIN_PASSWORD" |
  docker run --rm -i -v artex-config:/config artex-cli --url https://artex.example login --password-stdin
```

`login` saves the address too, so later commands need no `ARTEX_URL`. To end the session:

```bash
docker run --rm -v artex-config:/config artex-cli logout
docker volume rm artex-config      # removes the saved address as well
```

For several servers, save one [profile](../cli/profiles.md) per server in the same volume.
`setup` asks for each value and needs `-it`:

```bash
docker run --rm -it -v artex-config:/config artex-cli setup

docker run --rm -v artex-config:/config artex-cli profiles list -o table
docker run --rm -v artex-config:/config artex-cli --profile staging tasks list
docker run --rm -v artex-config:/config -e ARTEX_PROFILE=staging artex-cli tasks list
```

### Your existing config file

If you have already run `artex-cli login` on the host, mount that directory. The file is
readable by you only, so the container must run as you:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$HOME/.config/artex:/config" artex-cli tasks list
```

### Keep the credentials safe

- The session token is a bearer credential. Anyone who has it can act as you.
- Avoid `--token` and `-e ARTEX_TOKEN=<value>` typed in full: the value lands in your shell
  history and in the process list. Prefer `-e ARTEX_TOKEN` with no value, or an env file.
- Do not build a token or a password into an image, and do not commit an env file.
- A named volume with a saved login holds the token. Treat it like the config file on your
  own machine.

### A private certificate authority

Mount the CA bundle and point `--ca-bundle` at it:

```bash
docker run --rm -e ARTEX_URL -e ARTEX_TOKEN \
  -v /etc/ssl/private-ca.pem:/ca.pem:ro \
  artex-cli --ca-bundle /ca.pem tasks list
```

## Read and write files

The container cannot see your files until you mount them. The working directory is
`/work`, so mount a directory there and use relative paths:

```bash
# Read: create a task from a file in the current directory
docker run --rm --env-file artex.env -v "$PWD:/work:ro" artex-cli tasks create -d @task.json

# Write: save a download into the current directory
docker run --rm --env-file artex.env --user "$(id -u):$(id -g)" -v "$PWD:/work" \
  artex-cli api GET /exploration/findings/export -p format=csv -p scope=all --output-file findings.csv
```

### Who owns the files

The tool runs as uid `10001`. That user can write into a named volume mounted on `/work`,
and usually cannot write into a directory of yours. For a directory on the host, add
`--user "$(id -u):$(id -g)"`: the tool then runs as you, and the files it writes belong to
you.

| Mount | Add `--user`? | The files belong to |
| --- | --- | --- |
| A host directory, `-v "$PWD/exports:/work"` | Yes | You |
| A named volume, `-v artex-exports:/work` | No | uid `10001` |

With rootless Docker or Podman the user mapping differs. If the write is refused there,
use `--user 0:0`, which maps to your own user on the host.

### Without a mount

Output goes to standard output, so a redirect on the host needs no mount at all. Messages
go to standard error and stay out of the file:

```bash
docker run --rm --env-file artex.env artex-cli tasks list > tasks.json
docker run --rm --env-file artex.env artex-cli findings list -p task=3 | jq -r '.[].title'
```

For input from standard input, add `-i`:

```bash
docker run --rm -i --env-file artex.env artex-cli tasks create -d - < task.json
```

## Examples

The examples use the env file from [above](#an-env-file).

### Export findings to a mounted directory

```bash
mkdir -p exports

docker run --rm --env-file artex.env --user "$(id -u):$(id -g)" -v "$PWD/exports:/work" \
  artex-cli api GET /exploration/findings/export \
  -p format=csv -p scope=all --output-file "findings-$(date +%F).csv"

ls exports
# findings-2026-12-20.csv
```

`$(date +%F)` is filled in by your shell, before the container starts. The other formats
and scopes work the same way, see [Exporting findings](../guides/exporting-findings.md):

```bash
# One task, high severity only, as JSON
docker run --rm --env-file artex.env --user "$(id -u):$(id -g)" -v "$PWD/exports:/work" \
  artex-cli api GET /exploration/findings/export \
  -p format=json -p scope=filtered -p task=3 -p severity=high --output-file task-3-high.json

# The zip of Markdown files, unpacked on the host
docker run --rm --env-file artex.env --user "$(id -u):$(id -g)" -v "$PWD/exports:/work" \
  artex-cli api GET /exploration/findings/export \
  -p format=md-zip -p scope=all --output-file findings.zip
unzip -o exports/findings.zip -d exports/findings/
```

### Export findings to a named volume

A named volume suits a job whose output another container picks up:

```bash
docker volume create artex-exports

docker run --rm --env-file artex.env -v artex-exports:/work \
  artex-cli api GET /exploration/findings/export -p format=md-zip -p scope=all --output-file findings.zip

# Look inside, or copy a file out
docker run --rm -v artex-exports:/work --entrypoint ls artex-cli -l /work
docker run --rm -v artex-exports:/work --entrypoint cat artex-cli /work/findings.zip > findings.zip
```

### Every format in one run

A small wrapper keeps the long command in one place:

```bash
#!/usr/bin/env bash
# export-all.sh: every export format into ./exports, with today's date in the name.
set -euo pipefail

image=ghcr.io/zollo/artex-python:latest
out="$PWD/exports"
stamp="$(date +%F)"
mkdir -p "$out"

artex() {
  docker run --rm --env-file artex.env --user "$(id -u):$(id -g)" -v "$out:/work" "$image" "$@"
}

artex api GET /exploration/findings/export -p format=json      -p scope=all --output-file "findings-$stamp.json"
artex api GET /exploration/findings/export -p format=csv       -p scope=all --output-file "findings-$stamp.csv"
artex api GET /exploration/findings/export -p format=md-single -p scope=all --output-file "findings-$stamp.md"
artex api GET /exploration/findings/export -p format=md-zip    -p scope=all --output-file "findings-$stamp.zip"
artex findings list -o table > "$out/findings-$stamp.txt"
```

The tool exits with 1 when the server refuses a request and 3 when it cannot be reached,
and `docker run` passes that code on, so `set -e` stops the script.

### A nightly export with cron

```bash
# /etc/cron.d/artex-export: every night at 02:15, as the user "backup"
15 2 * * * backup docker run --rm --env-file /etc/artex/artex.env --user "$(id -u backup):$(id -g backup)" -v /var/backups/artex:/work ghcr.io/zollo/artex-python:latest api GET /exploration/findings/export -p format=csv -p scope=all --output-file "findings-$(date +\%F).csv"
```

In a crontab, `%` must be written as `\%`. The user needs permission to run Docker, and
`/var/backups/artex` must belong to that user. Replace `latest` with a release tag once
one exists, so the job does not change under you.

### Docker Compose

```yaml
# compose.yaml
services:
  artex-cli:
    image: ghcr.io/zollo/artex-python:latest
    env_file: artex.env
    user: "1000:1000"            # your uid and gid, from `id -u` and `id -g`
    volumes:
      - artex-config:/config
      - ./exports:/work

volumes:
  artex-config:
```

```bash
docker compose run --rm artex-cli tasks list -o table
docker compose run --rm artex-cli api GET /exploration/findings/export \
  -p format=json -p scope=all --output-file findings.json
```

Create `exports/` yourself first. If Docker creates it, it belongs to root.

### GitHub Actions

```yaml
jobs:
  export-findings:
    runs-on: ubuntu-latest
    env:
      ARTEX_URL: ${{ secrets.ARTEX_URL }}
      ARTEX_TOKEN: ${{ secrets.ARTEX_TOKEN }}
    steps:
      - name: Export the findings
        run: |
          mkdir exports
          docker run --rm -e ARTEX_URL -e ARTEX_TOKEN \
            --user "$(id -u):$(id -g)" -v "$PWD/exports:/work" \
            ghcr.io/zollo/artex-python:latest \
            api GET /exploration/findings/export -p format=csv -p scope=all --output-file findings.csv
      - uses: actions/upload-artifact@v4
        with:
          name: findings
          path: exports/
```

The ARTEX server must be reachable from the runner. For a server on a private network,
use a self-hosted runner.

### Run a Python script in the image

The image is a normal Python image with `artex_client` installed. Change the entry point
to `python` to run a script, such as
[`examples/export_findings.py`](https://github.com/zollo/artex-python/blob/main/examples/export_findings.py)
from a clone of the repository:

```bash
docker run --rm --env-file artex.env --user "$(id -u):$(id -g)" -v "$PWD:/work" \
  --entrypoint python artex-cli examples/export_findings.py --format csv --out exports/
```

Or a one-liner:

```bash
docker run --rm --env-file artex.env --entrypoint python artex-cli \
  -c 'from artex_client import ArtexClient; print(len(ArtexClient.from_env().findings.list()))'
```

## A shell alias

With the saved login and the current directory mounted, the container behaves much like
an installed `artex-cli`:

```bash
alias artex-cli='docker run --rm -i --user "$(id -u):$(id -g)" -v "$HOME/.config/artex:/config" -v "$PWD:/work" ghcr.io/zollo/artex-python:latest'

artex-cli tasks list -o table
artex-cli api GET /exploration/findings/export -p format=csv -p scope=all --output-file findings.csv
```

Run `mkdir -p ~/.config/artex` once before the first use. For `login`, which prompts for
the password, run the command with `-it` by hand, or use `--password-stdin`.

## When something goes wrong

| What you see | Cause | What to do |
| --- | --- | --- |
| `cannot reach the server: ... Connection refused` with `127.0.0.1` | The address points at the container itself. | See [A server on your own machine](#a-server-on-your-own-machine). |
| `cannot write findings.csv: Permission denied` | uid `10001` cannot write into the mounted directory. | Add `--user "$(id -u):$(id -g)"`, see [Who owns the files](#who-owns-the-files). |
| `error 401: unauthorized` although you logged in | No volume on `/config`, so the session was lost with the container. Or `ARTEX_URL` differs from the address you logged in to: the saved token is sent only to its own server. | Mount the volume on every run, and use the same address. |
| `cannot read task.json: No such file or directory`, or the same for `--ca-bundle` | The file is on the host and was not mounted. | Mount its directory on `/work`. |
| `CERTIFICATE_VERIFY_FAILED` | The server uses a private certificate authority. | See [A private certificate authority](#a-private-certificate-authority). |
| `not found` on `docker pull` | The tag does not exist. | Check the [package page](https://github.com/zollo/artex-python/pkgs/container/artex-python). |

More in [Troubleshooting](../guides/troubleshooting.md).
