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
import stat
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ._version import __version__
from .client import DEFAULT_URL, ArtexClient, Response
from .errors import APIError, ArtexConnectionError, ArtexError
from .resources import SPECS, Assets, ResourceSpec

DEFAULT_USERNAME = "ARTEX"
EXIT_API, EXIT_USAGE, EXIT_CONNECTION = 1, 2, 3


class UsageError(ArtexError):
    """The command line was valid for argparse but cannot be carried out."""


# ------------------------------------------------------------------ config


def config_path() -> Path:
    """Where ``login`` keeps the server address and session token."""
    override = os.environ.get("ARTEX_CONFIG")
    if override:
        return Path(override)
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "artex" / "config.json"


def load_config() -> dict[str, Any]:
    try:
        data = json.loads(config_path().read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_config(config: dict[str, Any]) -> None:
    """Write the config readable by its owner only: it holds a session token."""
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w") as handle:
        json.dump(config, handle, indent=2)
        handle.write("\n")
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)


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


def make_client(args: argparse.Namespace, config: dict[str, Any]) -> ArtexClient:
    url = args.url or os.environ.get("ARTEX_URL") or config.get("url") or DEFAULT_URL
    token = args.token or os.environ.get("ARTEX_TOKEN")
    if not token and config.get("token") and url.rstrip("/") == str(config.get("url", "")).rstrip("/"):
        # A saved token belongs to the server it was issued by; never send it elsewhere.
        token = config["token"]
    verify: bool | str = True
    if args.insecure:
        verify = False
    elif args.ca_bundle:
        verify = args.ca_bundle
    try:
        return ArtexClient(url, token=token, timeout=args.timeout, verify=verify)
    except OSError as exc:
        if not args.ca_bundle:
            raise
        raise UsageError(f"cannot read {args.ca_bundle}: {exc.strerror or exc}") from exc


def read_password(args: argparse.Namespace, prompt: str = "Password: ") -> str:
    if getattr(args, "password_stdin", False):
        return sys.stdin.readline().rstrip("\n")
    return os.environ.get("ARTEX_PASSWORD") or getpass.getpass(prompt)


def cmd_login(client: ArtexClient, args: argparse.Namespace) -> Any:
    client.login(args.username, read_password(args))
    save_config({"url": client.base_url, "token": client.token})
    print(
        f"Logged in to {client.base_url} as {args.username}. Session saved to {config_path()}.",
        file=sys.stderr,
    )
    return None


def cmd_logout(client: ArtexClient, args: argparse.Namespace) -> Any:
    # An expired session is already gone; drop the saved token either way.
    with contextlib.suppress(APIError):
        client.logout()
    config = load_config()
    if config.pop("token", None) is not None:
        save_config(config)
    print("Logged out.", file=sys.stderr)
    return None


def cmd_init(client: ArtexClient, args: argparse.Namespace) -> Any:
    token = client.init_password(read_password(args, "New password: "), args.setup_token)
    if token:
        save_config({"url": client.base_url, "token": token})
    print("Password set." + (" Session saved." if token else " Run `artex-cli login` next."), file=sys.stderr)
    return None


def cmd_status(client: ArtexClient, args: argparse.Namespace) -> Any:
    info: dict[str, Any] = {"url": client.base_url, "health": client.health(), "auth": client.auth_status()}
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
    parser = sub.add_parser(spec.name, help=spec.help, description=spec.help)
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
        lines = "\n".join(f"  {name:<14} {action.help}" for name, action in spec.actions.items())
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
        epilog="Environment: ARTEX_URL, ARTEX_TOKEN, ARTEX_PASSWORD, ARTEX_CONFIG.",
    )
    parser.add_argument("--version", action="version", version=f"artex-cli {__version__}")
    parser.add_argument("--url", help=f"server address (default: saved login, then {DEFAULT_URL})")
    parser.add_argument("--token", help="session token (default: ARTEX_TOKEN, then the saved login)")
    parser.add_argument("--timeout", type=float, default=30.0, help="seconds to wait for a response")
    parser.add_argument("--insecure", action="store_true", help="do not verify the TLS certificate")
    parser.add_argument("--ca-bundle", metavar="FILE", help="CA bundle to verify the server with")
    parser.add_argument("-o", "--output", choices=("json", "table"), default="json", help="output format")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p = sub.add_parser("login", help="Log in and save the session", parents=[_output_options()])
    p.add_argument("-u", "--username", default=DEFAULT_USERNAME)
    p.add_argument("--password-stdin", action="store_true", help="read the password from stdin")
    p.set_defaults(func=cmd_login)

    p = sub.add_parser(
        "logout", help="End the session and forget the saved token", parents=[_output_options()]
    )
    p.set_defaults(func=cmd_logout)

    p = sub.add_parser(
        "init", help="Set the first admin password with the setup token", parents=[_output_options()]
    )
    p.add_argument("--setup-token", required=True, help="one-time token the server prints at startup")
    p.add_argument("--password-stdin", action="store_true", help="read the password from stdin")
    p.set_defaults(func=cmd_init)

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
