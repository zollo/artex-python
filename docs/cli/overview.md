---
label: Overview
icon: terminal
order: 400
---

# Command line overview

`artex-cli` is a command line front end for the library. Its resource commands are
generated from the same table as the library's attributes, so anything `client.tasks` can
do, `artex-cli tasks` can do.

```bash
artex-cli setup                                      # save a server and log in, step by step
artex-cli status
artex-cli resources -o table                         # every resource and what it supports

artex-cli tasks list -o table
artex-cli tasks get 3
artex-cli tasks create -d @task.json -s name="Acme web"
artex-cli tasks update 3 -s pinned=true
artex-cli tasks action control 3 -s action=pause
artex-cli tasks delete 3 -s delete_findings=true
```

`python -m artex_client` runs the same tool.

## Shape of a command

```
artex-cli [global options] COMMAND [OPERATION] [arguments] [options]
```

There are two kinds of command:

| Kind | Commands |
| --- | --- |
| Session and server | `login`, `logout`, `init`, `status`, `resources`, `api` |
| Profiles | `setup`, `profiles`, `sync`: [several instances](profiles.md) and [copying settings between them](sync.md) |
| Resources | One per resource: `tasks`, `findings`, `llm-profiles` and so on, each with `list`, `get`, `create`, `update`, `delete` and `action` as far as the API supports them |

## Global options

Global options go before the command.

| Option | Meaning |
| --- | --- |
| `--profile NAME` | Saved profile to use. Default: `ARTEX_PROFILE`, then the active profile. |
| `--url URL` | Server address. Default: the profile's, then `http://127.0.0.1:8787`. |
| `--token TOKEN` | Session token. Default: `ARTEX_TOKEN`, then the profile's. |
| `--flavor official\|artex070` | Which ARTEX the server is. Default: `ARTEX_FLAVOR`, then the profile's, then ask the server. |
| `--timeout SECONDS` | Seconds to wait for a response. Default 30. |
| `--insecure` | Do not verify the TLS certificate. |
| `--ca-bundle FILE` | CA bundle to verify the server with. |
| `-o`, `--output json\|table` | Output format. Default `json`. Also accepted after the command. |
| `--version` | Print the version and exit. |
| `-h`, `--help` | Help. Works at every level. |

## Getting help

Help is generated from the resource table, so it is always current:

```bash
artex-cli --help                 # every command
artex-cli tasks --help           # the operations of a resource
artex-cli tasks create --help    # the options of an operation
artex-cli tasks action --help    # the actions of a resource, with what each expects
artex-cli resources -o table     # every resource and its operations
```

## Next

[!ref](commands.md)
[!ref](input-and-output.md)
[!ref](profiles.md)
[!ref](sync.md)
[!ref](configuration.md)
