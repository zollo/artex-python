"""Saved logins for ``artex-cli``: one named profile per ARTEX instance.

The config file holds any number of profiles and the name of the active one::

    {
      "version": 2,
      "active": "prod",
      "profiles": {
        "prod": {"url": "https://artex.example", "token": "...", "username": "ARTEX"},
        "lab":  {"url": "http://127.0.0.1:8787", "token": "...", "insecure": false}
      }
    }

A file written before profiles existed holds one login, ``{"url": ..., "token": ...}``.
It is read as a profile named ``default`` and rewritten in the new shape on the next save.
"""

from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from .errors import ArtexError

CONFIG_VERSION = 2
DEFAULT_PROFILE = "default"
#: What a profile may remember besides the address and the session token.
PROFILE_KEYS = ("url", "token", "username", "insecure", "ca_bundle", "flavor")

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


class ProfileError(ArtexError):
    """A profile name is malformed, unknown or already taken."""


def config_path() -> Path:
    """Where the profiles are kept."""
    override = os.environ.get("ARTEX_CONFIG")
    if override:
        return Path(override)
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "artex" / "config.json"


def check_name(name: str) -> str:
    if not _NAME.fullmatch(name):
        raise ProfileError(
            f"bad profile name {name!r}: use only letters, digits, '.', '_' and '-', "
            "and start with a letter or digit"
        )
    return name


def normalize(data: Any) -> dict[str, Any]:
    """Bring whatever the file held into the current shape."""
    config: dict[str, Any] = {"version": CONFIG_VERSION, "active": None, "profiles": {}}
    if not isinstance(data, dict):
        return config
    if isinstance(data.get("profiles"), dict):
        for name, profile in data["profiles"].items():
            if isinstance(profile, dict) and _NAME.fullmatch(str(name)):
                config["profiles"][str(name)] = {k: v for k, v in profile.items() if k in PROFILE_KEYS}
        active = data.get("active")
        config["active"] = active if active in config["profiles"] else None
    elif "url" in data or "token" in data:
        # The single login of a file written before profiles existed.
        config["profiles"][DEFAULT_PROFILE] = {k: v for k, v in data.items() if k in PROFILE_KEYS}
        config["active"] = DEFAULT_PROFILE
    if config["active"] is None and len(config["profiles"]) == 1:
        config["active"] = next(iter(config["profiles"]))
    return config


def load_config() -> dict[str, Any]:
    """Read the config file. A missing or unreadable file is an empty config."""
    try:
        data = json.loads(config_path().read_text())
    except (OSError, ValueError):
        data = None
    return normalize(data)


def save_config(config: dict[str, Any]) -> None:
    """Write the config readable by its owner only: it holds session tokens."""
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w") as handle:
        json.dump(normalize(config), handle, indent=2)
        handle.write("\n")
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)


def get_profile(config: dict[str, Any], name: str) -> dict[str, Any]:
    try:
        return config["profiles"][name]
    except KeyError:
        known = ", ".join(sorted(config["profiles"])) or "none saved yet"
        raise ProfileError(f"no profile named {name!r} (profiles: {known})") from None


def set_profile(config: dict[str, Any], name: str, values: dict[str, Any]) -> dict[str, Any]:
    """Create or change a profile. A value of ``None`` removes that key.

    The first profile saved becomes the active one.
    """
    profile = config["profiles"].setdefault(check_name(name), {})
    for key, value in values.items():
        if value is None:
            profile.pop(key, None)
        else:
            profile[key] = value
    if config.get("active") not in config["profiles"]:
        config["active"] = name
    return profile


def remove_profile(config: dict[str, Any], name: str) -> None:
    """Forget a profile. If it was the active one, no profile is active afterwards
    unless exactly one is left."""
    get_profile(config, name)
    del config["profiles"][name]
    if config.get("active") == name:
        remaining = list(config["profiles"])
        config["active"] = remaining[0] if len(remaining) == 1 else None


def describe(config: dict[str, Any], name: str) -> dict[str, Any]:
    """A profile as it may be shown: everything but the token itself."""
    profile = get_profile(config, name)
    row: dict[str, Any] = {
        "name": name,
        "active": config.get("active") == name,
        "url": profile.get("url", ""),
        "username": profile.get("username", ""),
        "logged_in": bool(profile.get("token")),
    }
    if profile.get("flavor"):
        row["flavor"] = profile["flavor"]
    if profile.get("insecure"):
        row["insecure"] = True
    if profile.get("ca_bundle"):
        row["ca_bundle"] = profile["ca_bundle"]
    return row
