#!/usr/bin/env python3
"""Export ARTEX findings with nothing but the Python standard library.

This script does not import artex_client. It shows the two HTTP calls behind
an export, for places where you cannot install the package:

    POST /api/auth/login                    -> {"token": "..."}
    GET  /api/exploration/findings/export   -> the file

    export ARTEX_URL=https://artex.example
    export ARTEX_PASSWORD=...               # or ARTEX_TOKEN to skip the login

    python examples/export_findings_raw.py csv findings.csv
    python examples/export_findings_raw.py csv high.csv task=3 severity=high
    python examples/export_findings_raw.py md-zip picked.zip ids=17,18
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

# The panel's address. A trailing "/" or "/api" is accepted, as the library accepts it.
BASE_URL = os.environ.get("ARTEX_URL", "http://127.0.0.1:8787").rstrip("/").removesuffix("/api")


def call(method: str, path: str, *, token: str | None = None, body: dict | None = None) -> bytes:
    """Send one request to the ARTEX API and return the response body."""
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE_URL + "/api" + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()
    except urllib.error.HTTPError as err:
        raise SystemExit(f"{method} {path}: {err.code} {err.read().decode(errors='replace')}") from err
    except OSError as err:  # URLError, and a timeout while the body is being read
        raise SystemExit(f"cannot reach {BASE_URL}: {getattr(err, 'reason', err)}") from err


def login() -> str:
    """Return a session token: ARTEX_TOKEN, or a new one from ARTEX_PASSWORD."""
    token = os.environ.get("ARTEX_TOKEN")
    if token:
        return token
    password = os.environ.get("ARTEX_PASSWORD")
    if not password:
        raise SystemExit("set ARTEX_TOKEN, or ARTEX_PASSWORD to log in")
    credentials = {"username": os.environ.get("ARTEX_USERNAME", "ARTEX"), "password": password}
    return json.loads(call("POST", "/auth/login", body=credentials))["token"]


def export_findings(token: str, format: str = "json", **filters: str) -> bytes:
    """Return the export as bytes.

    ``ids="17,18"`` exports those findings. Any other filter (``task="3"``,
    ``severity="high"``) narrows the export. With no filter it holds everything.
    """
    if "ids" in filters:
        scope = "selected"
    elif filters:
        scope = "filtered"
    else:
        scope = "all"
    query = urllib.parse.urlencode({"format": format, "scope": scope, **filters})
    return call("GET", f"/exploration/findings/export?{query}", token=token)


def main(argv: list[str]) -> int:
    if len(argv) < 2 or any("=" not in pair for pair in argv[2:]):
        print(f"usage: {sys.argv[0]} FORMAT OUTPUT_FILE [key=value ...]", file=sys.stderr)
        print("FORMAT is json, csv, md-single or md-zip", file=sys.stderr)
        return 2
    format, output = argv[0], argv[1]
    filters = dict(pair.split("=", 1) for pair in argv[2:])
    content = export_findings(login(), format, **filters)
    with open(output, "wb") as handle:
        handle.write(content)
    print(f"wrote {output} ({len(content)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
