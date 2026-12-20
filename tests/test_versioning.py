"""The version number, and the commit message check the releases depend on."""

from __future__ import annotations

import importlib.util
import json
import re
import tomllib
from pathlib import Path

import pytest

import artex_client

ROOT = Path(__file__).resolve().parent.parent


def _load_checker():
    path = ROOT / "scripts" / "check_commit_message.py"
    spec = importlib.util.spec_from_file_location("check_commit_message", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load_checker()


def test_version_is_the_same_everywhere():
    version = artex_client.__version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert pyproject["project"]["version"] == version
    manifest = json.loads((ROOT / ".release-please-manifest.json").read_text())
    assert manifest == {".": version}
    assert f"label: v{version} # x-release-please-version" in (ROOT / "retype.yml").read_text()


def test_container_image_takes_its_version_from_the_package():
    script = ROOT / "scripts" / "package_version.py"
    spec = importlib.util.spec_from_file_location("package_version", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.package_version() == artex_client.__version__

    workflow = (ROOT / ".github" / "workflows" / "container.yml").read_text()
    # The release tags and the version label come from the package, never from the git tag alone.
    assert "type=semver" not in workflow
    assert "value=${{ steps.version.outputs.version }}" in workflow
    assert "org.opencontainers.image.version=${{ steps.version.outputs.version }}" in workflow
    assert '"$GITHUB_REF_NAME" != "v$version"' in workflow


def test_release_config_updates_every_file_that_holds_the_version():
    config = json.loads((ROOT / "release-please-config.json").read_text())
    package = config["packages"]["."]
    extra = {entry["path"] for entry in package["extra-files"]}
    assert extra == {"src/artex_client/_version.py", "retype.yml"}
    for path in extra:
        assert "x-release-please-version" in (ROOT / path).read_text()
    # Every type the check accepts has a changelog section, and the reverse.
    sections = {s["type"]: s for s in package["changelog-sections"]}
    assert set(sections) == set(checker.TYPES)
    # release-please opens a release for any commit in a visible section, so a
    # type is visible exactly when the check says it moves the version.
    for kind, bump in checker.TYPES.items():
        assert sections[kind].get("hidden", False) == (bump is None), kind


@pytest.mark.parametrize(
    "message",
    [
        "feat: add a findings export",
        "fix(cli): exit 3 when the server is unreachable",
        "feat!: drop Python 3.12",
        "refactor(resources)!: rename Collection.fetch",
        "chore(main): release 0.2.0",
        "docs: explain releases\n\nA longer body.",
        "Merge pull request #8 from zollo/some-branch",
        'Revert "feat: add a findings export"',
        "fixup! feat: add a findings export",
        "# a comment git leaves in the editor\nfix: the real title",
    ],
)
def test_accepts(message):
    assert checker.check(message) == []


@pytest.mark.parametrize(
    ("message", "fragment"),
    [
        ("Add findings export examples", "must look like"),
        ("feat:add a thing", "must look like"),
        ("feat : add a thing", "must look like"),
        ("feature: add a thing", "unknown type"),
        ("Feat: add a thing", "did you mean `feat`"),
        ("fix: handle a timeout.", "full stop"),
        ("fix: " + "x" * 100, "limit"),
        ("", "empty"),
        ("# only a comment", "empty"),
    ],
)
def test_rejects(message, fragment):
    problems = checker.check(message)
    assert problems and fragment in " ".join(problems)


@pytest.mark.parametrize(
    ("message", "bump"),
    [
        ("feat: a", "minor"),
        ("fix: a", "patch"),
        ("perf(client): a", "patch"),
        ("docs: a", None),
        ("ci: a", None),
        ("fix!: a", "major"),
        ("feat: a\n\nBREAKING CHANGE: the old name is gone", "major"),
        ("not conventional", None),
    ],
)
def test_bump(message, bump):
    assert checker.bump_of(message) == bump


@pytest.mark.parametrize(
    "title",
    ["Merge add an export", 'Revert "feat: add an export"', "fixup! feat: add an export"],
)
def test_strict_rejects_generated_titles(title):
    assert checker.check(title) == []
    assert checker.check(title, strict=True)
    assert checker.main(["--strict", "--message", title]) == 1


def test_strict_accepts_conventional_titles():
    assert checker.check("revert: add an export", strict=True) == []
    assert checker.main(["--strict", "--message", "chore(main): release 0.2.0"]) == 0


def test_command_line(tmp_path, capsys):
    assert checker.main(["--message", "feat: add a thing"]) == 0
    assert checker.main(["--message", "Add a thing"]) == 1
    assert "not a conventional commit: 'Add a thing'" in capsys.readouterr().err
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_text("fix: a thing\n\n# Please enter the commit message\n")
    assert checker.main(["--file", str(file)]) == 0
