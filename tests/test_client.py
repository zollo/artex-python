from __future__ import annotations

import socket

import pytest

from artex_client import (
    APIError,
    ArtexClient,
    ArtexConnectionError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    Response,
    ServerError,
    UnsupportedOperationError,
)


def test_base_url_is_normalised():
    assert ArtexClient("http://host:8787/").base_url == "http://host:8787"
    assert ArtexClient("https://host/api/").base_url == "https://host"
    assert ArtexClient("https://host/artex/api").base_url == "https://host/artex"


@pytest.mark.parametrize("bad", ["host:8787", "ftp://host", "", "http://"])
def test_base_url_must_be_http(bad):
    with pytest.raises(ValueError):
        ArtexClient(bad)


def test_paths_are_served_under_api(fake, client):
    fake.add("GET", "/tasks", {"tasks": []})
    client.request("GET", "/tasks")
    client.request("GET", "tasks")
    client.request("GET", "/api/tasks")
    assert [r.path for r in fake.requests] == ["/api/tasks"] * 3


def test_bearer_token_and_json_body_are_sent(fake, client):
    fake.add("POST", "/task-categories", {"id": 1})
    assert client.post("/task-categories", {"name": "web"}) == {"id": 1}
    sent = fake.last
    assert sent.headers["authorization"] == "Bearer tok"
    assert sent.headers["content-type"] == "application/json"
    assert sent.headers["user-agent"].startswith("artex-client/")
    assert sent.json == {"name": "web"}


def test_no_authorization_header_without_token(fake):
    fake.add("GET", "/health", {"ok": True})
    ArtexClient(fake.url, trust_env=False).health()
    assert "authorization" not in fake.last.headers


def test_query_parameters(fake, client):
    fake.add("GET", "/assets", {"assets": []})
    client.request(
        "GET", "/assets", params={"type": "ip", "limit": 5, "dsl": None, "flag": True, "ids": [1, 2]}
    )
    assert fake.last.query == {"type": ["ip"], "limit": ["5"], "flag": ["true"], "ids": ["1", "2"]}


def test_login_keeps_the_token(fake):
    fake.add("POST", "/auth/login", {"token": "jwt-1"})
    fake.add("GET", "/me", {"username": "ARTEX"})
    fake.add("GET", "/auth/status", {"initialized": True})
    client = ArtexClient(fake.url, trust_env=False)
    assert client.login("ARTEX", "pw") == "jwt-1"
    assert fake.last.json == {"username": "ARTEX", "password": "pw"}
    client.me()
    assert fake.last.path == "/api/me"
    assert fake.last.headers["authorization"] == "Bearer jwt-1"


def test_flavor_is_detected_once_from_auth_status(fake):
    fake.add("GET", "/auth/status", {"initialized": True, "sso_enabled": False, "sso_enforced": False})
    fake.add("GET", "/auth/me", {"username": "joe", "role": "operator"})
    client = ArtexClient(fake.url, token="t", trust_env=False)
    assert client.flavor == "artex070"
    assert client.me() == {"username": "joe", "role": "operator"}
    assert client.flavor == "artex070"
    assert len(fake.sent("GET", "/auth/status")) == 1


def test_a_given_flavor_is_not_asked_of_the_server(fake, monkeypatch):
    fake.add("GET", "/auth/me", {"username": "joe"})
    client = ArtexClient(fake.url, token="t", trust_env=False, flavor="artex070")
    client.me()
    assert [r.path for r in fake.requests] == ["/api/auth/me"]
    client.flavor = "official"
    assert client.flavor == "official"
    with pytest.raises(ValueError, match="flavor must be one of"):
        ArtexClient(fake.url, flavor="other")
    with pytest.raises(ValueError, match="flavor must be one of"):
        client.flavor = "other"
    monkeypatch.setenv("ARTEX_URL", fake.url)
    monkeypatch.setenv("ARTEX_FLAVOR", "artex070")
    assert ArtexClient.from_env(trust_env=False).flavor == "artex070"


def test_an_action_of_the_other_flavor_fails_before_any_request(fake):
    client = ArtexClient(fake.url, token="t", trust_env=False, flavor="artex070")
    with pytest.raises(UnsupportedOperationError, match="clear-timeout is only available on official ARTEX"):
        client.tasks.action("clear-timeout", 7)
    assert fake.requests == []


def test_logout_drops_the_token_even_when_the_server_refuses(fake, client):
    fake.add("POST", "/auth/logout", {"error": "Unauthorized"}, status=401)
    with pytest.raises(AuthenticationError):
        client.logout()
    assert client.token is None


def test_init_password(fake):
    fake.add("POST", "/auth/init", {"token": "jwt-2"})
    client = ArtexClient(fake.url, trust_env=False)
    assert client.init_password("a-long-password", "setup") == "jwt-2"
    assert fake.last.json == {"password": "a-long-password", "setup_token": "setup"}
    assert client.token == "jwt-2"


@pytest.mark.parametrize(
    ("status", "cls"),
    [
        (400, BadRequestError),
        (401, AuthenticationError),
        (403, ForbiddenError),
        (404, NotFoundError),
        (409, ConflictError),
        (422, APIError),
        (500, ServerError),
        (503, ServerError),
    ],
)
def test_error_statuses_map_to_exceptions(fake, client, status, cls):
    fake.add("GET", "/tasks/9", {"error": "task not found"}, status=status)
    with pytest.raises(cls) as caught:
        client.request("GET", "/tasks/9")
    err = caught.value
    assert type(err) is cls
    assert (err.status, err.message, err.method, err.path) == (status, "task not found", "GET", "/tasks/9")
    assert err.body == {"error": "task not found"}
    assert str(err) == f"{status} task not found"


def test_rate_limit_carries_retry_after(fake, client):
    fake.add(
        "POST", "/auth/login", {"error": "Too many login attempts"}, status=429, headers={"Retry-After": "7"}
    )
    with pytest.raises(RateLimitError) as caught:
        client.login("ARTEX", "x")
    assert caught.value.retry_after == 7.0


def test_error_without_json_body(fake, client):
    fake.add("GET", "/broken", "upstream exploded", status=502)
    with pytest.raises(ServerError) as caught:
        client.request("GET", "/broken")
    assert caught.value.message == "upstream exploded"


def test_redirects_are_refused(fake, client):
    fake.add("GET", "/tasks", None, status=302, headers={"Location": "http://elsewhere.invalid/api/tasks"})
    with pytest.raises(APIError) as caught:
        client.request("GET", "/tasks")
    assert caught.value.status == 302
    assert "redirect" in caught.value.message
    assert len(fake.requests) == 1


def test_connection_failure():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    client = ArtexClient(f"http://127.0.0.1:{port}", trust_env=False, timeout=2)
    with pytest.raises(ArtexConnectionError):
        client.health()


def test_empty_text_and_binary_responses(fake, client):
    fake.add("POST", "/x", None)
    fake.add("GET", "/text", "hello")
    fake.add("GET", "/bin", b"\x00\x01")
    assert client.post("/x") is None
    assert client.get("/text") == "hello"
    assert client.get("/bin") == b"\x00\x01"


def test_raw_response_and_filename(fake, client):
    fake.add(
        "GET", "/export", b"a,b\n", headers={"Content-Disposition": 'attachment; filename="findings.csv"'}
    )
    response = client.request("GET", "/export", raw=True)
    assert isinstance(response, Response)
    assert (response.status, response.content, response.filename, response.text) == (
        200,
        b"a,b\n",
        "findings.csv",
        "a,b\n",
    )


def test_upload_is_multipart(fake, client, tmp_path):
    fake.add("POST", "/workspace/upload", {"uploaded": 2})
    on_disk = tmp_path / "notes.txt"
    on_disk.write_text("from disk")
    assert client.upload(
        "/workspace/upload", [on_disk, ("raw.bin", b"\x00\xff")], params={"path": "dir"}
    ) == {"uploaded": 2}
    sent = fake.last
    assert sent.query == {"path": ["dir"]}
    ctype = sent.headers["content-type"]
    assert ctype.startswith("multipart/form-data; boundary=")
    boundary = ctype.split("boundary=")[1].encode()
    parts = sent.body.split(b"--" + boundary)
    assert len(parts) == 4 and parts[-1] == b"--\r\n"
    assert b'name="file"; filename="notes.txt"' in parts[1] and parts[1].endswith(b"from disk\r\n")
    assert b'filename="raw.bin"' in parts[2] and parts[2].endswith(b"\x00\xff\r\n")


def test_upload_needs_files(client):
    with pytest.raises(ValueError):
        client.upload("/workspace/upload", [])


def test_from_env(monkeypatch):
    monkeypatch.setenv("ARTEX_URL", "https://artex.example")
    monkeypatch.setenv("ARTEX_TOKEN", "env-token")
    client = ArtexClient.from_env()
    assert (client.base_url, client.token) == ("https://artex.example", "env-token")
