#!/usr/bin/env python3
"""Print the package version from pyproject.toml.

The container workflow uses it to tag and label the image, so the image always
carries the version of the package inside it.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def package_version() -> str:
    with open(ROOT / "pyproject.toml", "rb") as handle:
        return tomllib.load(handle)["project"]["version"]


if __name__ == "__main__":
    print(package_version())
