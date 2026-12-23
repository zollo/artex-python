"""The resources and actions that only the ARTEX070 distribution has."""

from __future__ import annotations

import json

import pytest

from artex_client import SPECS, ArtexClient, UnsupportedOperationError, cli

FORK_ONLY = ("retests", "retest-batches", "wafir", "clusters", "attack-paths", "users", "user-sessions")


@pytest.fixture
def fork(fake):
    return ArtexClient(fake.url, token="t", trust_env=False, flavor="artex070")


@pytest.fixture
def official(fake):
    return ArtexClient(fake.url, token="t", trust_env=False, flavor="official")


def run(fake, *argv: str, flavor: str = "artex070") -> int:
    return cli.main(["--url", fake.url, "--token", "tok", "--flavor", flavor, *argv])


def test_the_fork_resources_are_tagged():
    assert {name for name, spec in SPECS.items() if spec.only == "artex070"} == set(FORK_ONLY)
    assert not [name for name, spec in SPECS.items() if spec.only == "official"]


@pytest.mark.parametrize("name", FORK_ONLY)
def test_a_fork_resource_fails_on_official_before_any_request(fake, official, name):
    collection = official.collection(name, parent=1 if SPECS[name].parent else None)
    with pytest.raises(UnsupportedOperationError, match=f"{name} is only available on ARTEX070"):
        collection.list()
    assert fake.requests == []


def test_fork_actions_of_shared_resources_fail_on_official(fake, official):
    with pytest.raises(UnsupportedOperationError, match="findings dedupe is only available on ARTEX070"):
        official.findings.action("dedupe")
    with pytest.raises(UnsupportedOperationError, match="findings import"):
        official.findings.import_files([("a.md", b"x")])
    for call in (official.backups.start, official.sso.get, official.reporting_overview, official.token_rate):
        with pytest.raises(UnsupportedOperationError, match="only available on ARTEX070"):
            call()
    assert fake.requests == []


def test_retests(fake, fork):
    fake.add("GET", "/exploration/retests", {"items": [{"id": 1}], "total": 1, "queue": {"paused": False}})
    fake.add("POST", "/exploration/retests/pause", {"paused": True})
    fake.add("POST", "/exploration/findings/retests/batch", {"batch": {"id": 4}})
    fake.add("GET", "/exploration/retests/batches", {"batches": [{"id": 4}]})
    fake.add("DELETE", "/exploration/retests/batches/4", {"ok": True})
    fake.add("POST", "/exploration/findings/9/retest-chain", {"batch": {"id": 5}})
    page = fork.retests.list(page=1, limit=50, scope="active")
    assert page["total"] == 1 and fake.last.query == {"page": ["1"], "limit": ["50"], "scope": ["active"]}
    assert fork.retests.pause() == {"paused": True}
    fork.retests.start_batch(["7", 8], notes="after the fix")
    assert fake.last.json == {"finding_ids": [7, 8], "notes": "after the fix"}
    assert fork.retest_batches.get(4) == {"id": 4}
    fork.retest_batches.delete(4)
    assert fake.last.method == "DELETE"
    fork.findings.retest_chain(9, notes="n")
    assert fake.last.json == {"notes": "n"}


def test_wafir_and_clusters_send_their_options_in_the_query(fake, fork):
    fake.add("GET", "/exploration/wafir", {"rules": [{"rule_id": "r1"}], "count": 1})
    fake.add("POST", "/exploration/wafir/generate", {"generated": 2})
    fake.add("POST", "/exploration/findings/3/wafir", {"rule_id": "r2"})
    fake.add("GET", "/exploration/clusters", {"clusters": [{"id": 2, "status": "proposed"}], "company_id": 0})
    fake.add("PATCH", "/exploration/clusters/2", {"id": 2, "status": "confirmed"})
    fake.add("POST", "/exploration/findings/cluster", {"created": 1})
    fake.add("POST", "/exploration/edges/adjudicate", {"adjudicated": 3})
    assert fork.wafir.list() == [{"rule_id": "r1"}]
    fork.wafir.action("generate", limit=10)
    assert fake.last.query == {"limit": ["10"]} and fake.last.body == b""
    assert fork.findings.generate_wafir(3) == {"rule_id": "r2"}
    assert fork.clusters.get(2)["status"] == "proposed"
    fork.clusters.update(2, status="confirmed")
    assert fake.last.json == {"status": "confirmed"}
    fork.clusters.action("generate", company_id=5)
    assert fake.last.query == {"company_id": ["5"]}
    fork.attack_paths.action("adjudicate", limit=20, profile_id=2)
    assert fake.last.query == {"limit": ["20"], "profile_id": ["2"]}


def test_users_and_their_sessions(fake, fork):
    fake.add("GET", "/users", {"users": [{"id": 2, "username": "joe", "role": "operator"}]})
    fake.add("POST", "/users", {"id": 3})
    fake.add("PATCH", "/users/2", {"id": 2, "role": "manager"})
    fake.add("POST", "/users/2/password", {"ok": True})
    fake.add("GET", "/users/2/sessions", {"sessions": [{"id": "s1"}]})
    fake.add("DELETE", "/users/2/sessions/s1", None, status=204)
    assert fork.users.get(2)["username"] == "joe"
    fork.users.create(username="ann", password="pw", role="operator")
    fork.users.update(2, role="manager")
    assert fake.last.json == {"role": "manager"}
    fork.users.set_password(2, "new")
    assert fake.last.json == {"password": "new"}
    assert fork.users.sessions(2).list() == [{"id": "s1"}]
    fork.users.sessions(2).delete("s1")
    assert fake.last.path == "/api/users/2/sessions/s1"
    with pytest.raises(UnsupportedOperationError, match="cannot be deleted"):
        fork.users.delete(2)


def test_findings_import_backups_and_sso(fake, fork):
    fake.add("POST", "/exploration/findings/import", {"imported": 1})
    fake.add("POST", "/exploration/findings/bulk-delete", {"deleted": 2})
    fake.add("POST", "/db-backups", {"id": "b1", "state": "running"})
    fake.add("GET", "/db-backups/b1", {"id": "b1", "state": "ready"})
    fake.add("GET", "/db-backups/b1/download", b"PGDMP", headers={"Content-Type": "application/octet-stream"})
    fake.add("POST", "/db-backups/restore", {"id": "b2", "kind": "restore"})
    fake.add("GET", "/settings/oidc", {"enabled": False})
    fake.add("PUT", "/settings/oidc", {"enabled": True})
    fake.add("GET", "/reporting/overview", {"buckets": []})
    assert fork.findings.import_files([("f.md", b"# finding")], company_id=3) == {"imported": 1}
    assert fake.last.query == {"company_id": ["3"]}
    assert b'name="file"; filename="f.md"' in fake.last.body
    fork.findings.bulk_delete(["4", 5])
    assert fake.last.json == {"ids": [4, 5]}
    assert fork.backups.start()["id"] == "b1"
    assert fork.backups.status("b1")["state"] == "ready"
    assert fork.backups.download("b1") == b"PGDMP"
    assert fork.backups.restore(("x.dump", b"PGDMP"))["kind"] == "restore"
    assert fork.sso.get() == {"enabled": False}
    fork.sso.update(enabled=True)
    assert fake.last.json == {"enabled": True}
    fork.reporting_overview(days=30, bucket="week")
    assert fake.last.query == {"days": ["30"], "bucket": ["week"]}


def test_cli_reaches_the_fork_resources(fake, capsys):
    fake.add("GET", "/users/2/sessions", {"sessions": [{"id": "s1"}]})
    fake.add("POST", "/exploration/wafir/generate", {"generated": 1})
    assert run(fake, "user-sessions", "list", "--user", "2") == 0
    assert json.loads(capsys.readouterr().out) == [{"id": "s1"}]
    assert run(fake, "wafir", "action", "generate", "--set", "limit=5") == 0
    assert fake.last.query == {"limit": ["5"]}
    assert run(fake, "wafir", "list", flavor="official") == 2
    assert "wafir is only available on ARTEX070; this server is official ARTEX" in capsys.readouterr().err
    assert run(fake, "resources") == 0
    rows = {row["name"]: row for row in json.loads(capsys.readouterr().out)}
    assert rows["wafir"]["only"] == "artex070" and rows["tasks"]["only"] == ""
