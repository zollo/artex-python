"""examples/scan_and_report.py: start a task, wait for it, report its findings."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from artex_client import ServerError

ROOT = Path(__file__).resolve().parent.parent
GOAL = "Assess shop.acme.example for authentication bypass. Success is a reproducible request."
FINDINGS = [
    {"id": "n1", "severity": "low", "name": "Verbose errors", "status": "pending"},
    {
        "id": "n2",
        "severity": "high",
        "vulnclass": "idor",
        "status": "pending",
        "verification_status": "verified",
        "assets": [{"id": "9", "type": "host", "label": "api.acme.example"}],
    },
    {"id": "n3", "severity": "critical", "name": "Old | one", "status": "false_positive"},
    {"id": "n4", "severity": "critical", "name": "From another task", "status": "pending", "inherited": True},
]


@pytest.fixture(scope="module")
def scan():
    spec = importlib.util.spec_from_file_location("scan_and_report", ROOT / "examples" / "scan_and_report.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["scan_and_report"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def env(fake, monkeypatch, tmp_path):
    monkeypatch.setenv("ARTEX_URL", fake.url)
    monkeypatch.setenv("ARTEX_TOKEN", "tok")
    monkeypatch.delenv("ARTEX_PASSWORD", raising=False)
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "step-summary"))
    fake.add("POST", "/tasks", {"id": "7", "status": "created"}, status=201)
    fake.add("GET", "/tasks/7", {"id": "7", "name": "Acme web", "status": "running"})
    fake.add("GET", "/exploration/findings", FINDINGS)
    fake.add("GET", "/report", "# Report\n")
    return fake


def finish_after(fake, polls: int, status: str = "done"):
    """A sleep that lets the task finish after ``polls`` pauses."""
    calls = []

    def sleep(seconds: float) -> None:
        calls.append(seconds)
        if len(calls) >= polls:
            fake.add("GET", "/tasks/7", {"id": "7", "name": "Acme web", "status": status})

    sleep.calls = calls
    return sleep


def outputs(tmp_path: Path) -> dict[str, str]:
    return dict(line.split("=", 1) for line in (tmp_path / "output").read_text().splitlines())


def test_starts_waits_and_reports(scan, env, tmp_path, capsys):
    sleep = finish_after(env, 2)
    out = tmp_path / "report"
    args = ["--name", "Acme web", "--goal", GOAL, "--company-id", "4", "--task-timeout-minutes", "90"]
    code = scan.main(
        [*args, "--report-dir", str(out), "--poll-seconds", "5", "--fail-on", "critical"], sleep=sleep
    )

    assert code == 0
    assert env.sent("POST", "/tasks")[0].json == {
        "name": "Acme web",
        "goal": GOAL,
        "company_ids": [4],
        "timeout_seconds": 5400,
    }
    assert len(env.sent("GET", "/tasks/7")) == 3
    assert sleep.calls == [5, 5]
    assert env.sent("GET", "/exploration/findings")[0].query == {"task": ["7"]}
    assert env.sent("GET", "/report")[0].query == {"task": ["7"]}

    saved = json.loads((out / "findings.json").read_text())
    assert saved["task"]["status"] == "done"
    # Most severe first, and the finding inherited from another task is left out.
    assert [f["id"] for f in saved["findings"]] == ["n3", "n2", "n1"]
    assert (out / "report.md").read_text() == "# Report\n"

    summary = (out / "summary.md").read_text()
    assert summary == (tmp_path / "step-summary").read_text()
    assert "| 0 | 1 | 0 | 1 |" in summary
    assert "| high | idor | pending | verified | api.acme.example |" in summary
    assert "Old \\| one" in summary
    assert "1 dismissed finding(s)" in summary
    assert outputs(tmp_path) == {
        "task-id": "7",
        "status": "done",
        "critical": "0",
        "high": "1",
        "medium": "0",
        "low": "1",
        "total": "3",
    }
    assert "task 7: running\ntask 7: done\n" in capsys.readouterr().out


def test_open_finding_at_the_threshold_fails_the_job(scan, env, tmp_path):
    env.add("GET", "/tasks/7", {"id": "7", "status": "done"})
    assert scan.main(["--goal", GOAL, "--report-dir", str(tmp_path / "r")]) == 1
    assert scan.main(["--goal", GOAL, "--report-dir", str(tmp_path / "r"), "--fail-on", "never"]) == 0


def test_task_file_and_flags_are_merged(scan, env, tmp_path):
    env.add("GET", "/tasks/7", {"id": "7", "status": "done"})
    task_file = tmp_path / "task.json"
    task_file.write_text(json.dumps({"name": "From file", "goal": GOAL, "turbo": False}))
    args = ["--task-file", str(task_file), "--name", "From flag", "--fail-on", "never"]
    assert scan.main([*args, "--report-dir", str(tmp_path / "r")]) == 0
    assert env.sent("POST", "/tasks")[0].json == {"name": "From flag", "goal": GOAL, "turbo": False}


def test_existing_task_is_not_created_again(scan, env, tmp_path):
    env.add("GET", "/tasks/7", {"id": "7", "status": "done"})
    assert scan.main(["--task-id", "7", "--fail-on", "never", "--report-dir", str(tmp_path / "r")]) == 0
    assert env.sent("POST", "/tasks") == []


@pytest.mark.parametrize("status", ["failed", "timeout"])
def test_failed_task_is_reported_and_fails_the_job(scan, env, tmp_path, status):
    env.add("GET", "/tasks/7", {"id": "7", "status": status})
    env.add("GET", "/exploration/findings", [])
    assert scan.main(["--goal", GOAL, "--report-dir", str(tmp_path / "r")]) == 4
    assert "No findings were recorded." in (tmp_path / "r" / "summary.md").read_text()
    assert outputs(tmp_path)["status"] == status


def test_wait_timeout_reports_what_exists_and_can_pause(scan, env, tmp_path):
    env.add("GET", "/exploration/findings", [])
    env.add("POST", "/tasks/7/control", {"id": "7", "paused": True})
    args = ["--goal", GOAL, "--report-dir", str(tmp_path / "r"), "--wait-minutes", "0"]
    assert scan.main(args, sleep=lambda s: None) == 5
    assert env.sent("POST", "/tasks/7/control") == []
    assert scan.main([*args, "--pause-on-wait-timeout"], sleep=lambda s: None) == 5
    assert env.sent("POST", "/tasks/7/control")[0].json == {"action": "pause"}
    assert (tmp_path / "r" / "findings.json").exists()


def test_missing_report_keeps_the_findings(scan, env, tmp_path, capsys):
    env.add("GET", "/tasks/7", {"id": "7", "status": "done"})
    env.add("GET", "/report", {"error": "no active task"}, status=404)
    assert scan.main(["--goal", GOAL, "--fail-on", "never", "--report-dir", str(tmp_path / "r")]) == 0
    assert not (tmp_path / "r" / "report.md").exists()
    assert (tmp_path / "r" / "findings.json").exists()
    assert "no task report" in capsys.readouterr().err


def test_poll_survives_a_brief_outage_and_gives_up_on_a_long_one(scan, env, client):
    env.add("GET", "/tasks/7", {"error": "restarting"}, status=503)
    sleep = finish_after(env, 3)
    assert scan.wait_for_task(client, 7, sleep=sleep)["status"] == "done"

    env.add("GET", "/tasks/7", {"error": "restarting"}, status=503)
    with pytest.raises(ServerError):
        scan.wait_for_task(client, 7, sleep=lambda s: None)
    assert len(env.sent("GET", "/tasks/7")) == 4 + scan.MAX_POLL_ERRORS


def test_usage_and_server_errors(scan, env, tmp_path, monkeypatch, capsys):
    assert scan.main(["--name", "no goal"]) == 2
    assert scan.main(["--task-file", str(tmp_path / "missing.json")]) == 2
    env.add("POST", "/tasks", {"error": "goal too short"}, status=400)
    assert scan.main(["--goal", "short"]) == 3
    assert "goal too short" in capsys.readouterr().err
    monkeypatch.delenv("ARTEX_TOKEN")
    assert scan.main(["--goal", GOAL]) == 2


def test_sample_workflow_calls_the_script_with_real_options(scan):
    workflow = (ROOT / "examples" / "github-actions" / "scan-and-report.yml").read_text()
    assert "examples/scan_and_report.py" in workflow
    options = {word for word in workflow.split() if word.startswith("--")}
    assert options
    help_text = (ROOT / "examples" / "scan_and_report.py").read_text()
    for option in options:
        assert f'"{option}"' in help_text, option
