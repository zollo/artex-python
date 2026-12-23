"""HTTP client for the ARTEX API.

ARTEX serves a JSON API under ``/api``. A session is a bearer token that
``POST /api/auth/login`` returns; the server never reads it from a cookie or
a URL. :class:`ArtexClient` holds the token, sends requests and exposes one
attribute per resource (``client.tasks``, ``client.findings`` ...), each with
``list`` / ``get`` / ``create`` / ``update`` / ``delete``.
"""

from __future__ import annotations

import json as jsonlib
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from email.message import Message
from pathlib import Path
from typing import Any

from . import resources as res
from ._version import __version__
from .errors import (
    APIError,
    ArtexConnectionError,
    ArtexError,
    RateLimitError,
    UnsupportedOperationError,
    error_for_status,
)

DEFAULT_URL = "http://127.0.0.1:8787"
DEFAULT_TIMEOUT = 30.0


@dataclass(frozen=True, slots=True)
class Response:
    """A raw HTTP response, returned by ``request(..., raw=True)``."""

    status: int
    headers: Mapping[str, str]
    content: bytes

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return jsonlib.loads(self.content) if self.content else None

    @property
    def filename(self) -> str | None:
        """The file name from ``Content-Disposition``, for downloads and exports."""
        disposition = self.headers.get("Content-Disposition")
        if not disposition:
            return None
        msg = Message()
        msg["Content-Disposition"] = disposition
        return msg.get_filename()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects, so the bearer token is never replayed to another URL."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


def _encode_params(params: Mapping[str, Any] | None) -> str:
    """Encode query parameters. ``None`` is dropped, booleans become true/false."""
    if not params:
        return ""
    pairs: list[tuple[str, str]] = []
    for key, value in params.items():
        values = value if isinstance(value, (list, tuple, set, frozenset)) else [value]
        for item in values:
            if item is None:
                continue
            if isinstance(item, bool):
                item = "true" if item else "false"
            pairs.append((key, str(item)))
    return urllib.parse.urlencode(pairs)


def _ssl_context(verify: bool | str | os.PathLike[str] | ssl.SSLContext) -> ssl.SSLContext:
    if isinstance(verify, ssl.SSLContext):
        return verify
    if verify is False:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    if verify is True:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=os.fspath(verify))


def _multipart(files: Iterable[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    """Encode ``(field, filename, content)`` parts as multipart/form-data."""
    boundary = f"artex-{uuid.uuid4().hex}"
    out = bytearray()
    for field, filename, content in files:
        safe = filename.replace("\\", "\\\\").replace('"', '\\"').replace("\r", " ").replace("\n", " ")
        out += f"--{boundary}\r\n".encode()
        out += f'Content-Disposition: form-data; name="{field}"; filename="{safe}"\r\n'.encode()
        out += b"Content-Type: application/octet-stream\r\n\r\n"
        out += content
        out += b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


class ArtexClient:
    """Client for one ARTEX server.

    Args:
        base_url: Address of the ARTEX panel, for example ``http://127.0.0.1:8787``.
            A trailing ``/api`` is accepted and ignored.
        token: A session token from an earlier login. Leave it out and call
            :meth:`login` to get one.
        timeout: Seconds to wait for a response.
        verify: ``True`` to verify TLS certificates with the system store,
            ``False`` to skip verification, a path to a CA bundle, or an
            ``ssl.SSLContext``.
        trust_env: Honour ``HTTP_PROXY`` / ``HTTPS_PROXY`` / ``NO_PROXY``.
        flavor: ``"official"`` for upstream ARTEX or ``"artex070"`` for the
            ARTEX070 distribution. Leave it out and the client asks the server
            the first time the answer matters; see :attr:`flavor`.

    Example::

        client = ArtexClient("http://127.0.0.1:8787")
        client.login("ARTEX", "password")
        for task in client.tasks.list():
            print(task["id"], task["name"])
    """

    def __init__(
        self,
        base_url: str = DEFAULT_URL,
        *,
        token: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        verify: bool | str | os.PathLike[str] | ssl.SSLContext = True,
        trust_env: bool = True,
        user_agent: str | None = None,
        flavor: str | None = None,
    ) -> None:
        base = base_url.strip().rstrip("/")
        if base.endswith("/api"):
            base = base[: -len("/api")]
        parsed = urllib.parse.urlsplit(base)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(f"base_url must be an http(s) URL, got {base_url!r}")
        if flavor is not None and flavor not in res.FLAVORS:
            raise ValueError(f"flavor must be one of {', '.join(res.FLAVORS)}, got {flavor!r}")
        self.base_url = base
        self.token = token
        self._flavor = flavor
        self.timeout = timeout
        self.user_agent = user_agent or f"artex-client/{__version__}"

        handlers: list[urllib.request.BaseHandler] = [
            _NoRedirect(),
            urllib.request.HTTPSHandler(context=_ssl_context(verify)),
        ]
        if not trust_env:
            handlers.append(urllib.request.ProxyHandler({}))
        self._opener = urllib.request.build_opener(*handlers)

        # ---- resources: every attribute offers list/get/create/update/delete ----
        self.tasks = res.Tasks(self, res.SPECS["tasks"])
        self.task_categories = res.Collection(self, res.SPECS["task-categories"])
        self.task_templates = res.Collection(self, res.SPECS["task-templates"])
        self.task_archives = res.TaskArchives(self, res.SPECS["task-archives"])
        self.assets = res.Assets(self, res.SPECS["assets"])
        self.companies = res.Companies(self, res.SPECS["companies"])
        self.findings = res.Findings(self, res.SPECS["findings"])
        self.conversations = res.Conversations(self, res.SPECS["conversations"])
        self.agents = res.Agents(self, res.SPECS["agents"])
        self.llm_profiles = res.LLMProfiles(self, res.SPECS["llm-profiles"])
        self.mcp_servers = res.MCPServers(self, res.SPECS["mcp-servers"])
        self.skills = res.Skills(self, res.SPECS["skills"])
        self.custom_tools = res.Collection(self, res.SPECS["custom-tools"])
        self.notify_channels = res.Collection(self, res.SPECS["notify-channels"])
        self.proxy_pool = res.Collection(self, res.SPECS["proxy-pool"])
        self.intercept_rules = res.Collection(self, res.SPECS["intercept-rules"])
        self.asset_intercept_rules = res.Collection(self, res.SPECS["asset-intercept-rules"])
        self.traffic_hooks = res.Collection(self, res.SPECS["traffic-hooks"])
        self.rewrite_rules = res.Collection(self, res.SPECS["rewrite-rules"])
        # ---- ARTEX070 only; each raises UnsupportedOperationError on official ARTEX ----
        self.retests = res.Retests(self, res.SPECS["retests"])
        self.retest_batches = res.Collection(self, res.SPECS["retest-batches"])
        self.wafir = res.Collection(self, res.SPECS["wafir"])
        self.clusters = res.Collection(self, res.SPECS["clusters"])
        self.attack_paths = res.Collection(self, res.SPECS["attack-paths"])
        self.users = res.Users(self, res.SPECS["users"])
        self.backups = res.Backups(self)
        self.sso = res.SSO(self)
        self.settings = res.Settings(self)
        self.workspace = res.Workspace(self)

    @classmethod
    def from_env(cls, **kwargs: Any) -> ArtexClient:
        """Build a client from ``ARTEX_URL``, ``ARTEX_TOKEN`` and ``ARTEX_FLAVOR``."""
        kwargs.setdefault("base_url", os.environ.get("ARTEX_URL") or DEFAULT_URL)
        kwargs.setdefault("token", os.environ.get("ARTEX_TOKEN") or None)
        kwargs.setdefault("flavor", os.environ.get("ARTEX_FLAVOR") or None)
        return cls(**kwargs)

    def __repr__(self) -> str:
        state = "authenticated" if self.token else "anonymous"
        return f"<ArtexClient {self.base_url} {state}>"

    def collection(self, name: str, parent: Any = None) -> res.Collection:
        """Return a resource by its registry name, such as ``"task-goals"``.

        ``parent`` is the id of the owning task or agent for a nested resource.
        """
        spec = res.SPECS.get(name)
        if spec is None:
            raise KeyError(f"unknown resource {name!r}; known: {', '.join(sorted(res.SPECS))}")
        top = getattr(self, name.replace("-", "_"), None)
        if isinstance(top, res.Collection) and parent is None:
            return top
        return res.Collection(self, spec, parent)

    # ------------------------------------------------------------------ HTTP

    def _url(self, path: str, params: Mapping[str, Any] | None = None) -> str:
        if not path.startswith("/"):
            path = "/" + path
        if not (path == "/api" or path.startswith("/api/")):
            path = "/api" + path
        query = _encode_params(params)
        if query:
            path += ("&" if "?" in path else "?") + query
        return self.base_url + path

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        data: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        raw: bool = False,
        timeout: float | None = None,
    ) -> Any:
        """Send one request and return the decoded response.

        ``path`` is relative to ``/api`` (``/tasks``); a leading ``/api`` is
        accepted too. A JSON response is returned decoded, an empty one as
        ``None``, text as ``str`` and anything else as ``bytes``. With
        ``raw=True`` the :class:`Response` itself is returned.

        Raises:
            APIError: The server answered with a non-2xx status (a subclass
                per status: ``NotFoundError``, ``AuthenticationError`` ...).
            ArtexConnectionError: The server could not be reached.
        """
        method = method.upper()
        url = self._url(path, params)
        body = data
        send_headers = {"Accept": "application/json", "User-Agent": self.user_agent}
        if json is not None:
            if data is not None:
                raise ValueError("pass json or data, not both")
            body = jsonlib.dumps(json).encode()
            send_headers["Content-Type"] = "application/json"
        if self.token:
            send_headers["Authorization"] = f"Bearer {self.token}"
        if headers:
            send_headers.update(headers)

        req = urllib.request.Request(url, data=body, method=method, headers=send_headers)
        try:
            with self._opener.open(req, timeout=self.timeout if timeout is None else timeout) as resp:
                response = Response(resp.status, dict(resp.headers.items()), resp.read())
        except urllib.error.HTTPError as exc:
            with exc:
                response = Response(exc.code, dict(exc.headers.items()), exc.read())
        except (urllib.error.URLError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise ArtexConnectionError(f"{method} {url}: {reason}") from exc

        if not 200 <= response.status < 300:
            raise self._error(method, path, response)
        return response if raw else self._decode(response)

    @staticmethod
    def _decode(response: Response) -> Any:
        if not response.content:
            return None
        ctype = response.headers.get("Content-Type", "").lower()
        if "json" in ctype:
            return jsonlib.loads(response.content)
        if ctype.startswith("text/"):
            return response.text
        return response.content

    @staticmethod
    def _error(method: str, path: str, response: Response) -> APIError:
        body: Any = None
        message = ""
        try:
            body = jsonlib.loads(response.content) if response.content else None
        except ValueError:
            body = response.text
        if isinstance(body, dict) and isinstance(body.get("error"), str):
            message = body["error"].strip()
        elif isinstance(body, str):
            message = body.strip()[:500]
        if 300 <= response.status < 400:
            target = response.headers.get("Location", "")
            message = message or f"unexpected redirect to {target!r}; check base_url"
        message = message or f"{method} {path} failed"
        cls = error_for_status(response.status)
        kwargs: dict[str, Any] = {"method": method, "path": path, "body": body}
        if cls is RateLimitError:
            retry = response.headers.get("Retry-After", "")
            try:
                kwargs["retry_after"] = float(retry)
            except ValueError:
                kwargs["retry_after"] = None
        return cls(response.status, message, **kwargs)

    def get(self, path: str, /, **params: Any) -> Any:
        """``GET`` with keyword arguments as query parameters."""
        return self.request("GET", path, params=params)

    def post(self, path: str, json: Any = None, **kwargs: Any) -> Any:
        return self.request("POST", path, json=json, **kwargs)

    def put(self, path: str, json: Any = None, **kwargs: Any) -> Any:
        return self.request("PUT", path, json=json, **kwargs)

    def patch(self, path: str, json: Any = None, **kwargs: Any) -> Any:
        return self.request("PATCH", path, json=json, **kwargs)

    def delete(self, path: str, json: Any = None, **kwargs: Any) -> Any:
        return self.request("DELETE", path, json=json, **kwargs)

    def upload(
        self,
        path: str,
        files: Iterable[str | os.PathLike[str] | tuple[str, bytes]],
        *,
        field: str = "file",
        params: Mapping[str, Any] | None = None,
    ) -> Any:
        """``POST`` files as multipart/form-data.

        Each entry of ``files`` is a path on disk or a ``(filename, content)`` pair.
        """
        parts: list[tuple[str, str, bytes]] = []
        for entry in files:
            if isinstance(entry, tuple):
                name, content = entry
            else:
                file_path = Path(entry)
                name, content = file_path.name, file_path.read_bytes()
            parts.append((field, name, content))
        if not parts:
            raise ValueError("no files to upload")
        body, content_type = _multipart(parts)
        return self.request("POST", path, params=params, data=body, headers={"Content-Type": content_type})

    # ------------------------------------------------------------------ auth

    def auth_status(self) -> dict[str, Any]:
        """Whether the admin password is set: ``{"initialized": bool}``.

        ARTEX070 adds ``sso_enabled`` and ``sso_enforced``.
        """
        return self.request("GET", "/auth/status")

    def login(self, username: str, password: str) -> str:
        """Log in, keep the session token on the client and return it."""
        result = self.request("POST", "/auth/login", json={"username": username, "password": password})
        return self._store_token(result)

    def init_password(self, password: str, setup_token: str) -> str | None:
        """Set the first admin password with the one-time setup token.

        The server prints the setup token at startup while no password is set.
        Returns the session token when the server issues one.
        """
        result = self.request("POST", "/auth/init", json={"password": password, "setup_token": setup_token})
        if isinstance(result, dict) and result.get("token"):
            return self._store_token(result)
        return None

    def change_password(self, old_password: str, new_password: str) -> Any:
        """Change the password. Existing sessions end, so log in again afterwards."""
        return self.request(
            "POST",
            "/auth/change-password",
            json={"old_password": old_password, "new_password": new_password},
        )

    def logout(self) -> None:
        """Revoke the session on the server and drop the token."""
        try:
            if self.token:
                self.request("POST", "/auth/logout")
        finally:
            self.token = None

    def _store_token(self, result: Any) -> str:
        token = result.get("token") if isinstance(result, dict) else None
        if not token:
            raise ArtexError("the server did not return a session token")
        self.token = token
        return token

    # ------------------------------------------------------------ server info

    @property
    def flavor(self) -> str:
        """Which ARTEX this server is: ``"official"`` or ``"artex070"``.

        The value given to the constructor wins. Otherwise the client asks the
        server once (see :meth:`detect_flavor`) and remembers the answer.
        """
        if self._flavor is None:
            self._flavor = self.detect_flavor()
        return self._flavor

    @flavor.setter
    def flavor(self, value: str | None) -> None:
        if value is not None and value not in res.FLAVORS:
            raise ValueError(f"flavor must be one of {', '.join(res.FLAVORS)}, got {value!r}")
        self._flavor = value

    def detect_flavor(self) -> str:
        """Ask the server which ARTEX it is. Needs no login.

        ``GET /api/auth/status`` is public on both. Only ARTEX070 reports
        ``sso_enabled`` there, so that key tells the two apart.
        """
        status = self.auth_status()
        if isinstance(status, dict) and "sso_enabled" in status:
            return res.ARTEX070
        return res.OFFICIAL

    def me(self) -> dict[str, Any]:
        """The logged-in user.

        Official ARTEX answers with ``id``, ``username``, ``auth_method``,
        ``issued_at`` and ``expires_at``; ARTEX070 with ``id``, ``username``,
        ``display_name``, ``email`` and ``role``.
        """
        return self.request("GET", "/auth/me" if self.flavor == res.ARTEX070 else "/me")

    def health(self) -> dict[str, Any]:
        """Server version, build and isolation mode. Needs no login."""
        return self.request("GET", "/health")

    def ready(self) -> Any:
        """Readiness probe. Raises :class:`ServerError` while the server is not ready."""
        return self.request("GET", "/ready")

    def stats(self, task: str | int | None = None) -> dict[str, Any]:
        """Dashboard counters, for the active task or for ``task``."""
        return self.request("GET", "/stats", params={"task": task})

    def reporting_overview(self, days: int | None = None, bucket: str | None = None) -> dict[str, Any]:
        """Findings and retests over time, per ``day``, ``week`` or ``month`` (ARTEX070)."""
        self._artex070("reporting overview")
        return self.request("GET", "/reporting/overview", params={"days": days, "bucket": bucket})

    def token_rate(self) -> dict[str, Any]:
        """The live LLM token burn rate (ARTEX070)."""
        self._artex070("token rate")
        return self.request("GET", "/tokens/rate")

    def _artex070(self, what: str) -> None:
        if self.flavor != res.ARTEX070:
            raise UnsupportedOperationError(
                f"{what} is only available on {res.FLAVOR_NAMES[res.ARTEX070]}; "
                f"this server is {res.FLAVOR_NAMES[self.flavor]}"
            )

    def set_active_task(self, task_id: str | int) -> Any:
        """Make ``task_id`` the active task."""
        return self.request("POST", "/active", json={"id": str(task_id)})
