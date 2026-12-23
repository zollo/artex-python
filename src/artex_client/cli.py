"""``artex-cli``: a command line front end for :mod:`artex_client`.

The resource commands are generated from :data:`artex_client.resources.SPECS`,
so every resource the library knows has ``list``, ``get``, ``create``,
``update``, ``delete`` and ``action`` here, as far as the API supports them.
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import profiles, sync
from ._version import __version__
from .client import DEFAULT_URL, ArtexClient, Response
from .errors import APIError, ArtexConnectionError, ArtexError
from .profiles import config_path, load_config, save_config
from .resources import FLAVOR_NAMES, FLAVORS, SPECS, Assets, ResourceSpec

DEFAULT_USERNAME = "ARTEX"
EXIT_API, EXIT_USAGE, EXIT_CONNECTION = 1, 2, 3


class UsageError(ArtexError):
    """The command line was valid for argparse but cannot be carried out."""


# ------------------------------------------------------------- input values


def parse_value(text: str) -> Any:
    """Read a ``key=value`` value as JSON when it is JSON, else as a string."""
    try:
        return json.loads(text)
    except ValueError:
        return text


def parse_pairs(pairs: Sequence[str] | None, *, typed: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for pair in pairs or ():
        key, sep, value = pair.partition("=")
        if not sep or not key:
            raise UsageError(f"expected key=value, got {pair!r}")
        out[key] = parse_value(value) if typed else value
    return out


def read_data(arg: str | None) -> Any:
    """Load ``--data``: inline JSON, ``@file`` or ``-`` for standard input."""
    if arg is None:
        return None
    if arg == "-":
        text = sys.stdin.read()
    elif arg.startswith("@"):
        try:
            text = Path(arg[1:]).read_text()
        except OSError as exc:
            raise UsageError(f"cannot read {arg[1:]}: {exc.strerror}") from exc
    else:
        text = arg
    try:
        return json.loads(text)
    except ValueError as exc:
        raise UsageError(f"--data is not valid JSON: {exc}") from exc


def body_from(args: argparse.Namespace) -> Any:
    """Combine ``--data`` and ``--set`` into one request body."""
    data = read_data(getattr(args, "data", None))
    fields = parse_pairs(getattr(args, "set", None), typed=True)
    if data is None:
        return fields
    if isinstance(data, dict):
        return {**data, **fields}
    if fields:
        raise UsageError("--set needs --data to be a JSON object")
    return data


# ------------------------------------------------------------------ output

_PREFERRED_COLUMNS = ("id", "key", "name", "title", "type", "kind", "status", "state", "severity", "enabled")


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    text = str(value).replace("\n", " ")
    return text if len(text) <= 60 else text[:57] + "..."


def format_table(rows: list[dict[str, Any]]) -> str:
    keys: list[str] = []
    for row in rows:
        for key in row:
            if key not in keys:
                keys.append(key)
    columns = [k for k in _PREFERRED_COLUMNS if k in keys]
    for key in keys:
        if len(columns) >= 8:
            break
        if key not in columns and not any(isinstance(r.get(key), (dict, list)) for r in rows):
            columns.append(key)
    table = [[c.upper() for c in columns]] + [[_cell(r.get(c)) for c in columns] for r in rows]
    widths = [max(len(line[i]) for line in table) for i in range(len(columns))]
    return "\n".join(
        "  ".join(v.ljust(w) for v, w in zip(line, widths, strict=True)).rstrip() for line in table
    )


def emit(result: Any, args: argparse.Namespace) -> None:
    """Print a result in the format ``--output`` asks for."""
    if result is None:
        return
    if isinstance(result, Response):
        result = result.content
    if isinstance(result, bytes):
        sys.stdout.flush()
        sys.stdout.buffer.write(result)
        return
    if isinstance(result, str):
        print(result)
        return
    if getattr(args, "output", "json") == "table":
        rows = result
        if isinstance(rows, dict):
            lists = [v for v in rows.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
            rows = lists[0] if len(lists) == 1 else [rows]
        if isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows):
            print(format_table(rows))
            return
        if rows == []:
            return
    print(json.dumps(result, indent=2, ensure_ascii=False))


# ----------------------------------------------------------------- commands


def selected_profile(args: argparse.Namespace, config: dict[str, Any]) -> str:
    """The profile this run uses: ``--profile``, then ``ARTEX_PROFILE``, then the active one.

    A name given explicitly must exist, except for the commands that create a profile.
    """
    name = args.profile or os.environ.get("ARTEX_PROFILE")
    if not name:
        return config["active"] or profiles.DEFAULT_PROFILE
    profiles.check_name(name)
    if name not in config["profiles"] and not getattr(args, "creates_profile", False):
        profiles.get_profile(config, name)  # raises, naming the profiles there are
    return name


def profile_client(args: argparse.Namespace, profile: dict[str, Any], *, overrides: bool) -> ArtexClient:
    """A client for a saved profile. ``overrides`` lets ``--url``, ``--token`` and the
    environment win over what the profile saved, as they do for the profile in use."""
    saved_url = str(profile.get("url") or "")
    url = (args.url or os.environ.get("ARTEX_URL") if overrides else None) or saved_url or DEFAULT_URL
    token = (args.token or os.environ.get("ARTEX_TOKEN")) if overrides else None
    if not token and profile.get("token") and url.rstrip("/") == saved_url.rstrip("/"):
        # A saved token belongs to the server it was issued by; never send it elsewhere.
        token = profile["token"]
    flavor = (args.flavor or os.environ.get("ARTEX_FLAVOR") or None) if overrides else None
    if flavor and flavor not in FLAVORS:
        raise UsageError(f"ARTEX_FLAVOR must be one of {', '.join(FLAVORS)}, got {flavor!r}")
    if not flavor and profile.get("flavor") in FLAVORS and url.rstrip("/") == saved_url.rstrip("/"):
        # Like the token, a remembered flavor is a fact about one server.
        flavor = profile["flavor"]
    ca_bundle = args.ca_bundle or profile.get("ca_bundle")
    verify: bool | str = True
    if args.insecure or (profile.get("insecure") and not args.ca_bundle):
        verify = False
    elif ca_bundle:
        verify = ca_bundle
    try:
        return ArtexClient(url, token=token, timeout=args.timeout, verify=verify, flavor=flavor)
    except OSError as exc:
        if not ca_bundle:
            raise
        raise UsageError(f"cannot read {ca_bundle}: {exc.strerror or exc}") from exc


def make_client(args: argparse.Namespace, config: dict[str, Any]) -> ArtexClient:
    profile = config["profiles"].get(selected_profile(args, config), {})
    return profile_client(args, profile, overrides=True)


def read_password(args: argparse.Namespace, prompt: str = "Password: ") -> str:
    if getattr(args, "password_stdin", False):
        return sys.stdin.readline().rstrip("\n")
    return os.environ.get("ARTEX_PASSWORD") or getpass.getpass(prompt)


def tls_options(args: argparse.Namespace) -> dict[str, Any]:
    """The TLS options of this run, as a profile remembers them."""
    if args.insecure:
        return {"insecure": True, "ca_bundle": None}
    if args.ca_bundle:
        return {"insecure": None, "ca_bundle": str(Path(args.ca_bundle).expanduser().resolve())}
    return {}


def save_session(args: argparse.Namespace, client: ArtexClient, username: str | None = None) -> str:
    """Save the client's address and token to the profile in use. Returns its name."""
    config = load_config()
    name = selected_profile(args, config)
    values: dict[str, Any] = {"url": client.base_url, "token": client.token, **tls_options(args)}
    with contextlib.suppress(ArtexError):  # the login worked; not knowing the flavor must not undo it
        values["flavor"] = client.flavor
    if username:
        values["username"] = username
    profiles.set_profile(config, name, values)
    save_config(config)
    return name


def cmd_login(client: ArtexClient, args: argparse.Namespace) -> Any:
    config = load_config()
    saved = config["profiles"].get(selected_profile(args, config), {})
    username = args.username or saved.get("username") or DEFAULT_USERNAME
    client.login(username, read_password(args))
    name = save_session(args, client, username)
    print(
        f"Logged in to {client.base_url} as {username}. "
        f"Session saved to profile {name!r} in {config_path()}.",
        file=sys.stderr,
    )
    return None


def cmd_logout(client: ArtexClient, args: argparse.Namespace) -> Any:
    # An expired session is already gone; drop the saved token either way.
    with contextlib.suppress(APIError):
        client.logout()
    config = load_config()
    profile = config["profiles"].get(selected_profile(args, config), {})
    if profile.pop("token", None) is not None:
        save_config(config)
    print("Logged out.", file=sys.stderr)
    return None


def cmd_init(client: ArtexClient, args: argparse.Namespace) -> Any:
    token = client.init_password(read_password(args, "New password: "), args.setup_token)
    if token:
        client.token = token
        save_session(args, client)
    print("Password set." + (" Session saved." if token else " Run `artex-cli login` next."), file=sys.stderr)
    return None


# ----------------------------------------------------------------- profiles


def cmd_profiles(args: argparse.Namespace) -> Any:
    config = load_config()
    op = args.operation
    if op == "list":
        rows = [profiles.describe(config, name) for name in sorted(config["profiles"])]
        if not rows and args.output == "table":
            print("No profiles yet. Run `artex-cli setup` to add one.", file=sys.stderr)
        return rows
    if op == "show":
        name = args.name or selected_profile(args, config)
        return profiles.describe(config, name)
    if op == "use":
        profiles.get_profile(config, args.name)
        config["active"] = args.name
        save_config(config)
        url = config["profiles"][args.name].get("url", "")
        print(f"Active profile is now {args.name!r} ({url}).", file=sys.stderr)
        return None
    if op == "remove":
        profiles.get_profile(config, args.name)
        confirm(f"Remove profile {args.name}?", args)
        profiles.remove_profile(config, args.name)
        save_config(config)
        print(f"Removed profile {args.name!r}.", file=sys.stderr)
        if config["active"] is None and config["profiles"]:
            print("No profile is active now. Pick one with `artex-cli profiles use NAME`.", file=sys.stderr)
        return None
    raise UsageError(f"unknown operation {op}")  # pragma: no cover - argparse rejects it first


def ask(question: str, default: str = "") -> str:
    """Ask on the terminal; an empty answer takes the default."""
    try:
        answer = input(f"{question} [{default}]: " if default else f"{question}: ").strip()
    except EOFError:
        raise UsageError(
            "setup needs a terminal to ask its questions; "
            "in a script use `artex-cli --profile NAME --url URL login --password-stdin`"
        ) from None
    return answer or default


def ask_yes(question: str, default: bool) -> bool:
    answer = ask(f"{question} ({'Y/n' if default else 'y/N'})").lower()
    return default if not answer else answer in ("y", "yes")


def setup_profile(args: argparse.Namespace, config: dict[str, Any]) -> str:
    """Ask for one profile, check it against the server and save it. Returns its name."""
    existing = config["profiles"]
    suggestion = args.name or args.profile or (profiles.DEFAULT_PROFILE if not existing else "")
    while True:
        try:
            name = profiles.check_name(ask("Profile name", suggestion))
            break
        except profiles.ProfileError as exc:
            print(f"  {exc}", file=sys.stderr)
    saved = existing.get(name, {})
    if saved:
        print(f"  Profile {name!r} exists; press Enter to keep a value.", file=sys.stderr)

    url = ask("Server address", args.url or saved.get("url") or DEFAULT_URL)
    values: dict[str, Any] = {"url": url, **tls_options(args)}
    insecure = bool(args.insecure or (saved.get("insecure") and not args.ca_bundle))
    if url.lower().startswith("https://") and not args.insecure and not args.ca_bundle:
        insecure = not ask_yes("Verify the server's TLS certificate?", not saved.get("insecure"))
        values["insecure"] = True if insecure else None
    ca_bundle = None if insecure else args.ca_bundle or saved.get("ca_bundle")

    try:
        client = ArtexClient(
            url, timeout=args.timeout, verify=False if insecure else ca_bundle or True, flavor=args.flavor
        )
    except OSError as exc:
        raise UsageError(f"cannot read {ca_bundle}: {exc.strerror or exc}") from exc
    values["url"] = client.base_url
    values["flavor"] = None  # forget what was remembered about another server
    reachable = True
    try:
        health = client.health()
        build = health.get("build") if isinstance(health, dict) else None
        version = build.get("version") if isinstance(build, dict) else None
        kind = "ARTEX"
        with contextlib.suppress(ArtexError):  # reachable is enough; the flavor is asked again when needed
            values["flavor"] = client.flavor
            kind = FLAVOR_NAMES[client.flavor]
        print(f"  Reached {kind}{f' {version}' if version else ''} at {client.base_url}.", file=sys.stderr)
    except ArtexError as exc:
        reachable = False
        print(f"  Could not reach {client.base_url}: {exc}", file=sys.stderr)
        if not ask_yes("Save the profile anyway?", False):
            raise UsageError("setup stopped; nothing was saved") from None

    username = ask("Username", saved.get("username") or DEFAULT_USERNAME)
    values["username"] = username
    while reachable:
        password = os.environ.get("ARTEX_PASSWORD") or getpass.getpass(
            "Password (leave empty to log in later): "
        )
        if not password:
            break
        try:
            client.login(username, password)
            values["token"] = client.token
            print(f"  Logged in as {username}.", file=sys.stderr)
            break
        except APIError as exc:
            print(f"  Login failed: error {exc.status}: {exc.message}", file=sys.stderr)
            if os.environ.get("ARTEX_PASSWORD") or not ask_yes("Try again?", True):
                break
    if "token" not in values and saved.get("url", "").rstrip("/") != values["url"].rstrip("/"):
        values["token"] = None  # a token saved for another address must not follow the profile

    profiles.set_profile(config, name, values)
    if config["active"] != name and ask_yes(
        f"Make {name!r} the active profile? (now: {config['active']})", False
    ):
        config["active"] = name
    save_config(config)
    state = "logged in" if config["profiles"][name].get("token") else "not logged in"
    print(f"  Saved profile {name!r} ({state}).", file=sys.stderr)
    return name


def cmd_setup(args: argparse.Namespace) -> Any:
    config = load_config()
    if config["profiles"]:
        print("Profiles so far:", file=sys.stderr)
        for name in sorted(config["profiles"]):
            row = profiles.describe(config, name)
            mark = "*" if row["active"] else " "
            print(f"  {mark} {name}  {row['url']}", file=sys.stderr)
    else:
        print("No profiles yet. A profile is one ARTEX instance and your login to it.", file=sys.stderr)
    while True:
        setup_profile(args, config)
        args.name = args.url = None  # the options describe the first profile only
        if not ask_yes("Add another profile?", False):
            break
    print(
        f"Done. Active profile: {config['active']}. "
        "See `artex-cli profiles list`; switch with `artex-cli profiles use NAME`.",
        file=sys.stderr,
    )
    return None


# --------------------------------------------------------------------- sync


def cmd_sync(args: argparse.Namespace) -> Any:
    config = load_config()
    kinds = sync.select_kinds(_split(args.only), _split(args.skip), secrets=args.all)
    if not kinds:
        raise UsageError("nothing to sync: --skip removed every kind")
    source_name = args.source or selected_profile(args, config)
    targets = list(dict.fromkeys(args.to))
    if source_name in targets:
        raise UsageError(f"profile {source_name!r} is both the source and a target")

    def connect(name: str, *, overrides: bool) -> ArtexClient:
        client = profile_client(args, profiles.get_profile(config, name), overrides=overrides)
        if not client.token:
            raise UsageError(f"profile {name!r} has no saved session; run `artex-cli --profile {name} login`")
        return client

    # Only the profile in use takes --url and --token; a named source is used as saved.
    source = connect(source_name, overrides=not args.source)
    plans: list[tuple[str, ArtexClient, list[sync.Change]]] = []
    for name in targets:
        target = connect(name, overrides=False)
        if target.base_url.rstrip("/") == source.base_url.rstrip("/"):
            raise UsageError(f"profiles {source_name!r} and {name!r} are the same server ({target.base_url})")
        plans.append((name, target, sync.plan(source, target, kinds, prune=args.prune)))

    secret_kinds = [kind.name for kind in kinds if kind.secrets]
    if secret_kinds:
        print(
            f"WARNING: {', '.join(secret_kinds)} hold secrets, and the API never returns a stored secret.\n"
            "  They are copied WITHOUT their secrets: API keys, tokens, env values, header values,\n"
            "  proxies and webhook addresses. A new entry will not work until you enter its secret\n"
            "  on the target. A secret the target already has is kept as it is.",
            file=sys.stderr,
        )
    for name, target, changes in plans:
        print(f"{source_name} ({source.base_url}) -> {name} ({target.base_url})", file=sys.stderr)
        for change in changes:
            print(f"  {change.describe()}", file=sys.stderr)
        if not changes:
            print("  already in sync", file=sys.stderr)

    pending = any(c.action != "skip" for _, _, changes in plans for c in changes)
    applied = False
    if pending and not args.dry_run:
        if not args.yes:
            if not sys.stdin.isatty():
                raise UsageError("refusing to change the targets without confirmation; pass --yes")
            if input("Apply these changes? [y/N] ").strip().lower() not in ("y", "yes"):
                raise UsageError("aborted")
        failed = 0
        for name, target, changes in plans:
            for change in sync.apply(target, changes):
                failed += 1
                print(f"artex-cli: {name}: {change.describe()}", file=sys.stderr)
        applied = True
        args.sync_failed = failed
    if args.output == "table":
        return None  # the plan above is the readable form
    return {
        "source": source_name,
        "applied": applied,
        "targets": [
            {"profile": name, "url": target.base_url, "changes": [c.as_dict() for c in changes]}
            for name, target, changes in plans
        ],
    }


def _split(values: Sequence[str] | None) -> list[str]:
    """``--only a,b --only c`` as one list."""
    return [part.strip() for value in values or () for part in value.split(",") if part.strip()]


def cmd_status(client: ArtexClient, args: argparse.Namespace) -> Any:
    info: dict[str, Any] = {"url": client.base_url, "health": client.health(), "auth": client.auth_status()}
    info["flavor"] = client.flavor
    info["authenticated"] = False
    if client.token:
        try:
            info["user"] = client.me()
            info["authenticated"] = True
        except APIError:
            pass
    return info


def cmd_resources(client: ArtexClient, args: argparse.Namespace) -> Any:
    rows = [
        {
            "name": spec.name,
            "parent": spec.parent or "",
            "operations": ",".join(spec.operations),
            "actions": ",".join(spec.actions),
            "only": spec.only or "",
            "description": spec.help,
        }
        for spec in SPECS.values()
    ]
    if args.output == "table":
        width = max(len(r["name"]) for r in rows)
        for row in rows:
            print(f"{row['name'].ljust(width)}  {row['operations']:<29}  {row['description']}")
        return None
    return rows


def cmd_api(client: ArtexClient, args: argparse.Namespace) -> Any:
    response = client.request(
        args.method,
        args.path,
        params=parse_pairs(args.param, typed=False),
        json=body_from(args) or None,
        raw=True,
    )
    if args.output_file:
        try:
            Path(args.output_file).write_bytes(response.content)
        except OSError as exc:
            raise UsageError(f"cannot write {args.output_file}: {exc.strerror or exc}") from exc
        print(f"Wrote {len(response.content)} bytes to {args.output_file}", file=sys.stderr)
        return None
    return client._decode(response)


def confirm(question: str, args: argparse.Namespace) -> None:
    if args.yes:
        return
    if not sys.stdin.isatty():
        raise UsageError("refusing to delete without confirmation; pass --yes")
    if input(f"{question} [y/N] ").strip().lower() not in ("y", "yes"):
        raise UsageError("aborted")


def cmd_resource(client: ArtexClient, args: argparse.Namespace) -> Any:
    spec: ResourceSpec = SPECS[args.resource]
    parent = getattr(args, "parent", None)
    collection = client.collection(spec.name, parent)
    op = args.operation

    if op == "list":
        return collection.list(**parse_pairs(args.param, typed=False))
    if op == "get":
        return collection.get(args.id, **parse_pairs(args.param, typed=False))
    if op == "create":
        body = body_from(args)
        if isinstance(collection, Assets):
            return collection.create(body, task_id=args.task_id)
        if not isinstance(body, dict):
            raise UsageError("--data must be a JSON object")
        return collection.create(body)
    if op == "update":
        body = body_from(args)
        if not isinstance(body, dict) or not body:
            raise UsageError("nothing to update; pass --set key=value or --data")
        return collection.update(args.id, body, merge=False if args.no_merge else None)
    if op == "delete":
        confirm(f"Delete {spec.name} {', '.join(args.id)}?", args)
        if isinstance(collection, Assets):
            return collection.delete(list(args.id))
        options = body_from(args)
        if not isinstance(options, dict):
            raise UsageError("--data must be a JSON object")
        results = [collection.delete(item, options) for item in args.id]
        return results[0] if len(results) == 1 else results
    if op == "action":
        action = spec.actions[args.name]
        if action.needs_id and args.id is None:
            raise UsageError(f"action {args.name} needs an id")
        body = body_from(args)
        if not isinstance(body, dict):
            raise UsageError("--data must be a JSON object")
        return collection.action(args.name, args.id if action.needs_id else None, body)
    raise UsageError(f"unknown operation {op}")  # pragma: no cover - argparse rejects it first


# ------------------------------------------------------------------- parser


def _output_options() -> argparse.ArgumentParser:
    """``--output`` again on every command, so it also works after the command name."""
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument(
        "-o", "--output", choices=("json", "table"), default=argparse.SUPPRESS, help="output format"
    )
    return parent


def _add_body_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-d", "--data", metavar="JSON", help="request body: inline JSON, @file, or - for stdin"
    )
    parser.add_argument(
        "-s",
        "--set",
        action="append",
        metavar="KEY=VALUE",
        help="set one body field; the value is read as JSON when it parses (true, 5, [1,2]), else as text",
    )


def _add_param_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-p", "--param", action="append", metavar="KEY=VALUE", help="query parameter")


def _add_resource_parser(sub: argparse._SubParsersAction, spec: ResourceSpec) -> None:
    text = spec.help + (f" ({FLAVOR_NAMES[spec.only]} only)" if spec.only else "")
    parser = sub.add_parser(spec.name, help=text, description=text)
    parser.set_defaults(func=cmd_resource, resource=spec.name)
    ops = parser.add_subparsers(dest="operation", required=True, metavar="OPERATION")

    def add(name: str, help: str) -> argparse.ArgumentParser:
        op = ops.add_parser(name, help=help, description=help, parents=[_output_options()])
        if spec.parent:
            # Only the collection path needs the parent; a trigger is updated by its own id.
            needed = name in ("list", "get", "create") or f"{{{spec.parent}}}" in (
                spec.item_path or spec.path
            )
            op.add_argument(
                f"--{spec.parent}",
                dest="parent",
                required=needed,
                metavar="ID",
                help=f"id of the {spec.parent} this belongs to",
            )
        return op

    op = add("list", f"List {spec.name}")
    _add_param_option(op)
    if spec.get:
        op = add("get", "Show one entry")
        op.add_argument("id")
        _add_param_option(op)
    if spec.create:
        op = add("create", "Create an entry")
        _add_body_options(op)
        if spec.name == "assets":
            op.add_argument("--task-id", help="attach the new assets to this task")
    if spec.update:
        op = add("update", "Change an entry")
        op.add_argument("id")
        _add_body_options(op)
        op.add_argument(
            "--no-merge",
            action="store_true",
            help="send only the given fields, even where the server replaces the whole entry",
        )
    if spec.delete:
        op = add("delete", "Delete one or more entries")
        op.add_argument("id", nargs="+")
        op.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")
        if spec.name != "assets":
            _add_body_options(op)
    if spec.actions:
        lines = "\n".join(
            f"  {name:<14} {action.help}" + (f" ({FLAVOR_NAMES[action.only]} only)" if action.only else "")
            for name, action in spec.actions.items()
        )
        op = ops.add_parser(
            "action",
            help="Run another operation: " + ", ".join(spec.actions),
            description=f"Actions of {spec.name}:\n{lines}",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            parents=[_output_options()],
        )
        if spec.parent:
            op.add_argument(f"--{spec.parent}", dest="parent", required=True, metavar="ID")
        op.add_argument("name", choices=sorted(spec.actions), metavar="NAME")
        op.add_argument("id", nargs="?")
        _add_body_options(op)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="artex-cli",
        description="Command line client for the ARTEX penetration testing platform.",
        epilog=(
            "Environment: ARTEX_PROFILE, ARTEX_URL, ARTEX_TOKEN, ARTEX_FLAVOR, ARTEX_PASSWORD, ARTEX_CONFIG."
        ),
    )
    parser.add_argument("--version", action="version", version=f"artex-cli {__version__}")
    parser.add_argument(
        "--profile", metavar="NAME", help="saved profile to use (default: ARTEX_PROFILE, then the active one)"
    )
    parser.add_argument("--url", help=f"server address (default: the profile's, then {DEFAULT_URL})")
    parser.add_argument("--token", help="session token (default: ARTEX_TOKEN, then the profile's)")
    parser.add_argument("--timeout", type=float, default=30.0, help="seconds to wait for a response")
    parser.add_argument(
        "--flavor",
        choices=FLAVORS,
        help="which ARTEX the server is (default: ARTEX_FLAVOR, then the profile's, then ask the server)",
    )
    parser.add_argument("--insecure", action="store_true", help="do not verify the TLS certificate")
    parser.add_argument("--ca-bundle", metavar="FILE", help="CA bundle to verify the server with")
    parser.add_argument("-o", "--output", choices=("json", "table"), default="json", help="output format")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p = sub.add_parser("login", help="Log in and save the session", parents=[_output_options()])
    p.add_argument("-u", "--username", help=f"default: the profile's, then {DEFAULT_USERNAME}")
    p.add_argument("--password-stdin", action="store_true", help="read the password from stdin")
    p.set_defaults(func=cmd_login, creates_profile=True)

    p = sub.add_parser(
        "logout", help="End the session and forget the saved token", parents=[_output_options()]
    )
    p.set_defaults(func=cmd_logout)

    p = sub.add_parser(
        "init", help="Set the first admin password with the setup token", parents=[_output_options()]
    )
    p.add_argument("--setup-token", required=True, help="one-time token the server prints at startup")
    p.add_argument("--password-stdin", action="store_true", help="read the password from stdin")
    p.set_defaults(func=cmd_init, creates_profile=True)

    p = sub.add_parser(
        "setup",
        help="Set up a profile step by step: address, login, active profile",
        description="Ask for a profile's name, server address and login, check them against the "
        "server and save the profile. Run it again to add or change profiles.",
    )
    p.add_argument("--name", help="suggest this profile name")
    p.set_defaults(local=cmd_setup)

    p = sub.add_parser(
        "profiles",
        help="Show the saved profiles and choose the active one",
        description="A profile is one ARTEX instance: its address, your session and TLS options.",
    )
    ops = p.add_subparsers(dest="operation", required=True, metavar="OPERATION")
    op = ops.add_parser("list", help="List the profiles", parents=[_output_options()])
    op = ops.add_parser(
        "show", help="Show one profile (default: the one in use)", parents=[_output_options()]
    )
    op.add_argument("name", nargs="?")
    op = ops.add_parser("use", help="Make a profile the active one")
    op.add_argument("name")
    op = ops.add_parser("remove", help="Forget a profile and its saved session")
    op.add_argument("name")
    op.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")
    p.set_defaults(local=cmd_profiles)

    kinds = "\n".join(
        f"  {kind.name + ('*' if kind.secrets else ''):<22} {kind.help}" for kind in sync.KINDS.values()
    )
    kinds += "\n\n  * holds secrets the API never returns: synced only with --all or --only,\n"
    kinds += "    and then without them. A new entry needs its secret entered on the target."
    p = sub.add_parser(
        "sync",
        help="Copy settings from one profile's instance to others",
        description="Make the configuration of the target instances match the source.\n"
        "Shows the changes and asks before making them.\n\nKinds:\n" + kinds,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[_output_options()],
    )
    p.add_argument("--from", dest="source", metavar="PROFILE", help="source (default: the profile in use)")
    p.add_argument("--to", action="append", required=True, metavar="PROFILE", help="target; repeat for more")
    p.add_argument("--only", action="append", metavar="KINDS", help="sync only these kinds (comma separated)")
    p.add_argument("--skip", action="append", metavar="KINDS", help="leave these kinds out")
    p.add_argument(
        "--all",
        action="store_true",
        help="also sync the kinds that hold secrets (marked *), WITHOUT the secrets themselves",
    )
    p.add_argument("--prune", action="store_true", help="also delete entries that exist only on the target")
    p.add_argument("-n", "--dry-run", action="store_true", help="show the changes and make none")
    p.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")
    p.set_defaults(local=cmd_sync)

    p = sub.add_parser(
        "status", help="Show server health and whether you are logged in", parents=[_output_options()]
    )
    p.set_defaults(func=cmd_status)

    p = sub.add_parser(
        "resources", help="List the resources and what each supports", parents=[_output_options()]
    )
    p.set_defaults(func=cmd_resources)

    p = sub.add_parser(
        "api", help="Call any API route: artex-cli api GET /stats", parents=[_output_options()]
    )
    p.add_argument("method", type=str.upper, choices=("GET", "POST", "PUT", "PATCH", "DELETE"))
    p.add_argument("path", help="path under /api, for example /tasks/3/outcome")
    _add_param_option(p)
    _add_body_options(p)
    p.add_argument("--output-file", metavar="FILE", help="write the response body to a file")
    p.set_defaults(func=cmd_api)

    for spec in SPECS.values():
        _add_resource_parser(sub, spec)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if hasattr(args, "local"):
            # Commands about the profiles themselves; they pick their own servers.
            emit(args.local(args), args)
            if getattr(args, "sync_failed", 0):
                return EXIT_API
        else:
            client = make_client(args, load_config())
            emit(args.func(client, args), args)
    except UsageError as exc:
        print(f"artex-cli: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except ArtexConnectionError as exc:
        print(f"artex-cli: cannot reach the server: {exc}", file=sys.stderr)
        return EXIT_CONNECTION
    except APIError as exc:
        hint = " (run `artex-cli login`)" if exc.status == 401 and args.command != "login" else ""
        print(f"artex-cli: error {exc.status}: {exc.message}{hint}", file=sys.stderr)
        return EXIT_API
    except (ArtexError, ValueError) as exc:
        print(f"artex-cli: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
