"""Check that a commit message or pull request title follows Conventional Commits.

The release workflow reads the commit titles on ``main`` to choose the next
version number and to write the changelog, so a title it cannot read is a
change that is left out of both. See https://www.conventionalcommits.org.

    python scripts/check_commit_message.py --message "feat(cli): add --json"
    python scripts/check_commit_message.py --strict --message "$PR_TITLE"
    python scripts/check_commit_message.py --file .git/COMMIT_EDITMSG
    python scripts/check_commit_message.py --range origin/main..HEAD
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

# type -> what it does to the version number. Keep in step with
# "changelog-sections" in release-please-config.json.
TYPES = {
    "feat": "minor",
    "fix": "patch",
    "perf": "patch",
    "revert": "patch",
    "docs": None,
    "refactor": None,
    "test": None,
    "build": None,
    "ci": None,
    "style": None,
    "chore": None,
}

MAX_TITLE = 100

_TITLE = re.compile(
    r"^(?P<type>[A-Za-z]+)"
    r"(?:\((?P<scope>[^()\s]+)\))?"
    r"(?P<breaking>!)?"
    r": (?P<subject>\S.*)$"
)
# Titles that git or GitHub write themselves. They are fine on a branch, but not
# as a pull request title, which becomes the commit title on main.
_GENERATED = re.compile(r'^(Merge |Revert "|fixup! |squash! |amend! )')
_BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE: \S", re.MULTILINE)


def title_of(message: str) -> str:
    """The first line of a message that is not blank or a git comment."""
    for line in message.splitlines():
        if line.strip() and not line.startswith("#"):
            return line.rstrip()
    return ""


def check(message: str, *, strict: bool = False) -> list[str]:
    """Return the problems with ``message``. An empty list means it is fine.

    ``strict`` also rejects the titles git and GitHub generate (merges, reverts,
    fixups). Use it for a title that will land on main.
    """
    title = title_of(message)
    if not title:
        return ["the message is empty"]
    if not strict and _GENERATED.match(title):
        return []
    match = _TITLE.match(title)
    if match is None:
        return [
            "the title must look like `type: subject` or `type(scope): subject`, "
            f"where type is one of: {', '.join(TYPES)}"
        ]
    problems = []
    kind = match["type"]
    if kind not in TYPES:
        hint = f" (did you mean `{kind.lower()}`?)" if kind.lower() in TYPES else ""
        problems.append(f"unknown type `{kind}`{hint}; use one of: {', '.join(TYPES)}")
    if match["subject"].endswith("."):
        problems.append("the subject must not end with a full stop")
    if len(title) > MAX_TITLE:
        problems.append(f"the title is {len(title)} characters; the limit is {MAX_TITLE}")
    return problems


def bump_of(message: str) -> str | None:
    """The version part a valid message moves: "major", "minor", "patch" or None."""
    match = _TITLE.match(title_of(message))
    if match is None:
        return None
    if match["breaking"] or _BREAKING_FOOTER.search(message):
        return "major"
    return TYPES.get(match["type"])


def _messages_in(rev_range: str) -> list[str]:
    out = subprocess.run(
        ["git", "log", "--format=%B%x00", rev_range],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [m.strip() for m in out.split("\x00") if m.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--message", help="the message or pull request title to check")
    source.add_argument("--file", type=Path, help="a file holding the message (for a commit-msg hook)")
    source.add_argument("--range", dest="rev_range", help="check every commit in a git revision range")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="also reject generated titles (Merge, Revert \"...\", fixup!); for pull request titles",
    )
    args = parser.parse_args(argv)

    if args.message is not None:
        messages = [args.message]
    elif args.file is not None:
        messages = [args.file.read_text(encoding="utf-8")]
    else:
        messages = _messages_in(args.rev_range)

    failed = False
    for message in messages:
        problems = check(message, strict=args.strict)
        if problems:
            failed = True
            print(f"not a conventional commit: {title_of(message)!r}", file=sys.stderr)
            for problem in problems:
                print(f"  - {problem}", file=sys.stderr)
    if failed:
        print(
            "\nExamples: `feat(cli): add a --json flag`, `fix: retry on a dropped connection`, "
            "`feat!: drop Python 3.12`.\nSee docs/project/releasing.md.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
