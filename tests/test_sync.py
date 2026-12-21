from __future__ import annotations

import io
import json

import pytest

from artex_client import ArtexClient, cli, sync

RULE = {
    "name": "no rm",
    "enabled": True,
    "priority": 10,
    "match_target": "tool_input",
    "match_type": "regex",
    "pattern": "rm -rf",
    "action": "deny",
    "message": "",
    "timeout_enabled": False,
    "timeout_seconds": 0,
    "timeout_action": "",
}


def serve(fake, **over):
    """Give an instance a small, complete configuration."""
    data = {
        "/settings": {"workers": 3, "noise_profile": "off", "global_proxy": "", "triage_profile_id": 0},
        "/task-categories": {"categories": []},
        "/task-templates": {"templates": []},
        "/intercept/rules": {"rules": []},
        "/asset-intercept/rules": {"rules": []},
        "/traffic/rewrite-rules": {"rules": []},
        "/traffic/hooks": {"hooks": []},
        "/skills": {"skills": []},
        "/llm/profiles": {"profiles": []},
        "/mcp": {"servers": []},
        "/notify/channels": {"channels": []},
        "/proxy-pool": {"entries": []},
        "/tools": {"tools": []},
        **over,
    }
    for path, body in data.items():
        fake.add("GET", path, body)


def writes(fake):
    return [(r.method, r.path.removeprefix("/api"), r.json) for r in fake.requests if r.method != "GET"]


@pytest.fixture
def pair(fake, fake2):
    cli.save_config(
        {
            "active": "prod",
            "profiles": {
                "prod": {"url": fake.url, "token": "prod-token"},
                "lab": {"url": fake2.url, "token": "lab-token"},
            },
        }
    )
    return ArtexClient(fake.url, token="a", trust_env=False), ArtexClient(
        fake2.url, token="b", trust_env=False
    )


# ---------------------------------------------------------------- the library


def test_instances_that_match_need_no_changes(fake, fake2, pair):
    serve(fake, **{"/intercept/rules": {"rules": [{"id": 1, **RULE, "created_at": "a"}]}})
    serve(fake2, **{"/intercept/rules": {"rules": [{"id": 9, **RULE, "created_at": "b"}]}})
    assert sync.plan(*pair) == []


def test_settings_copy_only_what_is_safe_to_copy(fake, fake2, pair):
    serve(
        fake,
        **{
            "/settings": {
                "workers": 5,
                "noise_profile": "quiet",
                "global_proxy": "••••",
                "triage_profile_id": 4,
                "python_interpreter": "/usr/bin/python3",
                "notify_public_base_url": "https://prod.example",
                "llm_record": True,
            }
        },
    )
    serve(fake2)  # an older target that does not know llm_record
    fake2.add("PUT", "/settings", {})
    source, target = pair
    changes = sync.plan(source, target)
    assert [c.as_dict() for c in changes] == [
        {
            "kind": "settings",
            "action": "update",
            "key": "settings",
            "fields": {"workers": 5, "noise_profile": "quiet"},
        }
    ]
    assert sync.apply(target, changes) == []
    assert writes(fake2) == [("PUT", "/settings", {"workers": 5, "noise_profile": "quiet"})]
    assert writes(fake) == []


def test_rules_are_matched_by_name_not_id(fake, fake2, pair):
    other = {**RULE, "name": "ask curl", "pattern": "curl", "action": "ask"}
    serve(fake, **{"/intercept/rules": {"rules": [{"id": 1, **RULE}, {"id": 2, **other}]}})
    serve(
        fake2,
        **{
            "/intercept/rules": {
                "rules": [
                    {"id": 7, **RULE, "name": "NO  rm", "enabled": False},
                    {"id": 8, **RULE, "name": "old"},
                ]
            }
        },
    )
    fake2.add("PUT", "/intercept/rules/7", {})
    fake2.add("POST", "/intercept/rules", {})
    source, target = pair
    changes = sync.plan(source, target)
    assert [(c.action, c.key, sorted(c.fields)) for c in changes] == [
        ("update", "no rm", ["enabled", "name"]),
        ("create", "ask curl", sorted(other)),
    ]
    assert sync.apply(target, changes) == []
    assert writes(fake2) == [("PUT", "/intercept/rules/7", RULE), ("POST", "/intercept/rules", other)]


def test_prune_deletes_what_only_the_target_has(fake, fake2, pair):
    serve(fake)
    serve(
        fake2,
        **{
            "/task-categories": {"categories": [{"id": 3, "name": "old"}]},
            "/task-templates": {
                "templates": [{"id": 5, "name": "t", "description": "", "goal": "", "category_id": 3}]
            },
            "/asset-intercept/rules": {
                "rules": [
                    {"id": 1, "kind": "cidr", "pattern": "10.0.0.0/8", "builtin": True},
                    {"id": 2, "kind": "exact_domain", "pattern": "x.example", "builtin": False},
                ]
            },
        },
    )
    source, target = pair
    assert sync.plan(source, target) == []
    changes = sync.plan(source, target, prune=True)
    # Built-in asset rules stay, and the template goes before its category.
    assert [(c.action, c.kind, c.id) for c in changes] == [
        ("delete", "asset-intercept-rules", 2),
        ("delete", "task-templates", 5),
        ("delete", "task-categories", 3),
    ]


def test_a_template_follows_its_category_by_name(fake, fake2, pair):
    template = {"name": "web", "description": "d", "goal": "g", "intercept_rules": []}
    serve(
        fake,
        **{
            "/task-categories": {"categories": [{"id": 1, "name": "Web"}]},
            "/task-templates": {"templates": [{"id": 4, **template, "category_id": 1}]},
        },
    )
    serve(fake2)
    fake2.add("POST", "/task-categories", {"id": 30})
    fake2.add("POST", "/task-templates", {"id": 40})
    source, target = pair
    changes = sync.plan(source, target)
    assert [(c.action, c.kind) for c in changes] == [
        ("create", "task-categories"),
        ("create", "task-templates"),
    ]
    fake2.add("GET", "/task-categories", {"categories": [{"id": 30, "name": "Web"}]})
    assert sync.apply(target, changes) == []
    assert writes(fake2) == [
        ("POST", "/task-categories", {"name": "Web"}),
        ("POST", "/task-templates", {**template, "category_id": 30}),
    ]

    # Once both exist, the same category under another id is not a difference.
    fake2.add("GET", "/task-templates", {"templates": [{"id": 40, **template, "category_id": 30}]})
    assert sync.plan(source, target) == []


def test_a_name_used_twice_is_skipped(fake, fake2, pair):
    serve(fake, **{"/intercept/rules": {"rules": [{"id": 1, **RULE}, {"id": 2, **RULE}]}})
    serve(fake2)
    source, target = pair
    changes = sync.plan(source, target)
    assert [(c.action, c.note) for c in changes] == [
        ("skip", "more than one entry has this name on the source")
    ]
    assert sync.apply(target, changes) == []
    assert writes(fake2) == []


def test_a_rule_with_a_withheld_secret_is_updated_but_never_created(fake, fake2, pair):
    rule = {
        "name": "auth",
        "enabled": True,
        "phase": "request",
        "priority": 4,
        "matchers": {"host": "api.example"},
        "actions": [{"type": "set_header", "name": "Authorization", "sensitive": True, "value_set": True}],
        "note": "",
    }
    serve(fake, **{"/traffic/rewrite-rules": {"rules": [{"id": 1, **rule}]}})
    serve(fake2)
    source, target = pair
    changes = sync.plan(source, target)
    assert [c.action for c in changes] == ["skip"] and "sensitive value" in changes[0].note

    # Where the target has the rule, the server keeps its stored value on update.
    fake2.add("GET", "/traffic/rewrite-rules", {"rules": [{"id": 6, **rule, "priority": 1}]})
    fake2.add("PUT", "/traffic/rewrite-rules/6", {})
    changes = sync.plan(source, target)
    assert sync.apply(target, changes) == []
    assert writes(fake2) == [("PUT", "/traffic/rewrite-rules/6", rule)]


def test_a_refused_change_does_not_stop_the_rest(fake, fake2, pair):
    serve(fake, **{"/task-categories": {"categories": [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]}})
    serve(fake2)
    fake2.add("POST", "/task-categories", {"error": "name exceeds 64 characters"}, status=400)
    source, target = pair
    changes = sync.plan(source, target)
    failed = sync.apply(target, changes)
    assert len(writes(fake2)) == 2
    assert [c.error for c in failed] == ["error 400: name exceeds 64 characters"] * 2


def test_select_kinds():
    assert [k.name for k in sync.select_kinds(["traffic-hooks", "settings"])] == ["settings", "traffic-hooks"]
    assert "settings" not in [k.name for k in sync.select_kinds(skip=["settings"])]
    with pytest.raises(sync.SyncError, match="unknown kind 'tasks'"):
        sync.select_kinds(["tasks"])


def test_kinds_with_secrets_are_opt_in():
    secret = {"llm-profiles", "mcp-servers", "notify-channels", "proxy-pool", "custom-tools"}
    assert secret.isdisjoint(k.name for k in sync.select_kinds())
    assert secret <= {k.name for k in sync.select_kinds(secrets=True)}
    assert [k.name for k in sync.select_kinds(["llm-profiles"])] == ["llm-profiles"]  # naming one is asking
    assert "proxy-pool" not in [k.name for k in sync.select_kinds(skip=["proxy-pool"], secrets=True)]


LLM = {
    "session_header_mode": "off",
    "name": "primary",
    "format": "openai",
    "base_url": "https://llm.example/v1",
    "proxy": "__masked__",
    "proxy_set": True,
    "model": "m1",
    "api_key_hint": "…3456",
    "is_default": True,
    "priority": 3,
    "custom_headers_set": False,
    "retry": {"connect": {"attempts": 0, "interval_ms": 0}},
}
LLM_SENT = {
    "session_header_mode": "off",
    "name": "primary",
    "format": "openai",
    "base_url": "https://llm.example/v1",
    "model": "m1",
    "priority": 3,
    "retry": {"connect": {"attempts": 0, "interval_ms": 0}},
}
TOOL = {
    "key": "lookup_ip",
    "system": False,
    "description": "Look up an IP",
    "schema": {"type": "object", "properties": {"ip": {"type": "string"}}},
    "agents": [],
    "enabled": True,
    "kind": "http",
    "exec": {
        "headers": {"X-API-Key": "__masked__"},
        "headers_set": True,
        "method": "GET",
        "url": "https://x",
    },
    "deferred": False,
    "calls": 4,
}
ALL = sync.select_kinds(secrets=True)


def test_new_entries_arrive_without_their_secrets(fake, fake2, pair):
    builtin = {"key": "bash", "system": True, "kind": "builtin", "exec": None}
    serve(
        fake,
        **{
            "/llm/profiles": {"profiles": [{"id": "1", **LLM}]},
            "/mcp": {
                "servers": [
                    {
                        "id": 3,
                        "name": "scanner",
                        "transport": "stdio",
                        "command": "scan",
                        "args": ["-q"],
                        "env": {"API_KEY": "__masked__", "MODE": ""},
                        "enabled": False,
                        "last_connect_ok": True,
                        "tools": ["a"],
                    }
                ]
            },
            "/notify/channels": {
                "channels": [
                    {
                        "id": 2,
                        "name": "mail",
                        "kind": "email",
                        "enabled": True,
                        "config": {"host": "smtp.example", "password": "__masked__:…456789"},
                        "secret_keys": ["password"],
                    }
                ]
            },
            "/proxy-pool": {
                "entries": [
                    {"id": 1, "label": "exit1", "address": "__masked__", "address_set": True, "enabled": True}
                ]
            },
            "/tools": {"tools": [builtin, TOOL]},
        },
    )
    serve(fake2)
    for path in ("/llm/profiles", "/mcp", "/notify/channels", "/tools/custom"):
        fake2.add("POST", path, {"id": 1})
    source, target = pair
    assert sync.plan(source, target) == []  # not without being asked

    changes = sync.plan(source, target, ALL)
    assert [(c.action, c.kind, c.withheld) for c in changes] == [
        ("create", "llm-profiles", ["proxy", "api_key"]),
        ("create", "mcp-servers", ["env.API_KEY"]),
        ("create", "notify-channels", ["config.password"]),
        ("skip", "proxy-pool", []),
        ("create", "custom-tools", ["exec.headers.X-API-Key"]),
    ]
    assert changes[0].describe() == 'create llm-profiles "primary": WITHOUT proxy, api_key'
    assert "address is a secret" in changes[3].note
    assert changes[0].as_dict()["withheld"] == ["proxy", "api_key"]

    assert sync.apply(target, changes) == []
    sent = writes(fake2)
    assert "__masked__" not in json.dumps(sent)
    assert sent == [
        ("POST", "/llm/profiles", LLM_SENT),
        (
            "POST",
            "/mcp",
            {
                "name": "scanner",
                "transport": "stdio",
                "command": "scan",
                "args": ["-q"],
                "env": {"MODE": ""},
                "enabled": False,
            },
        ),
        (
            "POST",
            "/notify/channels",
            {"name": "mail", "kind": "email", "enabled": True, "config": {"host": "smtp.example"}},
        ),
        (
            "POST",
            "/tools/custom",
            {
                **{
                    k: TOOL[k]
                    for k in ("key", "description", "schema", "agents", "enabled", "kind", "deferred")
                },
                "exec": {"headers": {}, "method": "GET", "url": "https://x"},
            },
        ),
    ]


def test_secrets_the_target_has_are_kept(fake, fake2, pair):
    serve(
        fake,
        **{
            "/llm/profiles": {"profiles": [{"id": "1", **LLM, "model": "m2"}]},
            "/proxy-pool": {
                "entries": [
                    {"id": 1, "label": "exit1", "address": "__masked__", "address_set": True, "enabled": True}
                ]
            },
            "/tools": {"tools": [{**TOOL, "description": "new"}]},
        },
    )
    serve(
        fake2,
        **{
            # Another key and no proxy here: neither is a difference, and neither is touched.
            "/llm/profiles": {
                "profiles": [{"id": "8", **LLM_SENT, "api_key_hint": "…9999", "proxy_set": False}]
            },
            "/proxy-pool": {
                "entries": [
                    {
                        "id": 5,
                        "label": "exit1",
                        "address": "__masked__",
                        "address_set": True,
                        "enabled": False,
                    }
                ]
            },
            "/tools": {"tools": [{**TOOL, "calls": 0}]},
        },
    )
    fake2.add("POST", "/llm/profiles", {"id": 8})
    fake2.add("PATCH", "/proxy-pool/5", {})
    fake2.add("PUT", "/tools/custom/lookup_ip", {})
    source, target = pair
    changes = sync.plan(source, target, ALL)
    assert [(c.kind, sorted(c.fields)) for c in changes] == [
        ("llm-profiles", ["model"]),
        ("proxy-pool", ["enabled"]),
        ("custom-tools", ["description"]),
    ]
    assert sync.apply(target, changes) == []
    assert writes(fake2) == [
        ("POST", "/llm/profiles", {**LLM_SENT, "model": "m2", "id": 8}),
        ("PATCH", "/proxy-pool/5", {"enabled": True}),
        (
            "PUT",
            "/tools/custom/lookup_ip",
            {
                **{k: TOOL[k] for k in ("key", "schema", "agents", "enabled", "kind", "deferred")},
                "description": "new",
                # The target's own placeholder goes back, which the server reads as "keep".
                "exec": {"headers": {"X-API-Key": "__masked__"}, "method": "GET", "url": "https://x"},
            },
        ),
    ]


def test_skills_are_synced_file_by_file(fake, fake2, pair):
    skill = {"name": "recon", "description": "Recon notes", "mcps": ["scanner"], "calls": 3}
    serve(
        fake, **{"/skills": {"skills": [{**skill, "files": ["SKILL.md", "refs/", "refs/a.md", "logo.png"]}]}}
    )
    fake.add("GET", "/skills/recon/files/SKILL.md", {"content": "# recon"})
    fake.add("GET", "/skills/recon/files/refs/a.md", {"content": "new"})
    fake.add("GET", "/skills/recon/files/logo.png", {"content": "\ufffdPNG"})
    serve(fake2)
    fake2.add("POST", "/skills", {"name": "recon"})
    for path in ("SKILL.md", "refs/a.md"):
        fake2.add("PUT", f"/skills/recon/files/{path}", {"ok": True})
    source, target = pair

    changes = sync.plan(source, target)
    assert changes[0].describe() == 'create skills "recon": 1 file(s) that are not text are left out'
    assert changes[0].as_dict()["fields"] == {"files": ["SKILL.md", "refs/a.md"]}
    assert sync.apply(target, changes) == []
    assert writes(fake2) == [
        ("POST", "/skills", {"name": "recon", "description": "Recon notes", "mcps": ["scanner"]}),
        ("PUT", "/skills/recon/files/SKILL.md", {"content": "# recon"}),
        ("PUT", "/skills/recon/files/refs/a.md", {"content": "new"}),
    ]

    # Later only the files that differ are written, and extra ones go with --prune.
    fake2.requests.clear()
    fake2.add("GET", "/skills", {"skills": [{"name": "recon", "files": ["SKILL.md", "refs/a.md", "old.md"]}]})
    fake2.add("GET", "/skills/recon/files/SKILL.md", {"content": "# recon"})
    fake2.add("GET", "/skills/recon/files/refs/a.md", {"content": "old"})
    fake2.add("GET", "/skills/recon/files/old.md", {"content": "x"})
    fake2.add("DELETE", "/skills/recon/files/old.md", {"ok": True})
    changes = sync.plan(source, target, prune=True)
    assert changes[0].describe().startswith('update skills "recon" (refs/a.md, delete old.md)')
    assert sync.apply(target, changes) == []
    assert writes(fake2) == [
        ("PUT", "/skills/recon/files/refs/a.md", {"content": "new"}),
        ("DELETE", "/skills/recon/files/old.md", None),
    ]


def test_a_timeout_is_a_failed_change_not_a_crash(fake, pair):
    source, _ = pair
    gone = ArtexClient("http://127.0.0.1:1", token="t", timeout=2, trust_env=False)
    change = sync.Change("task-categories", "create", "a", fields={"name": "a"}, body={"name": "a"})
    assert sync.apply(gone, [change]) == [change]
    assert change.error and gone.timeout == 2


# ---------------------------------------------------------------- the command


def test_dry_run_shows_the_plan_and_changes_nothing(fake, fake2, pair, capsys):
    serve(fake, **{"/settings": {"workers": 5}})
    serve(fake2)
    assert cli.main(["sync", "--to", "lab", "--dry-run"]) == 0
    captured = capsys.readouterr()
    assert f"prod ({fake.url}) -> lab ({fake2.url})" in captured.err
    assert "update settings workers=5" in captured.err
    assert cli.main(["sync", "--to", "lab", "-n", "-o", "table"]) == 0
    assert capsys.readouterr().out == ""
    capsys.readouterr()
    assert cli.main(["sync", "--to", "lab", "--dry-run"]) == 0
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    assert out["applied"] is False and out["targets"][0]["changes"][0]["fields"] == {"workers": 5}
    assert writes(fake2) == []
    assert fake.last.headers["authorization"] == "Bearer prod-token"
    assert fake2.last.headers["authorization"] == "Bearer lab-token"


def test_sync_needs_a_yes(fake, fake2, pair, capsys, monkeypatch):
    serve(fake, **{"/settings": {"workers": 5}})
    serve(fake2)
    fake2.add("PUT", "/settings", {})
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert cli.main(["sync", "--to", "lab"]) == cli.EXIT_USAGE
    assert "--yes" in capsys.readouterr().err
    assert writes(fake2) == []

    assert cli.main(["sync", "--to", "lab", "--yes"]) == 0
    assert writes(fake2) == [("PUT", "/settings", {"workers": 5})]
    assert json.loads(capsys.readouterr().out)["applied"] is True


def test_sync_from_another_profile_with_only(fake, fake2, pair):
    serve(fake)
    serve(
        fake2, **{"/settings": {"workers": 9}, "/task-categories": {"categories": [{"id": 1, "name": "x"}]}}
    )
    fake.add("PUT", "/settings", {})
    assert cli.main(["sync", "--from", "lab", "--to", "prod", "--only", "settings", "-y"]) == 0
    assert writes(fake) == [("PUT", "/settings", {"workers": 9})]
    assert all(r.path == "/api/settings" for r in fake2.requests)


def test_sync_reports_a_failed_change(fake, fake2, pair, capsys):
    serve(fake, **{"/settings": {"workers": 0}})
    serve(fake2)
    fake2.add("PUT", "/settings", {"error": "workers must be > 0"}, status=400)
    assert cli.main(["sync", "--to", "lab", "-y"]) == cli.EXIT_API
    assert "FAILED: error 400: workers must be > 0" in capsys.readouterr().err


def test_all_warns_before_the_plan(fake, fake2, pair, capsys):
    serve(fake, **{"/llm/profiles": {"profiles": [{"id": "1", **LLM}]}})
    serve(fake2)
    assert cli.main(["sync", "--to", "lab", "-n"]) == 0
    assert "WARNING" not in capsys.readouterr().err

    assert cli.main(["sync", "--to", "lab", "-n", "--all"]) == 0
    captured = capsys.readouterr()
    warning, plan = captured.err.split("prod (", 1)
    assert warning.startswith("WARNING: llm-profiles, mcp-servers, notify-channels, proxy-pool, custom-tools")
    assert "WITHOUT their secrets" in warning
    assert 'create llm-profiles "primary": WITHOUT proxy, api_key' in plan
    assert json.loads(captured.out)["targets"][0]["changes"][0]["withheld"] == ["proxy", "api_key"]

    # Naming such a kind is asking for it, and warns about that kind only.
    assert cli.main(["sync", "--to", "lab", "-n", "--only", "llm-profiles"]) == 0
    assert capsys.readouterr().err.startswith("WARNING: llm-profiles hold secrets")


def test_sync_refuses_bad_targets(fake, fake2, pair, capsys):
    assert cli.main(["sync", "--to", "prod"]) == cli.EXIT_USAGE
    assert "both the source and a target" in capsys.readouterr().err
    assert cli.main(["sync", "--to", "nope"]) == cli.EXIT_USAGE
    assert "no profile named 'nope'" in capsys.readouterr().err

    config = cli.load_config()
    config["profiles"]["twin"] = {"url": fake.url + "/", "token": "t"}
    config["profiles"]["anon"] = {"url": fake2.url}
    cli.save_config(config)
    assert cli.main(["sync", "--to", "twin"]) == cli.EXIT_USAGE
    assert "same server" in capsys.readouterr().err
    assert cli.main(["sync", "--to", "anon"]) == cli.EXIT_USAGE
    assert "artex-cli --profile anon login" in capsys.readouterr().err
    assert fake.requests == [] and fake2.requests == []
