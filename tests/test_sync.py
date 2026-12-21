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
    with pytest.raises(sync.SyncError, match="unknown kind 'llm-profiles'"):
        sync.select_kinds(["llm-profiles"])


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
