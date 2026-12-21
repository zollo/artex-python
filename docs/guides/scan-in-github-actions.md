---
label: Scan from GitHub Actions
icon: play
order: 275
templating: false
---

# Scan from GitHub Actions

A sample workflow that starts an ARTEX task, waits for it to finish, and reports on what
it found. The job fails when a finding is severe enough, so it can gate a release or
alert you after a scheduled scan.

It is made of two files in the repository's
[`examples/`](https://github.com/zollo/artex-python/tree/main/examples) directory:

| File | What it is |
| --- | --- |
| [`github-actions/scan-and-report.yml`](https://github.com/zollo/artex-python/blob/main/examples/github-actions/scan-and-report.yml) | The workflow. Copy it into your repository. |
| [`scan_and_report.py`](https://github.com/zollo/artex-python/blob/main/examples/scan_and_report.py) | The script the workflow runs. It also runs from a shell. |

!!!warning
ARTEX runs offensive tooling. Only point a task at systems you are authorised to test.
!!!

## Set it up

1. Copy `examples/github-actions/scan-and-report.yml` to `.github/workflows/` in your
   repository.
2. Add two repository secrets under **Settings > Secrets and variables > Actions**:

   | Secret | Value |
   | --- | --- |
   | `ARTEX_URL` | The address of your ARTEX panel, such as `https://artex.example` |
   | `ARTEX_TOKEN` | A session token. `artex-cli login` saves one in `~/.config/artex/config.json`. |

   To log in with the password on every run, store `ARTEX_PASSWORD` in place of
   `ARTEX_TOKEN` and change the `env` block of the job as its comment shows.
3. Open **Actions > ARTEX scan > Run workflow**, fill in the task name and goal, and run it.

The runner must be able to reach the ARTEX server. For a server on a private network,
change `runs-on` to a self-hosted runner inside that network.

## What a run does

1. **Starts the scan.** It creates a task from the name and goal you entered. ARTEX starts
   working on a task as soon as it is created.
2. **Waits.** It reads the task every 30 seconds and prints each change of status. The
   wait ends when the status is `done`, `failed` or `timeout`. A `paused` task is waited
   for, because someone can resume it. A server that is briefly away does not end the
   wait: five failed checks in a row do.
3. **Reports.** It writes a table of the findings to the job summary, saves the report
   files as the `artex-report` artifact, and sets outputs for later steps.
4. **Passes or fails.** See [exit codes](#exit-codes).

The report holds three files:

| File | Content |
| --- | --- |
| `summary.md` | The task's status, the count per severity and a table of the findings |
| `findings.json` | The task and its findings as the server returns them |
| `report.md` | The Markdown report ARTEX writes for the task |

Findings are counted when they are open. A finding a reviewer has marked `false_positive`,
`ignored`, `duplicate` or `risk_accepted` is listed and does not fail the job. Findings
the task only inherits from a related task are left out. The server returns at most 200
findings for one task.

## The workflow

```yaml
name: ARTEX scan

on:
  workflow_dispatch:
    inputs:
      name:
        description: Task name
        required: true
        default: Scheduled scan
      goal:
        description: What to test and what counts as success (80 characters or more)
        required: true
      company-id:
        description: Id of the ARTEX company whose scope the task uses (optional)
        required: false
      fail-on:
        description: Fail the job when an open finding has this severity or worse
        type: choice
        default: high
        options: [critical, high, medium, low, never]
      wait-minutes:
        description: Longest time to wait for the task
        default: "120"

permissions:
  contents: read

concurrency: artex-scan

jobs:
  scan:
    runs-on: ubuntu-latest
    timeout-minutes: 180
    env:
      ARTEX_URL: ${{ secrets.ARTEX_URL }}
      ARTEX_TOKEN: ${{ secrets.ARTEX_TOKEN }}
    steps:
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"

      - name: Get artex-client
        uses: actions/checkout@v4
        with:
          repository: zollo/artex-python
          path: artex-python

      - name: Install artex-client
        run: pip install ./artex-python

      - name: Scan, wait and report
        id: scan
        env:
          TASK_NAME: ${{ inputs.name }}
          TASK_GOAL: ${{ inputs.goal }}
          COMPANY_ID: ${{ inputs.company-id }}
          FAIL_ON: ${{ inputs.fail-on || 'high' }}
          WAIT_MINUTES: ${{ inputs.wait-minutes || '120' }}
        run: |
          args=(--name "$TASK_NAME" --goal "$TASK_GOAL")
          if [ -n "$COMPANY_ID" ]; then
            args+=(--company-id "$COMPANY_ID")
          fi
          python artex-python/examples/scan_and_report.py "${args[@]}" \
            --fail-on "$FAIL_ON" \
            --wait-minutes "$WAIT_MINUTES" \
            --pause-on-wait-timeout \
            --report-dir artex-report

      - name: Keep the report
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: artex-report
          path: artex-report/
          if-no-files-found: ignore
```

The file in the repository is the same workflow with more comments and a step that shows
how to read the outputs.

Three details are worth keeping when you change it:

- The inputs reach the script through `env`, not pasted into the command. A quote in a
  task name then cannot change what the shell runs.
- `timeout-minutes` of the job is above `wait-minutes`, so the script ends the wait and
  still writes its report.
- `Keep the report` has `if: always()`, so the artifact is kept when the scan step fails.

The client and the script come from one checkout of `zollo/artex-python`, so they always
match. Add `ref: v<version>` to that step to pin a release.

## Options of the script

| Option | Default | Meaning |
| --- | --- | --- |
| `--name`, `--description`, `--goal` | | Fields of the new task. The server rejects a goal under 80 characters. |
| `--company-id ID` | | Link a company, whose scope the task uses. Repeat it for more. |
| `--task-file FILE` | | A JSON file with the task's fields. The options above override it. |
| `--task-timeout-minutes N` | none | A deadline the server enforces. The task ends as `timeout`. |
| `--task-id ID` | | Do not create a task. Wait for this one and report on it. |
| `--poll-seconds N` | 30 | Pause between checks |
| `--wait-minutes N` | 60 | Longest time to wait |
| `--pause-on-wait-timeout` | off | Pause the task when the wait runs out, so it stops using the LLM |
| `--fail-on SEVERITY` | `high` | `critical`, `high`, `medium`, `low` or `never` |
| `--report-dir DIR` | `artex-report` | Where the report files go |

The connection comes from the environment, the same as for `artex-cli` and
`ArtexClient.from_env()`: `ARTEX_URL` with `ARTEX_TOKEN`, or with `ARTEX_PASSWORD` (and
`ARTEX_USERNAME`, default `ARTEX`) to log in.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The task ended as `done` and no open finding reached `--fail-on` |
| 1 | An open finding reached `--fail-on` |
| 2 | Bad usage: no goal, an unreadable task file, or no credentials |
| 3 | The server could not be reached or returned an error |
| 4 | The task ended as `failed` or `timeout` |
| 5 | The task was still going when `--wait-minutes` ran out |

With codes 0, 1, 4 and 5 the report is written, with the findings recorded so far.

### Outputs

On GitHub Actions the script sets step outputs: `task-id`, `status`, `critical`, `high`,
`medium`, `low` and `total`. Read them as `${{ steps.scan.outputs.high }}`. `task-id` is
set as soon as the task exists, so a later step can use it even when the wait fails.

## Scan on a schedule

A scheduled run has no inputs, so keep the task in a file in your repository:

```json artex/task.json
{
  "name": "Weekly shop scan",
  "description": "External test of the Acme shop",
  "goal": "Assess shop.acme.example for authentication bypass. Success is a reproducible request that reaches an authenticated page without valid credentials.",
  "company_ids": [4],
  "timeout_seconds": 7200
}
```

```yaml
on:
  schedule:
    - cron: "0 2 * * 1"       # Mondays at 02:00 UTC

jobs:
  scan:
    # ... as above, plus a checkout of your own repository:
    steps:
      - uses: actions/checkout@v4
      # ... setup-python, Get artex-client, Install artex-client
      - name: Scan, wait and report
        run: |
          python artex-python/examples/scan_and_report.py \
            --task-file artex/task.json --report-dir artex-report
```

## Run it from a shell

```bash
export ARTEX_URL=https://artex.example
export ARTEX_TOKEN=...

python examples/scan_and_report.py --task-file task.json --fail-on critical
python examples/scan_and_report.py --task-id 12 --wait-minutes 10    # a task that already runs
```

## Use the functions in your own script

The script's parts are plain functions:

```python
from artex_client import ArtexClient
from scan_and_report import start_task, wait_for_task, task_findings, count_by_severity

client = ArtexClient.from_env()
task = start_task(client, {"name": "Acme web", "goal": "..."})
task = wait_for_task(client, task["id"], interval=30, timeout=2 * 3600)
findings = task_findings(client, task["id"])
print(task["status"], count_by_severity(findings))
```

`wait_for_task` raises `WaitTimeout` when the time runs out. Its `task` attribute is the
task as last seen.
