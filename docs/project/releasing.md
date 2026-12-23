---
label: Versions and releases
icon: tag
order: 150
---

# Versions and releases

The project follows [Semantic Versioning](https://semver.org), and the version number is
worked out from the commit history. Nobody edits it by hand. For that to work, every commit
on `main` is a [conventional commit](https://www.conventionalcommits.org).

## Commit titles

```text
type(scope): subject
```

The scope is optional. The subject is a short description in the imperative, with no full
stop at the end. The whole title is at most 100 characters.

| Type | Use it for | Effect on the version | In the changelog |
| --- | --- | --- | --- |
| `feat` | A new capability for users | Minor | Yes |
| `fix` | A bug fix | Patch | Yes |
| `perf` | A change that only makes something faster | Patch | Yes |
| `revert` | Undoing an earlier commit | Patch | Yes |
| `docs` | Documentation only | None | No |
| `refactor` | A code change with no change in behaviour | None | No |
| `test` | Tests only | None | No |
| `build` | Packaging, the container image, dependencies | None | No |
| `ci` | Workflows | None | No |
| `style` | Formatting | None | No |
| `chore` | Anything else that users do not see | None | No |

Examples:

```text
feat(cli): add a --json flag to findings list
fix: retry once when the server drops the connection
docs: explain how to rotate an API key
```

### Breaking changes

Put `!` before the colon, or add a `BREAKING CHANGE:` footer that says what changed:

```text
feat(client)!: require a timeout

BREAKING CHANGE: ArtexClient no longer has a default timeout. Pass timeout= explicitly.
```

A breaking change raises the major version from 1.0.0 onwards. Before 1.0.0 it raises the
minor version, so 0.4.2 becomes 0.5.0.

## Pull requests

Pull requests are squash-merged, and the pull request title becomes the commit title on
`main`. So the title of the pull request is the one that counts. The **PR title** check
fails when it is not a conventional commit. That includes the title GitHub writes for a
revert: rename `Revert "..."` to `revert: ...`. The commits inside the pull request can be
anything.

To check your own commits as you make them, turn on the hook once per clone:

```bash
git config core.hooksPath .githooks
```

Or check by hand:

```bash
python scripts/check_commit_message.py --message "feat: add a thing"
python scripts/check_commit_message.py --range origin/main..HEAD
```

## How a release happens

1. Changes are merged to `main` with conventional titles.
2. The **Release** workflow runs [release-please](https://github.com/googleapis/release-please).
   When there is a `feat`, a `fix` or another change that moves the version, it opens a pull
   request named `chore(main): release X.Y.Z`, and keeps it up to date as more changes land.
   That pull request changes the version number and adds the new section to `CHANGELOG.md`.
3. To release, merge that pull request. Nothing is released until you do.
4. The workflow then creates the tag `vX.Y.Z` and a GitHub release with the notes, attaches
   the built wheel and source archive, and publishes the container image as
   `ghcr.io/zollo/artex-python:X.Y.Z` and `:X.Y`.

The package and the container image always share one version number. The image is tagged
and labelled with the version read from `pyproject.toml`, and the Container workflow fails
when the tag it was started for is not `v` plus that version.

Merging the release pull request also updates the version shown on this site.

## Where the version lives

| File | What reads it |
| --- | --- |
| `pyproject.toml` | The package build |
| `src/artex_client/_version.py` | `artex_client.__version__` and `artex-cli --version` |
| `retype.yml` | The label on this site |
| `.release-please-manifest.json` | release-please, as the last released version |

The release pull request changes all four together, and a test fails if they disagree.
Lines marked `x-release-please-version` are the ones it rewrites. Leave the marker in place.

## Choosing a version yourself

To release a particular version, for example 1.0.0, merge a commit whose message has this
footer:

```text
chore: prepare 1.0.0

Release-As: 1.0.0
```

## Settings the workflow needs

- **Settings, Actions, General, Workflow permissions:** turn on *Allow GitHub Actions to
  create and approve pull requests*. Without it the workflow cannot open the release pull
  request.
- **Settings, Secrets and variables, Actions:** add a secret named `RELEASE_PLEASE_TOKEN`
  holding a fine-grained personal access token for this repository with read and write
  access to *Contents* and *Pull requests*. The release pull request is then opened as the
  token's owner and its checks start by themselves.

  Without the secret the workflow still works, using its own token, but GitHub holds the
  checks on each release pull request until someone presses **Approve workflows to run**.
  When the token expires, release-please fails with an authentication error: replace the
  secret with a new token.
