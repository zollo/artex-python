---
label: Profiles
icon: people
order: 180
---

# Profiles: several ARTEX instances

A profile is one ARTEX instance as `artex-cli` knows it: the server's address, your session
on it and how to verify its certificate. You can save as many as you like, one is the
**active** profile, and every command uses the active profile unless you name another.

```bash
artex-cli setup                              # add a profile step by step
artex-cli profiles list -o table             # see them all
artex-cli profiles use lab                   # make another one active
artex-cli --profile prod tasks list          # use one for a single command
```

## The setup wizard

`artex-cli setup` asks for what a profile needs, checks it against the server and saves it.

```
$ artex-cli setup
No profiles yet. A profile is one ARTEX instance and your login to it.
Profile name [default]: prod
Server address [http://127.0.0.1:8787]: https://artex.example
Verify the server's TLS certificate? (Y/n):
  Reached ARTEX 1.4.0 at https://artex.example.
Username [ARTEX]:
Password (leave empty to log in later):
  Logged in as ARTEX.
  Saved profile 'prod' (logged in).
Add another profile? (y/N): y
Profile name: lab
Server address [http://127.0.0.1:8787]:
  Reached ARTEX 1.4.0 at http://127.0.0.1:8787.
Username [ARTEX]:
Password (leave empty to log in later):
  Logged in as ARTEX.
Make 'lab' the active profile? (now: prod) (y/N):
  Saved profile 'lab' (logged in).
Add another profile? (y/N):
Done. Active profile: prod. See `artex-cli profiles list`; switch with `artex-cli profiles use NAME`.
```

- Press Enter to take the value in brackets.
- The first profile you save becomes the active one. For later ones the wizard asks.
- If the server cannot be reached, the wizard asks whether to save the profile anyway.
- Leave the password empty to save the address only and run `artex-cli --profile NAME login`
  later. A wrong password can be tried again.
- Give an existing name to change that profile. If its address changes, its saved session is
  dropped, because a token belongs to the server that issued it.
- `--name NAME` and the global `--url`, `--insecure` and `--ca-bundle` options fill in the
  first profile's answers: `artex-cli --url https://artex.example setup --name prod`.

The wizard needs a terminal. In a script, create a profile with `login` instead:

```bash
printf '%s\n' "$ARTEX_ADMIN_PASSWORD" |
  artex-cli --profile staging --url https://staging.example login --password-stdin
```

## See the profiles

```bash
artex-cli profiles list -o table
```

```
NAME  ACTIVE  URL                    USERNAME  LOGGED_IN
lab   no      http://127.0.0.1:8787  ARTEX     yes
prod  yes     https://artex.example  ARTEX     yes
```

`artex-cli profiles show` prints the profile in use, and `artex-cli profiles show lab` a
named one. Neither command ever prints a session token.

## Choose the profile

```bash
artex-cli profiles use lab                   # from now on
artex-cli --profile prod findings list       # this command only
export ARTEX_PROFILE=prod                    # this shell
```

The first of these that is set wins:

| Order | Source |
| --- | --- |
| 1 | `--profile NAME` |
| 2 | `ARTEX_PROFILE` |
| 3 | The active profile |

Naming a profile that does not exist is an error, except for `login` and `init`, which
create it. `--url`, `--token`, `ARTEX_URL` and `ARTEX_TOKEN` still override what the chosen
profile saved, and a saved token is still sent only to the address it was saved for.

## Log in, log out, remove

```bash
artex-cli --profile lab login                # refresh the session of one profile
artex-cli --profile lab logout               # forget its token, keep the profile
artex-cli profiles remove lab                # forget the profile; asks first, -y to skip
```

`login` saves to the profile in use, so `artex-cli --url https://other.example login`
repoints the active profile. To add an instance next to it, name a new profile:
`artex-cli --profile other --url https://other.example login`.

`login` also remembers the user name, the [server flavor](../guides/server-flavors.md), and `--insecure` or `--ca-bundle` if you passed one,
so later commands on that profile need no options. Removing the active profile leaves no
profile active until you pick one, unless only one is left.

## Commands

| Command | What it does |
| --- | --- |
| `setup [--name NAME]` | Add or change profiles step by step. |
| `profiles list` | Every profile: name, whether it is active, address, user name, whether a session is saved. |
| `profiles show [NAME]` | One profile. Default: the one in use. |
| `profiles use NAME` | Make a profile the active one. |
| `profiles remove NAME [-y]` | Forget a profile and its session. |

## Next

[!ref](sync.md)
[!ref](configuration.md)
