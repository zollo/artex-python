---
label: Resource table
icon: table
order: 300
---

# Resource table

!!!
This page is generated from `artex_client.resources.SPECS` by
`scripts/gen_resource_docs.py`. Do not edit it by hand.
!!!

Every resource the library and `artex-cli` know, with the API route behind each
operation. Paths are relative to `/api`. `{id}` is the entry's id, and `{task}`,
`{agent}` or `{user}` is the id of the owner of a nested resource. An action marked "only" exists on
one [server flavor](../guides/server-flavors.md).

| Resource | Python | Operations |
| --- | --- | --- |
| [`tasks`](#tasks) | `client.tasks` | list, get, create, update, delete |
| [`task-goals`](#task-goals) | `client.tasks.goals(task_id)` | list, get, create, update, delete |
| [`task-constraints`](#task-constraints) | `client.tasks.constraints(task_id)` | list, get, create, update, delete |
| [`task-scope`](#task-scope) | `client.tasks.scope(task_id)` | list, get, create, delete |
| [`task-credentials`](#task-credentials) | `client.tasks.credentials(task_id)` | list, get, create, delete |
| [`task-intercept-rules`](#task-intercept-rules) | `client.tasks.intercept_rules(task_id)` | list, get, create, update, delete |
| [`task-categories`](#task-categories) | `client.task_categories` | list, get, create, update, delete |
| [`task-templates`](#task-templates) | `client.task_templates` | list, get, create, update, delete |
| [`task-archives`](#task-archives) | `client.task_archives` | list, get, delete |
| [`assets`](#assets) | `client.assets` | list, create, delete |
| [`companies`](#companies) | `client.companies` | list, get, create, update, delete |
| [`findings`](#findings) | `client.findings` | list, get, update, delete |
| [`retests`](#retests) | `client.retests` | list (ARTEX070 only) |
| [`retest-batches`](#retest-batches) | `client.retest_batches` | list, get, create, delete (ARTEX070 only) |
| [`wafir`](#wafir) | `client.wafir` | list, get (ARTEX070 only) |
| [`clusters`](#clusters) | `client.clusters` | list, get, update (ARTEX070 only) |
| [`attack-paths`](#attack-paths) | `client.attack_paths` | list (ARTEX070 only) |
| [`users`](#users) | `client.users` | list, get, create, update (ARTEX070 only) |
| [`user-sessions`](#user-sessions) | `client.users.sessions(user_id)` | list, get, delete (ARTEX070 only) |
| [`conversations`](#conversations) | `client.conversations` | list, get, create, update, delete |
| [`agents`](#agents) | `client.agents` | list, get, create, update, delete |
| [`agent-triggers`](#agent-triggers) | `client.agents.triggers(agent_key)` | list, get, create, update, delete |
| [`llm-profiles`](#llm-profiles) | `client.llm_profiles` | list, get, create, update, delete |
| [`mcp-servers`](#mcp-servers) | `client.mcp_servers` | list, get, create, update, delete |
| [`skills`](#skills) | `client.skills` | list, get, create, update, delete |
| [`custom-tools`](#custom-tools) | `client.custom_tools` | list, get, create, update, delete |
| [`notify-channels`](#notify-channels) | `client.notify_channels` | list, get, create, update, delete |
| [`proxy-pool`](#proxy-pool) | `client.proxy_pool` | list, get, create, update, delete |
| [`intercept-rules`](#intercept-rules) | `client.intercept_rules` | list, get, create, update, delete |
| [`asset-intercept-rules`](#asset-intercept-rules) | `client.asset_intercept_rules` | list, get, create, update, delete |
| [`traffic-hooks`](#traffic-hooks) | `client.traffic_hooks` | list, get, create, update, delete |
| [`rewrite-rules`](#rewrite-rules) | `client.rewrite_rules` | list, get, create, update, delete |

## tasks

Penetration test tasks.

- Python: `client.tasks`
- Command line: `artex-cli tasks`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /tasks` |
| get | `GET /tasks/{id}` |
| create | `POST /tasks` |
| update | `PATCH /tasks/{id}` |
| delete | `DELETE /tasks/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `control` | `POST /tasks/{id}/control` | {"action": "pause"\|"resume"\|"resume_planning"} |
| `extend` | `POST /tasks/{id}/extend` | Add time to the deadline: {"seconds": N} |
| `archive` | `POST /tasks/{id}/archive` | Queue the task for archiving |
| `retarget` | `POST /tasks/{id}/retarget` | Point the task at a new target |
| `llm` | `PUT /tasks/{id}/llm` | Set the task's LLM profile chain |
| `category` | `PATCH /tasks/{id}/category` | {"category_id": N\|null} |
| `rerun-blocked` | `POST /tasks/{id}/intents/rerun-blocked` | Rerun blocked intents |
| `outcome` | `GET /tasks/{id}/outcome` | Outcome summary |
| `coverage` | `GET /tasks/{id}/coverage` | Asset coverage estimate |
| `egress` | `GET /tasks/{id}/egress` | Sandbox egress allowlist and decisions |
| `lessons` | `GET /tasks/{id}/lessons` | Lessons extracted from the task |
| `clear-timeout` | `DELETE /tasks/{id}/timeout` | Remove the task deadline (official ARTEX only) |

## task-goals

Goals of a task.

- Python: `client.tasks.goals(task_id)`
- Command line: `artex-cli task-goals --task ID`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /tasks/{task}/goals` |
| get | found in the list by `id` |
| create | `POST /tasks/{task}/goals` |
| update | `PATCH /tasks/{task}/goals/{id}` |
| delete | `DELETE /tasks/{task}/goals/{id}` |

## task-constraints

Allow and deny constraints of a task.

- Python: `client.tasks.constraints(task_id)`
- Command line: `artex-cli task-constraints --task ID`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /tasks/{task}/constraints` |
| get | found in the list by `id` |
| create | `POST /tasks/{task}/constraints` |
| update | `PATCH /tasks/{task}/constraints/{id}` |
| delete | `DELETE /tasks/{task}/constraints/{id}` |

## task-scope

Test scope rows of a task.

- Python: `client.tasks.scope(task_id)`
- Command line: `artex-cli task-scope --task ID`
- Id field: `id`

| Operation | Route |
| --- | --- |
| list | `GET /tasks/{task}/scope` |
| get | found in the list by `id` |
| create | `POST /tasks/{task}/scope` |
| delete | `DELETE /tasks/{task}/scope/{id}` |

## task-credentials

Test accounts declared for a task.

- Python: `client.tasks.credentials(task_id)`
- Command line: `artex-cli task-credentials --task ID`
- Id field: `id`

| Operation | Route |
| --- | --- |
| list | `GET /tasks/{task}/credentials` |
| get | found in the list by `id` |
| create | `POST /tasks/{task}/credentials` |
| delete | `DELETE /tasks/{task}/credentials/{id}` |

## task-intercept-rules

Asset interception rules of a task.

- Python: `client.tasks.intercept_rules(task_id)`
- Command line: `artex-cli task-intercept-rules --task ID`
- Id field: `id`
- Update style: replace: your fields are merged into the current entry, then the whole entry is sent

| Operation | Route |
| --- | --- |
| list | `GET /tasks/{task}/intercept-rules` |
| get | found in the list by `id` |
| create | `POST /tasks/{task}/intercept-rules` |
| update | `PUT /tasks/{task}/intercept-rules/{id}` |
| delete | `DELETE /tasks/{task}/intercept-rules/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `toggle` | `POST /tasks/{task}/intercept-rules/{id}/toggle` | Enable or disable: {"enabled": true\|false} |

## task-categories

Task categories.

- Python: `client.task_categories`
- Command line: `artex-cli task-categories`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /task-categories` |
| get | found in the list by `id` |
| create | `POST /task-categories` |
| update | `PATCH /task-categories/{id}` |
| delete | `DELETE /task-categories/{id}` |

## task-templates

Reusable task templates.

- Python: `client.task_templates`
- Command line: `artex-cli task-templates`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /task-templates` |
| get | found in the list by `id` |
| create | `POST /task-templates` |
| update | `PATCH /task-templates/{id}` |
| delete | `DELETE /task-templates/{id}` |

## task-archives

Archived tasks.

- Python: `client.task_archives`
- Command line: `artex-cli task-archives`
- Id field: `id`

| Operation | Route |
| --- | --- |
| list | `GET /task-archives` |
| get | `GET /task-archives/{id}` |
| delete | `DELETE /task-archives/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `restore` | `POST /task-archives/{id}/restore` | Queue a restore |

## assets

Asset graph entries (domains, IPs, web services, apps).

- Python: `client.assets`
- Command line: `artex-cli assets`
- Id field: `id`

| Operation | Route |
| --- | --- |
| list | `GET /assets` |
| create | `POST /assets` |
| delete | `DELETE /assets` |

| Action | Route | Notes |
| --- | --- | --- |
| `counts` | `GET /assets/counts` | Asset counts per type |

## companies

Companies and their asset scope.

- Python: `client.companies`
- Command line: `artex-cli companies`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /companies` |
| get | `GET /companies/{id}` |
| create | `POST /companies` |
| update | `POST /companies/{id}/scope` |
| delete | `DELETE /companies/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `reattribute` | `POST /companies/reattribute` | Re-run asset attribution |

## findings

Findings (created by agents; reviewed, edited and deleted here).

- Python: `client.findings`
- Command line: `artex-cli findings`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /exploration/findings` |
| get | `GET /exploration/findings/{id}` |
| update | `PATCH /exploration/findings/{id}` |
| delete | `DELETE /exploration/findings/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `retest` | `POST /exploration/findings/{id}/retests` | Queue a retest |
| `retests` | `GET /exploration/findings/{id}/retests` | Retest history |
| `deepen` | `POST /exploration/findings/{id}/deepen` | {"description": "..."} |
| `lineage` | `GET /exploration/findings/{id}/lineage` | How the finding was reached |
| `traffic` | `GET /exploration/findings/{id}/traffic` | Bound traffic evidence |
| `stats` | `GET /exploration/findings/stats` | Counts by severity |
| `bulk-status` | `POST /exploration/findings/bulk-status` | {"ids": [...], "status": "..."} |
| `bulk-delete` | `POST /exploration/findings/bulk-delete` | {"ids": [...]} (ARTEX070 only) |
| `bulk-affected-party` | `POST /exploration/findings/bulk-affected-party` | {"ids": [...], "affected_party": "self\|external\|unknown"} (ARTEX070 only) |
| `dedupe` | `POST /exploration/findings/dedupe` | Merge duplicate findings (ARTEX070 only) |
| `remediation` | `GET /exploration/findings/remediation` | Remediation worklist (ARTEX070 only) |
| `retest-chain` | `POST /exploration/findings/{id}/retest-chain` | Retest the finding after the findings its credential came from (ARTEX070 only) |
| `attack-path` | `GET /exploration/findings/{id}/attack-path` | Attack path to the finding (ARTEX070 only) |
| `cluster` | `GET /exploration/findings/{id}/cluster` | Root-cause cluster of the finding (ARTEX070 only) |
| `wafir` | `GET /exploration/findings/{id}/wafir` | WAFIR rules of the finding (ARTEX070 only) |
| `generate-wafir` | `POST /exploration/findings/{id}/wafir` | Synthesize a WAFIR rule for the finding (ARTEX070 only) |
| `skills` | `GET /exploration/findings/{id}/skills` | Skills used to reach the finding (ARTEX070 only) |

## retests

Retest queue: every retest, paged, with the queue state.

- Server: ARTEX070 only
- Python: `client.retests`
- Command line: `artex-cli retests`
- Id field: `id`

| Operation | Route |
| --- | --- |
| list | `GET /exploration/retests` |

| Action | Route | Notes |
| --- | --- | --- |
| `pause` | `POST /exploration/retests/pause` | Pause the queue |
| `resume` | `POST /exploration/retests/resume` | Resume the queue |
| `cancel-pending` | `POST /exploration/retests/cancel-pending` | Cancel the retests not started yet |
| `resolve` | `POST /exploration/findings/retests/resolve` | Find the findings named in a text: {"text": "..."} |

## retest-batches

Retest batches; create with {"finding_ids": [...], "notes": "..."}.

- Server: ARTEX070 only
- Python: `client.retest_batches`
- Command line: `artex-cli retest-batches`
- Id field: `id`

| Operation | Route |
| --- | --- |
| list | `GET /exploration/retests/batches` |
| get | found in the list by `id` |
| create | `POST /exploration/findings/retests/batch` |
| delete | `DELETE /exploration/retests/batches/{id}` |

## wafir

WAFIR rules: signed WAF rules derived from proven findings.

- Server: ARTEX070 only
- Python: `client.wafir`
- Command line: `artex-cli wafir`
- Id field: `id`

| Operation | Route |
| --- | --- |
| list | `GET /exploration/wafir` |
| get | found in the list by `id` |

| Action | Route | Notes |
| --- | --- | --- |
| `generate` | `POST /exploration/wafir/generate` | Generate rules for the eligible findings (limit=N) |

## clusters

Root-cause clusters of findings; update the status to confirm or dismiss one.

- Server: ARTEX070 only
- Python: `client.clusters`
- Command line: `artex-cli clusters`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /exploration/clusters` |
| get | found in the list by `id` |
| update | `PATCH /exploration/clusters/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `generate` | `POST /exploration/findings/cluster` | Run a clustering pass (company_id=N) |
| `synthesize` | `POST /exploration/clusters/{id}/synthesize` | Write the root-cause report of a cluster |

## attack-paths

Attack paths across findings, and the judged links between them.

- Server: ARTEX070 only
- Python: `client.attack_paths`
- Command line: `artex-cli attack-paths`
- Id field: `id`

| Operation | Route |
| --- | --- |
| list | `GET /exploration/attack-path/paths` |

| Action | Route | Notes |
| --- | --- | --- |
| `infer` | `POST /exploration/attack-path/infer` | Link findings by heuristics |
| `infer-llm` | `POST /exploration/attack-path/infer-llm` | Link findings with an LLM (limit=N, profile_id=N) |
| `eval` | `POST /exploration/attack-path/eval` | Grade LLM backends on labeled chains |
| `adjudications` | `GET /exploration/edges/adjudications` | Verdicts on the links |
| `adjudicate` | `POST /exploration/edges/adjudicate` | Judge the heuristic links (limit=N, profile_id=N) |
| `adjudicate-eval` | `POST /exploration/edges/adjudicate/eval` | Grade LLM backends on labeled links |

## users

Users and their roles (needs the manager role).

- Server: ARTEX070 only
- Python: `client.users`
- Command line: `artex-cli users`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /users` |
| get | found in the list by `id` |
| create | `POST /users` |
| update | `PATCH /users/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `set-password` | `POST /users/{id}/password` | {"password": "..."} |

## user-sessions

Sessions of one user; delete one to revoke it (needs the manager role).

- Server: ARTEX070 only
- Python: `client.users.sessions(user_id)`
- Command line: `artex-cli user-sessions --user ID`
- Id field: `id`

| Operation | Route |
| --- | --- |
| list | `GET /users/{user}/sessions` |
| get | found in the list by `id` |
| delete | `DELETE /users/{user}/sessions/{id}` |

## conversations

Chat conversations with an agent.

- Python: `client.conversations`
- Command line: `artex-cli conversations`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /conversations` |
| get | found in the list by `id` |
| create | `POST /conversations` |
| update | `PATCH /conversations/{id}` |
| delete | `DELETE /conversations/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `send` | `POST /conversations/{id}/messages` | {"message": "...", "attachments": []} |
| `messages` | `GET /conversations/{id}/messages` | Messages since a cursor |
| `stop` | `POST /conversations/{id}/stop` | Stop the running turn |
| `retest-finding` | `GET /conversations/{id}/retest-finding` | The finding a retest conversation is about (ARTEX070 only) |

## agents

Agent definitions.

- Python: `client.agents`
- Command line: `artex-cli agents`
- Id field: `key`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /agents` |
| get | `GET /agents/{id}` |
| create | `POST /agents` |
| update | `PATCH /agents/{id}` |
| delete | `DELETE /agents/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `prompts` | `GET /agents/{id}/prompts` | Prompt versions |
| `set-prompt` | `PUT /agents/{id}/prompt` | {"template": "...", "note": "..."} |
| `reset-prompt` | `POST /agents/{id}/prompt/reset` | Restore the default prompt |
| `config` | `PUT /agents/{id}/config` | Model and runtime options |
| `visibility` | `GET /agents/{id}/visibility` | Visible MCP servers and skills |

## agent-triggers

Triggers that wake an agent.

- Python: `client.agents.triggers(agent_key)`
- Command line: `artex-cli agent-triggers --agent ID`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /agents/{agent}/triggers` |
| get | found in the list by `id` |
| create | `POST /agents/{agent}/triggers` |
| update | `PATCH /triggers/{id}` |
| delete | `DELETE /triggers/{id}` |

## llm-profiles

LLM provider profiles.

- Python: `client.llm_profiles`
- Command line: `artex-cli llm-profiles`
- Id field: `id`
- Update style: save: your fields are merged into the current entry, which is posted back with its id

| Operation | Route |
| --- | --- |
| list | `GET /llm/profiles` |
| get | found in the list by `id` |
| create | `POST /llm/profiles` |
| update | `POST /llm/profiles` |
| delete | `DELETE /llm/profiles/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `activate` | `POST /llm/profiles/active` | {"id": N} |

## mcp-servers

MCP servers available to agents.

- Python: `client.mcp_servers`
- Command line: `artex-cli mcp-servers`
- Id field: `id`
- Update style: save: your fields are merged into the current entry, which is posted back with its id

| Operation | Route |
| --- | --- |
| list | `GET /mcp` |
| get | found in the list by `id` |
| create | `POST /mcp` |
| update | `POST /mcp` |
| delete | `DELETE /mcp/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `tools` | `GET /mcp/{id}/tools` | Cached tool list |
| `refresh` | `POST /mcp/{id}/refresh` | Reconnect and rediscover tools |

## skills

Agent skills.

- Python: `client.skills`
- Command line: `artex-cli skills`
- Id field: `name`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /skills` |
| get | found in the list by `name` |
| create | `POST /skills` |
| update | `PUT /skills/{id}/meta` |
| delete | `DELETE /skills/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `files` | `GET /skills/{id}/files` | Files of the skill |
| `usage` | `GET /skills/{id}/usage` | Recent calls |

## custom-tools

Tools (list shows built-in ones too; create, update and delete act on custom tools).

- Python: `client.custom_tools`
- Command line: `artex-cli custom-tools`
- Id field: `key`
- Update style: replace: your fields are merged into the current entry, then the whole entry is sent

| Operation | Route |
| --- | --- |
| list | `GET /tools` |
| get | found in the list by `key` |
| create | `POST /tools/custom` |
| update | `PUT /tools/custom/{id}` |
| delete | `DELETE /tools/custom/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `test` | `POST /tools/custom/test` | Dry-run a tool definition |

## notify-channels

Notification channels.

- Python: `client.notify_channels`
- Command line: `artex-cli notify-channels`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /notify/channels` |
| get | found in the list by `id` |
| create | `POST /notify/channels` |
| update | `PATCH /notify/channels/{id}` |
| delete | `DELETE /notify/channels/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `test` | `POST /notify/channels/{id}/test` | Send a test notification |

## proxy-pool

Outbound proxy pool entries.

- Python: `client.proxy_pool`
- Command line: `artex-cli proxy-pool`
- Id field: `id`
- Update style: partial: only the fields you pass are sent

| Operation | Route |
| --- | --- |
| list | `GET /proxy-pool` |
| get | found in the list by `id` |
| create | `POST /proxy-pool` |
| update | `PATCH /proxy-pool/{id}` |
| delete | `DELETE /proxy-pool/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `activate` | `POST /proxy-pool/{id}/activate` | Make this the active proxy |
| `check` | `POST /proxy-pool/{id}/check` | Probe the proxy (official ARTEX only) |

## intercept-rules

Command interception (approval) rules.

- Python: `client.intercept_rules`
- Command line: `artex-cli intercept-rules`
- Id field: `id`
- Update style: replace: your fields are merged into the current entry, then the whole entry is sent

| Operation | Route |
| --- | --- |
| list | `GET /intercept/rules` |
| get | found in the list by `id` |
| create | `POST /intercept/rules` |
| update | `PUT /intercept/rules/{id}` |
| delete | `DELETE /intercept/rules/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `toggle` | `POST /intercept/rules/{id}/toggle` | Enable or disable: {"enabled": true\|false} |

## asset-intercept-rules

Global asset interception rules.

- Python: `client.asset_intercept_rules`
- Command line: `artex-cli asset-intercept-rules`
- Id field: `id`
- Update style: replace: your fields are merged into the current entry, then the whole entry is sent

| Operation | Route |
| --- | --- |
| list | `GET /asset-intercept/rules` |
| get | found in the list by `id` |
| create | `POST /asset-intercept/rules` |
| update | `PUT /asset-intercept/rules/{id}` |
| delete | `DELETE /asset-intercept/rules/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `toggle` | `POST /asset-intercept/rules/{id}/toggle` | Enable or disable: {"enabled": true\|false} |

## traffic-hooks

Traffic tamper hooks.

- Python: `client.traffic_hooks`
- Command line: `artex-cli traffic-hooks`
- Id field: `id`
- Update style: replace: your fields are merged into the current entry, then the whole entry is sent

| Operation | Route |
| --- | --- |
| list | `GET /traffic/hooks` |
| get | found in the list by `id` |
| create | `POST /traffic/hooks` |
| update | `PUT /traffic/hooks/{id}` |
| delete | `DELETE /traffic/hooks/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `toggle` | `POST /traffic/hooks/{id}/toggle` | Enable or disable: {"enabled": true\|false} |
| `versions` | `GET /traffic/hooks/{id}/versions` | Saved versions |
| `rollback` | `POST /traffic/hooks/{id}/rollback` | {"version": N} |

## rewrite-rules

Traffic rewrite rules.

- Python: `client.rewrite_rules`
- Command line: `artex-cli rewrite-rules`
- Id field: `id`
- Update style: replace: your fields are merged into the current entry, then the whole entry is sent

| Operation | Route |
| --- | --- |
| list | `GET /traffic/rewrite-rules` |
| get | found in the list by `id` |
| create | `POST /traffic/rewrite-rules` |
| update | `PUT /traffic/rewrite-rules/{id}` |
| delete | `DELETE /traffic/rewrite-rules/{id}` |

| Action | Route | Notes |
| --- | --- | --- |
| `toggle` | `POST /traffic/rewrite-rules/{id}/toggle` | Enable or disable: {"enabled": true\|false} |
