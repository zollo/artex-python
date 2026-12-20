from __future__ import annotations

import string

import pytest

from artex_client import SPECS, Collection, NotFoundError, UnsupportedOperationError


def test_list_removes_the_envelope(fake, client):
    fake.add("GET", "/tasks", {"tasks": [{"id": "1"}], "active": "1"})
    assert client.tasks.list() == [{"id": "1"}]
    assert client.tasks.list_raw() == {"tasks": [{"id": "1"}], "active": "1"}
    assert fake.last.query == {}


def test_list_of_null_is_empty(fake, client):
    fake.add("GET", "/tasks/3/goals", {"goals": None})
    fake.add("GET", "/companies", None)
    assert client.tasks.goals(3).list() == []
    assert client.companies.list() == []


def test_list_passes_filters(fake, client):
    fake.add("GET", "/tasks", {"tasks": []})
    fake.add("GET", "/exploration/findings", {"items": [], "total": 0})
    client.tasks.list(company=4)
    assert fake.last.query == {"company": ["4"]}
    assert client.findings.list(task=2, page=1, limit=20, severity="high") == {"items": [], "total": 0}
    assert fake.last.query == {"task": ["2"], "page": ["1"], "limit": ["20"], "severity": ["high"]}


def test_get_uses_the_item_route_when_there_is_one(fake, client):
    fake.add("GET", "/tasks/12", {"id": "12"})
    assert client.tasks.get(12) == {"id": "12"}


def test_get_falls_back_to_the_list(fake, client):
    fake.add("GET", "/task-categories", {"categories": [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]})
    assert client.task_categories.get("2") == {"id": 2, "name": "b"}
    with pytest.raises(NotFoundError) as caught:
        client.task_categories.get(3)
    assert caught.value.status == 404


def test_get_by_key_field(fake, client):
    fake.add("GET", "/tools", {"tools": [{"key": "nmap"}, {"key": "py_echo", "kind": "command"}]})
    assert client.custom_tools.get("py_echo")["kind"] == "command"


def test_create_from_mapping_and_keywords(fake, client):
    fake.add("POST", "/task-templates", {"id": 5})
    assert client.task_templates.create({"name": "t", "goal": "g"}, goal="g2") == {"id": 5}
    assert fake.last.json == {"name": "t", "goal": "g2"}


def test_partial_update_sends_only_the_fields(fake, client):
    fake.add("PATCH", "/tasks/7", {"id": "7", "name": "new"})
    client.tasks.update(7, name="new", pinned=True)
    assert fake.last.json == {"name": "new", "pinned": True}
    assert len(fake.requests) == 1


def test_replace_update_merges_into_the_current_entry(fake, client):
    current = {"id": 3, "name": "rule", "pattern": "rm -rf", "enabled": True, "created_at": "x"}
    fake.add("GET", "/intercept/rules", {"rules": [{"id": 2}, current]})
    fake.add("PUT", "/intercept/rules/3", {"id": 3})
    client.intercept_rules.update(3, enabled=False)
    assert fake.last.method == "PUT"
    assert fake.last.json == {**current, "enabled": False}


def test_replace_update_without_merge(fake, client):
    fake.add("PUT", "/intercept/rules/3", {"id": 3})
    client.intercept_rules.update(3, {"name": "whole"}, merge=False)
    assert fake.last.json == {"name": "whole"}
    assert len(fake.requests) == 1


def test_upsert_update_posts_the_entry_back_with_a_numeric_id(fake, client):
    # The profile list reports the id as a string; the save route wants a number.
    fake.add(
        "GET", "/llm/profiles", {"profiles": [{"id": "4", "name": "p", "model": "m1", "format": "openai"}]}
    )
    fake.add("POST", "/llm/profiles", {"id": 4})
    client.llm_profiles.update(4, model="m2")
    assert fake.last.path == "/api/llm/profiles"
    assert fake.last.json == {"id": 4, "name": "p", "model": "m2", "format": "openai"}


def test_update_on_a_missing_entry_is_not_found(fake, client):
    fake.add("GET", "/mcp", {"servers": []})
    with pytest.raises(NotFoundError):
        client.mcp_servers.update(9, enabled=False)
    assert not fake.sent("POST", "/mcp")


def test_delete_with_and_without_options(fake, client):
    fake.add("DELETE", "/task-categories/2", {"deleted": 2})
    fake.add("DELETE", "/tasks/7", {"deleted": "7"})
    client.task_categories.delete(2)
    assert fake.last.body == b""
    client.tasks.delete(7, delete_findings=True)
    assert fake.last.json == {
        "delete_assets": False,
        "delete_traffic": False,
        "delete_files": False,
        "delete_findings": True,
        "delete_llm_records": False,
    }


def test_nested_resources_use_the_parent_id(fake, client):
    fake.add("POST", "/tasks/9/goals", {"id": "g1"})
    fake.add("PATCH", "/tasks/9/goals/g1", {"id": "g1"})
    fake.add("DELETE", "/tasks/9/goals/g1", {"ok": True})
    goals = client.tasks.goals(9)
    goals.create(text="check login")
    goals.update("g1", text="check login again")
    goals.delete("g1")
    assert [(r.method, r.path) for r in fake.requests] == [
        ("POST", "/api/tasks/9/goals"),
        ("PATCH", "/api/tasks/9/goals/g1"),
        ("DELETE", "/api/tasks/9/goals/g1"),
    ]


def test_nested_resource_without_parent_is_rejected(client):
    with pytest.raises(ValueError, match="task id is required"):
        client.collection("task-goals").list()


def test_triggers_are_created_under_the_agent_and_changed_by_id(fake, client):
    fake.add("POST", "/agents/recon/triggers", {"id": 2})
    fake.add("PATCH", "/triggers/2", {"ok": True})
    fake.add("DELETE", "/triggers/2", {"deleted": 2})
    client.agents.triggers("recon").create(interval_sec=600)
    client.agents.triggers().update(2, interval_sec=900)
    client.agents.triggers().delete(2)
    assert [r.path for r in fake.requests] == [
        "/api/agents/recon/triggers",
        "/api/triggers/2",
        "/api/triggers/2",
    ]


def test_ids_are_escaped_in_paths(fake, client):
    fake.add("GET", "/agents/a%2Fb%20c", {"agent": {}})
    client.agents.get("a/b c")
    assert fake.last.path in ("/api/agents/a%2Fb%20c", "/api/agents/a/b c")
    with pytest.raises(ValueError):
        client.tasks.get("")


def test_unsupported_operations(client):
    with pytest.raises(UnsupportedOperationError, match="findings cannot be created"):
        client.findings.create(title="x")
    with pytest.raises(UnsupportedOperationError):
        client.tasks.scope(1).update(2, value="x")
    with pytest.raises(UnsupportedOperationError):
        client.assets.get(1)
    with pytest.raises(UnsupportedOperationError, match="no action"):
        client.tasks.action("explode", 1)


def test_actions(fake, client):
    fake.add("POST", "/tasks/5/control", {"paused": True})
    fake.add("POST", "/tasks/5/extend", {})
    fake.add("GET", "/tasks/5/outcome", {"status": "done"})
    fake.add("POST", "/tasks/5/archive", {"id": 1})
    fake.add("PUT", "/tasks/5/llm", {})
    client.tasks.pause(5)
    assert fake.last.json == {"action": "pause"}
    client.tasks.extend(5, 600)
    assert fake.last.json == {"seconds": 600}
    assert client.tasks.action("outcome", 5, verbose=True) == {"status": "done"}
    assert fake.last.query == {"verbose": ["true"]} and fake.last.body == b""
    client.tasks.archive(5)
    assert fake.last.body == b""
    client.tasks.set_llm(5, [2, 1], rotate=True)
    assert fake.last.json == {"llm_profile_ids": [2, 1], "active_llm_profile_id": None, "llm_rotate": True}


def test_assets_are_created_and_deleted_in_batches(fake, client):
    fake.add("POST", "/assets", {"results": [{"id": 1}], "errors": None})
    fake.add("DELETE", "/assets", {"deleted": 2})
    client.assets.create(type="root_domain", domain="example.com")
    assert fake.last.json == {"assets": [{"type": "root_domain", "domain": "example.com"}]}
    client.assets.create([{"type": "ip", "ip": "192.0.2.1"}, {"type": "ip", "ip": "192.0.2.2"}], task_id="3")
    assert fake.last.json["task_id"] == 3 and len(fake.last.json["assets"]) == 2
    client.assets.delete(1, "2")
    assert fake.last.json == {"ids": [1, 2]}
    client.assets.delete([4, 5])
    assert fake.last.json == {"ids": [4, 5]}
    with pytest.raises(ValueError):
        client.assets.delete()


def test_asset_iteration_walks_every_page(fake, client, monkeypatch):
    pages = {0: [{"id": 1}, {"id": 2}], 2: [{"id": 3}]}

    def list_raw(**params):
        return {"assets": pages.get(params["offset"], []), "total": 3}

    monkeypatch.setattr(client.assets, "list_raw", list_raw)
    assert [a["id"] for a in client.assets.iter(page_size=2, type="ip")] == [1, 2, 3]


def test_company_scope_and_delete(fake, client):
    fake.add("POST", "/companies/2/scope", {"added": 1})
    fake.add("DELETE", "/companies/2", {"deleted": 2})
    rules = [{"kind": "domain", "value": "example.com"}]
    client.companies.set_scope(2, rules, reason="kickoff", reset=True)
    assert fake.last.json == {"scope": rules, "reason": "kickoff", "reset": True}
    client.companies.delete(2, delete_assets=True)
    assert fake.last.json == {"delete_assets": True}


def test_findings_helpers(fake, client):
    fake.add("PATCH", "/exploration/findings/8", {"id": 8})
    fake.add(
        "GET",
        "/exploration/findings/export",
        b"[]",
        headers={"Content-Disposition": 'attachment; filename="f.json"'},
    )
    client.findings.set_status(8, "confirmed")
    assert fake.last.json == {"status": "confirmed"}
    exported = client.findings.export("json", "selected", ids=[8, 9])
    assert exported.filename == "f.json" and exported.content == b"[]"
    assert fake.last.query == {"format": ["json"], "scope": ["selected"], "ids": ["8,9"]}


def test_skill_files(fake, client):
    fake.add("GET", "/skills/recon/files", {"files": ["SKILL.md"]})
    fake.add("PUT", "/skills/recon/files/notes/a.md", {"ok": True})
    fake.add("GET", "/skills/recon/files/notes/a.md", {"content": "hi", "file": "notes/a.md"})
    fake.add("PUT", "/skills/recon/meta", {"ok": True})
    assert client.skills.files("recon") == ["SKILL.md"]
    client.skills.write_file("recon", "notes/a.md", "hi")
    assert fake.last.json == {"content": "hi"}
    assert client.skills.read_file("recon", "notes/a.md") == "hi"
    client.skills.update("recon", description="better")
    assert (fake.last.method, fake.last.path, fake.last.json) == (
        "PUT",
        "/api/skills/recon/meta",
        {"description": "better"},
    )


def test_settings_and_workspace(fake, client):
    fake.add("PUT", "/settings", {"worker_count": 2})
    fake.add("GET", "/workspace/read", {"content": "x"})
    fake.add("DELETE", "/workspace/delete", {"ok": True})
    fake.add("GET", "/workspace/download", b"\x01\x02")
    assert client.settings.update(worker_count=2) == {"worker_count": 2}
    assert fake.last.json == {"worker_count": 2}
    client.workspace.read("a/b.txt")
    assert fake.last.query == {"path": ["a/b.txt"]}
    client.workspace.delete("a")
    assert fake.last.query == {"path": ["a"]}
    assert client.workspace.download("a/b.bin") == b"\x01\x02"


def test_collection_lookup_by_name(client):
    assert client.collection("tasks") is client.tasks
    assert client.collection("llm-profiles") is client.llm_profiles
    nested = client.collection("task-goals", 4)
    assert isinstance(nested, Collection) and nested.parent == 4
    with pytest.raises(KeyError):
        client.collection("nope")


@pytest.mark.parametrize("spec", SPECS.values(), ids=lambda s: s.name)
def test_every_spec_is_consistent(spec, client):
    placeholders = {"id"} | ({spec.parent} if spec.parent else set())

    def fields(template: str) -> set[str]:
        return {name for _, name, _, _ in string.Formatter().parse(template) if name}

    templates = [spec.path, spec.item_path, spec.create_path, spec.update_path]
    templates += [action.path for action in spec.actions.values()]
    for template in filter(None, templates):
        assert template.startswith("/") and fields(template) <= placeholders, template
    assert "{id}" not in spec.path
    assert spec.get in ("item", "list", None)
    assert spec.update_style in ("partial", "replace", "upsert")
    if spec.update_style != "partial":
        assert spec.get, "merging on update needs a way to read the current entry"
    for action in spec.actions.values():
        assert action.needs_id == ("{id}" in action.path)
    if not spec.parent:
        assert isinstance(client.collection(spec.name), Collection)
        assert hasattr(client, spec.name.replace("-", "_"))


def test_generated_resource_table_is_current():
    """docs/reference/resource-table.md is written from SPECS; it must not drift."""
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parent.parent / "scripts" / "gen_resource_docs.py"
    result = subprocess.run([sys.executable, str(script), "--check"], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
