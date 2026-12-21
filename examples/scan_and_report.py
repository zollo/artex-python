#!/usr/bin/env python3
"""Start an ARTEX task, wait for it to finish, and report on its findings.

Written for a CI job (see examples/github-actions/scan-and-report.yml), and it
runs the same way from a shell:

    export ARTEX_URL=https://artex.example
    export ARTEX_TOKEN=...            # or ARTEX_PASSWORD to log in

    python examples/scan_and_report.py --task-file task.json
    python examples/scan_and_report.py --name "Acme web" --goal "Assess shop.acme.example ..."
    python examples/scan_and_report.py --task-id 12            # wait for a task that already runs

The report goes to ``--report-dir``: ``findings.json`` (the findings as the
server returns them), ``summary.md`` (a table, also appended to the job summary
on GitHub Actions) and ``report.md`` (the server's own task report).

Exit codes: 0 the task finished and nothing reached ``--fail-on``, 1 a finding
reached ``--fail-on``, 2 bad usage, 3 the server could not be reached or
returned an error, 4 the task ended as failed or timeout, 5 the task was still
going when ``--wait-minutes`` ran out.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from artex_client import APIError, ArtexClient, ArtexConnectionError, ArtexError, ServerError

SEVERITIES = ("critical", "high", "medium", "low")
# A task in one of these states will not change again by itself.
FINISHED = ("done", "failed", "timeout")
# Findings a reviewer has set aside. They stay in the report and do not fail the job.
DISMISSED = ("false_positive", "ignored", "duplicate", "risk_accepted")
# How many polls in a row may fail before the wait gives up.
MAX_POLL_ERRORS = 5

EXIT_OK, EXIT_FINDINGS, EXIT_USAGE, EXIT_ERROR, EXIT_TASK_FAILED, EXIT_WAIT_TIMEOUT = range(6)


class WaitTimeout(Exception):
    """The task had not finished when the wait ran out. ``task`` is its last state."""

    def __init__(self, task: dict[str, Any]) -> None:
        super().__init__(f"task {task.get('id')} is still {task.get('status')}")
        self.task = task


def start_task(client: ArtexClient, fields: dict[str, Any]) -> dict[str, Any]:
    """Create a task. ARTEX starts working on a task as soon as it is created."""
    return client.tasks.create(fields)


def wait_for_task(
    client: ArtexClient,
    task_id: str | int,
    *,
    interval: float = 30,
    timeout: float = 3600,
    on_status: Callable[[dict[str, Any]], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Poll a task until its status is done, failed or timeout, and return it.

    ``on_status`` is called with the task each time its status changes. A poll
    that fails because the server is briefly away is retried; after
    ``MAX_POLL_ERRORS`` failures in a row the error is raised. Raises
    ``WaitTimeout`` when ``timeout`` seconds pass first.
    """
    deadline = clock() + timeout
    last_status, errors, task = None, 0, {"id": task_id, "status": "unknown"}
    while True:
        try:
            task = client.tasks.get(task_id)
            errors = 0
        except (ArtexConnectionError, ServerError):
            errors += 1
            if errors >= MAX_POLL_ERRORS:
                raise
        else:
            if task.get("status") != last_status:
                last_status = task.get("status")
                if on_status:
                    on_status(task)
            if last_status in FINISHED:
                return task
        if clock() >= deadline:
            raise WaitTimeout(task)
        sleep(interval)


def task_findings(client: ArtexClient, task_id: str | int) -> list[dict[str, Any]]:
    """The findings this task recorded, most severe first.

    Findings a task only inherits from a related task are left out. The server
    returns at most 200 findings for one task.
    """
    found = client.findings.list(task=task_id)
    if isinstance(found, dict):  # a paginated answer
        found = found.get("items") or []
    own = [f for f in found if not f.get("inherited")]
    return sorted(own, key=lambda f: _rank(f.get("severity")))


def _rank(severity: Any) -> int:
    return SEVERITIES.index(severity) if severity in SEVERITIES else len(SEVERITIES)


def count_by_severity(findings: list[dict[str, Any]]) -> dict[str, int]:
    """Open findings per severity. Dismissed findings are not counted."""
    counts = dict.fromkeys(SEVERITIES, 0)
    for finding in findings:
        if finding.get("severity") in counts and finding.get("status") not in DISMISSED:
            counts[finding["severity"]] += 1
    return counts


def reached(counts: dict[str, int], fail_on: str) -> bool:
    """True when a finding of severity ``fail_on`` or worse is open."""
    if fail_on == "never":
        return False
    return any(counts[severity] for severity in SEVERITIES[: SEVERITIES.index(fail_on) + 1])


def _cell(value: Any) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ").strip()


def render_summary(task: dict[str, Any], findings: list[dict[str, Any]], *, panel_url: str = "") -> str:
    """A Markdown summary of the task and its findings."""
    counts = count_by_severity(findings)
    title = task.get("name") or task.get("description") or "task"
    lines = [
        f"## ARTEX scan: {_cell(title)}",
        "",
        f"Task `{task.get('id')}` ended with status **{task.get('status')}**."
        + (f" Panel: {panel_url}" if panel_url else ""),
        "",
        "| Critical | High | Medium | Low |",
        "| ---: | ---: | ---: | ---: |",
        "| " + " | ".join(str(counts[s]) for s in SEVERITIES) + " |",
        "",
    ]
    if not findings:
        lines.append("No findings were recorded.")
        return "\n".join(lines) + "\n"
    lines += ["| Severity | Finding | Status | Verification | Assets |", "| --- | --- | --- | --- | --- |"]
    for finding in findings:
        assets = ", ".join(a.get("label", "") for a in finding.get("assets") or [] if isinstance(a, dict))
        lines.append(
            "| "
            + " | ".join(
                _cell(value)
                for value in (
                    finding.get("severity"),
                    finding.get("name") or finding.get("vulnclass") or finding.get("summary"),
                    finding.get("status"),
                    finding.get("verification_status"),
                    assets,
                )
            )
            + " |"
        )
    dismissed = sum(1 for f in findings if f.get("status") in DISMISSED)
    if dismissed:
        lines += ["", f"{dismissed} dismissed finding(s) are listed and not counted."]
    return "\n".join(lines) + "\n"


def write_report(
    client: ArtexClient, task: dict[str, Any], findings: list[dict[str, Any]], out: Path, summary: str
) -> list[Path]:
    """Write findings.json, summary.md and the server's task report into ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    written = [out / "findings.json", out / "summary.md"]
    written[0].write_text(json.dumps({"task": task, "findings": findings}, indent=2) + "\n")
    written[1].write_text(summary)
    try:
        report = client.request("GET", "/report", params={"task": task.get("id")}, raw=True)
    except APIError as err:
        # The findings are already on disk. A missing report must not hide them.
        print(f"no task report: {err}", file=sys.stderr)
    else:
        written.append(out / "report.md")
        written[-1].write_bytes(report.content)
    return written


def _append(env_name: str, text: str) -> None:
    """Append to the file GitHub Actions names in ``env_name``. Does nothing elsewhere."""
    path = os.environ.get(env_name)
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text)


def _task_fields(args: argparse.Namespace) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if args.task_file:
        fields = json.loads(Path(args.task_file).read_text())
        if not isinstance(fields, dict):
            raise ValueError(f"{args.task_file} must hold one JSON object")
    for key in ("name", "description", "goal"):
        if getattr(args, key):
            fields[key] = getattr(args, key)
    if args.company_id:
        fields["company_ids"] = args.company_id
    if args.task_timeout_minutes:
        fields["timeout_seconds"] = int(args.task_timeout_minutes * 60)
    if not fields.get("goal"):
        raise ValueError("give the task a goal with --goal or in --task-file")
    return fields


def main(argv: list[str] | None = None, *, sleep: Callable[[float], None] = time.sleep) -> int:
    parser = argparse.ArgumentParser(description="Start an ARTEX task, wait for it, report its findings.")
    source = parser.add_argument_group("the task")
    source.add_argument("--task-file", help="JSON file with the task's fields (name, description, goal ...)")
    source.add_argument("--name", help="task name")
    source.add_argument("--description", help="task description")
    source.add_argument("--goal", help="what to test and what counts as success (80 characters or more)")
    source.add_argument("--company-id", type=int, action="append", help="company to link (repeatable)")
    source.add_argument("--task-id", help="wait for this existing task and do not create one")
    source.add_argument(
        "--task-timeout-minutes", type=float, help="deadline the server enforces on a new task"
    )
    parser.add_argument("--poll-seconds", type=float, default=30, help="pause between checks (default 30)")
    parser.add_argument("--wait-minutes", type=float, default=60, help="longest to wait (default 60)")
    parser.add_argument(
        "--pause-on-wait-timeout", action="store_true", help="pause the task when the wait runs out"
    )
    parser.add_argument(
        "--fail-on",
        choices=(*SEVERITIES, "never"),
        default="high",
        help="exit 1 when an open finding has this severity or worse (default high)",
    )
    parser.add_argument("--report-dir", default="artex-report", help="where to write the report files")
    args = parser.parse_args(argv)

    try:
        fields = None if args.task_id else _task_fields(args)
    except (OSError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return EXIT_USAGE

    def show(task: dict[str, Any]) -> None:
        print(f"task {task.get('id')}: {task.get('status')}", flush=True)

    waited_out = False
    try:
        client = ArtexClient.from_env()
        if not client.token:
            client.login(os.environ.get("ARTEX_USERNAME", "ARTEX"), os.environ["ARTEX_PASSWORD"])
        task_id = args.task_id or start_task(client, fields)["id"]
        _append("GITHUB_OUTPUT", f"task-id={task_id}\n")
        try:
            task = wait_for_task(
                client,
                task_id,
                interval=args.poll_seconds,
                timeout=args.wait_minutes * 60,
                on_status=show,
                sleep=sleep,
            )
        except WaitTimeout as err:
            waited_out, task = True, err.task
            print(f"gave up waiting: {err}", file=sys.stderr)
            if args.pause_on_wait_timeout:
                client.tasks.pause(task_id)
                print(f"paused task {task_id}", file=sys.stderr)
        findings = task_findings(client, task_id)
        counts = count_by_severity(findings)
        summary = render_summary(task, findings, panel_url=client.base_url)
        for path in write_report(client, task, findings, Path(args.report_dir), summary):
            print(f"wrote {path}")
    except KeyError:
        print("set ARTEX_URL and ARTEX_TOKEN, or ARTEX_PASSWORD to log in", file=sys.stderr)
        return EXIT_USAGE
    except ArtexError as err:
        print(f"error: {err}", file=sys.stderr)
        return EXIT_ERROR

    _append("GITHUB_STEP_SUMMARY", summary)
    _append(
        "GITHUB_OUTPUT",
        f"status={task.get('status')}\n"
        + "".join(f"{severity}={counts[severity]}\n" for severity in SEVERITIES)
        + f"total={len(findings)}\n",
    )
    print(", ".join(f"{counts[s]} {s}" for s in SEVERITIES))

    if reached(counts, args.fail_on):
        print(f"findings of severity {args.fail_on} or worse are open", file=sys.stderr)
        return EXIT_FINDINGS
    if waited_out:
        return EXIT_WAIT_TIMEOUT
    if task.get("status") != "done":
        print(f"the task ended as {task.get('status')}", file=sys.stderr)
        return EXIT_TASK_FAILED
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
