from __future__ import annotations

import io
import json
import stat

import pytest

from artex_client import cli


def run(fake, *argv: str, token: str | None = "tok") -> int:
    base = ["--url", fake.url] + (["--token", token] if token else [])
    return cli.main([*base, *argv])


def test_login_saves_the_session_privately(fake, capsys, monkeypatch):
    fake.add("POST", "/auth/login", {"token": "jwt-1"})
    monkeypatch.setenv("ARTEX_PASSWORD", "pw")
    fake.add("GET", "/auth/status", {"initialized": True})
    assert run(fake, "login", token=None) == 0
    assert fake.sent("POST", "/auth/login")[-1].json == {"username": "ARTEX", "password": "pw"}
    path = cli.config_path()
    assert json.loads(path.read_text()) == {
        "version": 2,
        "active": "default",
        "profiles": {
            "default": {"url": fake.url, "token": "jwt-1", "username": "ARTEX", "flavor": "official"}
        },
    }
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert "jwt-1" not in capsys.readouterr().err


def test_login_reads_the_password_from_stdin(fake, monkeypatch):
    fake.add("POST", "/auth/login", {"token": "jwt-1"})
    monkeypatch.setattr("sys.stdin", io.StringIO("from-stdin\n"))
    assert run(fake, "login", "-u", "joe", "--password-stdin", token=None) == 0
    assert fake.sent("POST", "/auth/login")[-1].json == {"username": "joe", "password": "from-stdin"}


def test_saved_token_is_used_only_for_its_own_server(fake):
    fake.add("GET", "/tasks", {"tasks": []})
    cli.save_config({"url": fake.url, "token": "saved"})
    assert cli.main(["tasks", "list"]) == 0
    assert fake.last.headers["authorization"] == "Bearer saved"

    cli.save_config({"url": "http://other.invalid:8787", "token": "saved"})
    assert cli.main(["--url", fake.url, "tasks", "list"]) == 0
    assert "authorization" not in fake.last.headers


def test_logout_forgets_the_token(fake):
    fake.add("POST", "/auth/logout", {"ok": True})
    cli.save_config({"url": fake.url, "token": "saved"})
    assert cli.main(["logout"]) == 0
    assert fake.last.headers["authorization"] == "Bearer saved"
    assert cli.load_config()["profiles"] == {"default": {"url": fake.url}}


def test_list_as_json_and_table(fake, capsys):
    fake.add("GET", "/tasks", {"tasks": [{"id": "1", "name": "demo", "status": "running", "goal": {"a": 1}}]})
    assert run(fake, "tasks", "list", "-p", "company=3") == 0
    assert fake.last.query == {"company": ["3"]}
    assert json.loads(capsys.readouterr().out)[0]["name"] == "demo"

    assert run(fake, "tasks", "list", "-o", "table") == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["ID", "NAME", "STATUS"]
    assert lines[1].split() == ["1", "demo", "running"]


def test_get(fake, capsys):
    fake.add("GET", "/tasks/4", {"id": "4"})
    assert run(fake, "tasks", "get", "4") == 0
    assert json.loads(capsys.readouterr().out) == {"id": "4"}


def test_create_combines_data_and_set(fake, tmp_path):
    fake.add("POST", "/tasks", {"id": "1"})
    body = tmp_path / "task.json"
    body.write_text(json.dumps({"description": "d", "goal": "g", "turbo": False}))
    assert (
        run(
            fake,
            "tasks",
            "create",
            "-d",
            f"@{body}",
            "-s",
            "name=demo",
            "-s",
            "turbo=true",
            "-s",
            "company_ids=[1,2]",
        )
        == 0
    )
    assert fake.last.json == {
        "description": "d",
        "goal": "g",
        "turbo": True,
        "name": "demo",
        "company_ids": [1, 2],
    }


def test_create_reads_stdin(fake, monkeypatch):
    fake.add("POST", "/task-categories", {"id": 1})
    monkeypatch.setattr("sys.stdin", io.StringIO('{"name": "web"}'))
    assert run(fake, "task-categories", "create", "-d", "-") == 0
    assert fake.last.json == {"name": "web"}


def test_update_partial_and_merged(fake):
    fake.add("PATCH", "/tasks/4", {"id": "4"})
    assert run(fake, "tasks", "update", "4", "-s", "pinned=true") == 0
    assert fake.last.json == {"pinned": True}

    fake.add("GET", "/intercept/rules", {"rules": [{"id": 3, "name": "r", "enabled": True}]})
    fake.add("PUT", "/intercept/rules/3", {"id": 3})
    assert run(fake, "intercept-rules", "update", "3", "-s", "enabled=false") == 0
    assert fake.last.json == {"id": 3, "name": "r", "enabled": False}
    assert run(fake, "intercept-rules", "update", "3", "-s", "enabled=false", "--no-merge") == 0
    assert fake.last.json == {"enabled": False}


def test_update_needs_fields(fake, capsys):
    assert run(fake, "tasks", "update", "4") == cli.EXIT_USAGE
    assert "nothing to update" in capsys.readouterr().err
    assert fake.requests == []


def test_delete_needs_confirmation(fake, capsys, monkeypatch):
    fake.add("DELETE", "/task-categories/2", {"deleted": 2})
    fake.add("DELETE", "/task-categories/3", {"deleted": 3})
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert run(fake, "task-categories", "delete", "2") == cli.EXIT_USAGE
    assert "--yes" in capsys.readouterr().err
    assert fake.requests == []

    assert run(fake, "task-categories", "delete", "2", "3", "--yes") == 0
    assert [r.path for r in fake.requests] == ["/api/task-categories/2", "/api/task-categories/3"]


def test_delete_task_with_options(fake):
    fake.add("DELETE", "/tasks/7", {"deleted": "7"})
    assert run(fake, "tasks", "delete", "7", "-y", "-s", "delete_findings=true") == 0
    assert fake.last.json["delete_findings"] is True and fake.last.json["delete_assets"] is False


def test_assets_create_and_delete(fake):
    fake.add("POST", "/assets", {"results": []})
    fake.add("DELETE", "/assets", {"deleted": 2})
    assert run(fake, "assets", "create", "--task-id", "3", "-d", '[{"type":"ip","ip":"192.0.2.1"}]') == 0
    assert fake.last.json == {"task_id": 3, "assets": [{"type": "ip", "ip": "192.0.2.1"}]}
    assert run(fake, "assets", "delete", "1", "2", "-y") == 0
    assert fake.last.json == {"ids": [1, 2]}


def test_nested_resource_needs_its_parent(fake, capsys):
    fake.add("POST", "/tasks/9/goals", {"id": "g"})
    assert run(fake, "task-goals", "create", "--task", "9", "-s", "text=check login") == 0
    assert fake.last.json == {"text": "check login"}
    with pytest.raises(SystemExit) as caught:
        run(fake, "task-goals", "list")
    assert caught.value.code == 2
    assert "--task" in capsys.readouterr().err


def test_trigger_update_needs_no_agent(fake):
    fake.add("PATCH", "/triggers/2", {"ok": True})
    assert run(fake, "agent-triggers", "update", "2", "-s", "enabled=false") == 0
    assert fake.last.json == {"enabled": False}


def test_action(fake, capsys):
    fake.add("POST", "/tasks/5/control", {"paused": True})
    fake.add("GET", "/assets/counts", {"ip": 2})
    assert run(fake, "tasks", "action", "control", "5", "-s", "action=pause") == 0
    assert fake.last.json == {"action": "pause"}
    assert run(fake, "tasks", "action", "control") == cli.EXIT_USAGE
    capsys.readouterr()
    assert run(fake, "assets", "action", "counts") == 0
    assert json.loads(capsys.readouterr().out) == {"ip": 2}


def test_raw_api_call(fake, capsys, tmp_path):
    fake.add("GET", "/stats", {"assets": 3})
    fake.add("GET", "/exploration/findings/export", b"a,b\n")
    assert run(fake, "api", "get", "/stats", "-p", "task=2") == 0
    assert fake.last.query == {"task": ["2"]}
    assert json.loads(capsys.readouterr().out) == {"assets": 3}
    target = tmp_path / "out.csv"
    assert run(fake, "api", "GET", "/exploration/findings/export", "--output-file", str(target)) == 0
    assert target.read_bytes() == b"a,b\n"


def test_status(fake, capsys):
    fake.add("GET", "/health", {"ok": True, "version": "1.0"})
    fake.add("GET", "/auth/status", {"initialized": True})
    fake.add("GET", "/me", {"username": "ARTEX"})
    assert run(fake, "status") == 0
    out = json.loads(capsys.readouterr().out)
    assert out["authenticated"] is True and out["user"] == {"username": "ARTEX"}
    assert out["flavor"] == "official"


ARTEX070_STATUS = {"initialized": True, "sso_enabled": False, "sso_enforced": False}


def test_status_on_artex070_reads_the_user_from_auth_me(fake, capsys):
    fake.add("GET", "/health", {"ok": True})
    fake.add("GET", "/auth/status", ARTEX070_STATUS)
    fake.add("GET", "/auth/me", {"username": "joe", "role": "manager"})
    assert run(fake, "status") == 0
    out = json.loads(capsys.readouterr().out)
    assert out["flavor"] == "artex070"
    assert out["user"] == {"username": "joe", "role": "manager"}
    assert fake.sent("GET", "/me") == []


def test_login_remembers_the_flavor_and_later_runs_do_not_ask_again(fake, monkeypatch, capsys):
    fake.add("POST", "/auth/login", {"token": "jwt-1"})
    fake.add("GET", "/auth/status", ARTEX070_STATUS)
    fake.add("GET", "/auth/me", {"username": "joe"})
    monkeypatch.setenv("ARTEX_PASSWORD", "pw")
    assert run(fake, "login", token=None) == 0
    assert cli.load_config()["profiles"]["default"]["flavor"] == "artex070"
    fake.requests.clear()
    assert cli.main(["api", "GET", "/auth/me"]) == 0
    assert cli.main(["tasks", "action", "clear-timeout", "7"]) == 2
    assert "only available on official ARTEX; this server is ARTEX070" in capsys.readouterr().err
    assert fake.sent("GET", "/auth/status") == []
    assert fake.sent("DELETE", "/tasks/7/timeout") == []


def test_flavor_option_and_environment_override_the_server(fake, monkeypatch, capsys):
    fake.add("GET", "/auth/status", {"initialized": True})
    fake.add("POST", "/proxy-pool/3/check", {"ok": True})
    assert run(fake, "--flavor", "artex070", "proxy-pool", "action", "check", "3") == 2
    assert "only available on official ARTEX" in capsys.readouterr().err
    monkeypatch.setenv("ARTEX_FLAVOR", "artex070")
    assert run(fake, "proxy-pool", "action", "check", "3") == 2
    assert run(fake, "--flavor", "official", "proxy-pool", "action", "check", "3") == 0
    monkeypatch.setenv("ARTEX_FLAVOR", "nonsense")
    assert run(fake, "tasks", "list") == 2
    assert "ARTEX_FLAVOR must be one of" in capsys.readouterr().err
    assert fake.sent("GET", "/auth/status") == []


def test_official_only_actions_run_on_an_official_server(fake):
    fake.add("GET", "/auth/status", {"initialized": True})
    fake.add("DELETE", "/tasks/7/timeout", {"ok": True})
    assert run(fake, "tasks", "action", "clear-timeout", "7") == 0
    assert len(fake.sent("DELETE", "/tasks/7/timeout")) == 1


def test_resources_lists_every_spec(fake, capsys):
    assert run(fake, "resources") == 0
    names = {row["name"] for row in json.loads(capsys.readouterr().out)}
    assert {"tasks", "findings", "assets", "llm-profiles"} <= names
    assert fake.requests == []


def test_exit_codes(fake, capsys):
    fake.add("GET", "/tasks", {"error": "Unauthorized"}, status=401)
    assert run(fake, "tasks", "list") == cli.EXIT_API
    assert "artex-cli login" in capsys.readouterr().err
    assert run(fake, "tasks", "get", "404") == cli.EXIT_API
    assert "error 404" in capsys.readouterr().err
    assert run(fake, "tasks", "create", "-d", "{not json") == cli.EXIT_USAGE
    assert cli.main(["--url", "http://127.0.0.1:1", "--timeout", "2", "tasks", "list"]) == cli.EXIT_CONNECTION


@pytest.mark.parametrize(
    ("text", "value"),
    [("true", True), ("5", 5), ("[1,2]", [1, 2]), ("null", None), ("plain text", "plain text"), ('"5"', "5")],
)
def test_parse_value(text, value):
    assert cli.parse_value(text) == value


def test_output_file_that_cannot_be_written_is_a_clean_error(fake, capsys, tmp_path):
    fake.add("GET", "/exploration/findings/export", b"a,b\n")
    target = tmp_path / "missing" / "out.csv"
    assert run(fake, "api", "GET", "/exploration/findings/export", "--output-file", str(target)) == 2
    err = capsys.readouterr().err
    assert err == f"artex-cli: cannot write {target}: No such file or directory\n"


def test_ca_bundle_that_cannot_be_read_is_a_clean_error(fake, capsys, tmp_path):
    bundle = tmp_path / "nope.pem"
    assert run(fake, "--ca-bundle", str(bundle), "tasks", "list") == 2
    assert capsys.readouterr().err == f"artex-cli: cannot read {bundle}: No such file or directory\n"
