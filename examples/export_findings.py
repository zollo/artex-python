#!/usr/bin/env python3
"""Export ARTEX findings to a file with the artex_client library.

    export ARTEX_URL=https://artex.example
    export ARTEX_TOKEN=...            # or ARTEX_PASSWORD to log in

    python examples/export_findings.py                          # everything, as JSON
    python examples/export_findings.py --format csv --task 3
    python examples/export_findings.py --format md-zip --ids 17 18 --out reports/
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from artex_client import ArtexClient, ArtexError

EXTENSIONS = {"json": "json", "csv": "csv", "md-single": "md", "md-zip": "zip"}


def export_findings(
    client: ArtexClient,
    format: str = "json",
    *,
    ids: list[int] | None = None,
    out: str | Path = ".",
    **filters: object,
) -> Path:
    """Export findings and return the path of the file that was written.

    With ``ids`` only those findings are exported. Otherwise ``filters``
    (``task``, ``severity`` ...) narrow the export, and with neither it holds
    every finding.

    ``out`` is a file, or a directory to put the server's file name in. A path
    that ends in a slash is a directory and is created when it does not exist.
    """
    filters = {key: value for key, value in filters.items() if value is not None}
    if ids:
        response = client.findings.export(format, "selected", ids=ids)
    elif filters:
        response = client.findings.export(format, "filtered", **filters)
    else:
        response = client.findings.export(format, "all")

    is_directory = str(out).endswith(("/", os.sep)) or Path(out).is_dir()
    out = Path(out)
    if is_directory:
        # Keep only the last part of the server's name, so it cannot point outside ``out``.
        name = Path(response.filename or f"findings.{EXTENSIONS[format]}").name
        out = out / name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(response.content)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export ARTEX findings to a file.")
    parser.add_argument("--format", choices=sorted(EXTENSIONS), default="json")
    parser.add_argument("--task", help="only findings of this task")
    parser.add_argument("--company", help="only findings of this company")
    parser.add_argument("--severity", help="only findings of this severity")
    parser.add_argument("--ids", nargs="+", type=int, metavar="ID", help="only these findings")
    parser.add_argument("--out", default=".", help="file to write, or directory (end it with /)")
    args = parser.parse_args(argv)

    try:
        client = ArtexClient.from_env()
        if not client.token:
            client.login(os.environ.get("ARTEX_USERNAME", "ARTEX"), os.environ["ARTEX_PASSWORD"])
        path = export_findings(
            client,
            args.format,
            ids=args.ids,
            out=args.out,
            task=args.task,
            company=args.company,
            severity=args.severity,
        )
    except KeyError:
        print("set ARTEX_TOKEN, or ARTEX_PASSWORD to log in", file=sys.stderr)
        return 2
    except ArtexError as err:
        print(f"export failed: {err}", file=sys.stderr)
        return 1
    print(f"wrote {path} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
