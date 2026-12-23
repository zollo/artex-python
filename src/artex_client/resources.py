"""Resources of the ARTEX API and their create/read/update/delete operations.

Every resource is described once, in :data:`SPECS`: where it lives, how its
list is wrapped, which HTTP method updates it and which extra actions it has.
:class:`Collection` turns a spec into ``list`` / ``get`` / ``create`` /
``update`` / ``delete`` / ``action``. The command line tool is generated from
the same table, so the library and the CLI always cover the same resources.

The API is not uniform, and the specs absorb the differences:

* some resources have no ``GET /{id}`` route; ``get`` then finds the entry in
  the list;
* some are updated with ``PATCH`` (partial), some with ``PUT`` (the server
  replaces the whole entry) and some by posting the entry back with its id.
  For the last two ``update`` merges your fields into the current entry first,
  so ``update(7, enabled=False)`` changes one field on all three kinds.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from .errors import NotFoundError, UnsupportedOperationError

if TYPE_CHECKING:
    from .client import ArtexClient, Response

ID = str | int

#: The server flavors the client knows. ``OFFICIAL`` is upstream ARTEX
#: (BaaRai/artex) and ``ARTEX070`` the ARTEX070 distribution (linminer/ARTEX070).
OFFICIAL = "official"
ARTEX070 = "artex070"
FLAVORS = (OFFICIAL, ARTEX070)
FLAVOR_NAMES = {OFFICIAL: "official ARTEX", ARTEX070: "ARTEX070"}


@dataclass(frozen=True, slots=True)
class Action:
    """An operation beyond CRUD, such as pausing a task."""

    method: str
    path: str
    help: str = ""
    needs_id: bool = True
    only: str | None = None  # the one server flavor that has this route; None: all of them
    query: bool = False  # the route reads its fields from the query string, whatever the method


def _fork(method: str, path: str, help: str = "", needs_id: bool = True) -> Action:
    """An action that only ARTEX070 has."""
    return Action(method, path, help, needs_id, only=ARTEX070)


@dataclass(frozen=True, slots=True)
class ResourceSpec:
    """How one resource maps onto the HTTP API.

    Paths are templates relative to ``/api``. ``{id}`` is the entry's id and
    ``{<parent>}`` the id of the owning task or agent of a nested resource.
    """

    name: str
    help: str
    path: str
    parent: str | None = None
    list_key: str | None = None  # key that wraps the list in the response, if any
    id_field: str = "id"
    item_path: str | None = None  # defaults to "<path>/{id}"
    get: str | None = "list"  # "item": GET item_path; "list": find it in the list
    create: str | None = "POST"
    create_path: str | None = None
    update: str | None = "PATCH"
    update_path: str | None = None
    update_style: str = "partial"  # "partial" | "replace" | "upsert"
    delete: str | None = "DELETE"
    actions: Mapping[str, Action] = field(default_factory=dict)
    only: str | None = None  # the one server flavor that has this resource; None: all of them

    @property
    def operations(self) -> tuple[str, ...]:
        ops = ["list"]
        if self.get:
            ops.append("get")
        if self.create:
            ops.append("create")
        if self.update:
            ops.append("update")
        if self.delete:
            ops.append("delete")
        return tuple(ops)


def _toggle(path: str) -> Action:
    return Action("POST", f"{path}/{{id}}/toggle", 'Enable or disable: {"enabled": true|false}')


_SPEC_LIST: tuple[ResourceSpec, ...] = (
    # ---- tasks ----
    ResourceSpec(
        name="tasks",
        help="Penetration test tasks",
        path="/tasks",
        list_key="tasks",
        get="item",
        actions={
            "control": Action(
                "POST", "/tasks/{id}/control", '{"action": "pause"|"resume"|"resume_planning"}'
            ),
            "extend": Action("POST", "/tasks/{id}/extend", 'Add time to the deadline: {"seconds": N}'),
            "archive": Action("POST", "/tasks/{id}/archive", "Queue the task for archiving"),
            "retarget": Action("POST", "/tasks/{id}/retarget", "Point the task at a new target"),
            "llm": Action("PUT", "/tasks/{id}/llm", "Set the task's LLM profile chain"),
            "category": Action("PATCH", "/tasks/{id}/category", '{"category_id": N|null}'),
            "rerun-blocked": Action("POST", "/tasks/{id}/intents/rerun-blocked", "Rerun blocked intents"),
            "outcome": Action("GET", "/tasks/{id}/outcome", "Outcome summary"),
            "coverage": Action("GET", "/tasks/{id}/coverage", "Asset coverage estimate"),
            "egress": Action("GET", "/tasks/{id}/egress", "Sandbox egress allowlist and decisions"),
            "lessons": Action("GET", "/tasks/{id}/lessons", "Lessons extracted from the task"),
            "clear-timeout": Action(
                "DELETE", "/tasks/{id}/timeout", "Remove the task deadline", only=OFFICIAL
            ),
        },
    ),
    ResourceSpec(
        name="task-goals",
        help="Goals of a task",
        path="/tasks/{task}/goals",
        parent="task",
        list_key="goals",
    ),
    ResourceSpec(
        name="task-constraints",
        help="Allow and deny constraints of a task",
        path="/tasks/{task}/constraints",
        parent="task",
        list_key="constraints",
    ),
    ResourceSpec(
        name="task-scope",
        help="Test scope rows of a task",
        path="/tasks/{task}/scope",
        parent="task",
        list_key="scope",
        update=None,
    ),
    ResourceSpec(
        name="task-credentials",
        help="Test accounts declared for a task",
        path="/tasks/{task}/credentials",
        parent="task",
        update=None,
    ),
    ResourceSpec(
        name="task-intercept-rules",
        help="Asset interception rules of a task",
        path="/tasks/{task}/intercept-rules",
        parent="task",
        list_key="rules",
        update="PUT",
        update_style="replace",
        actions={"toggle": _toggle("/tasks/{task}/intercept-rules")},
    ),
    ResourceSpec(
        name="task-categories",
        help="Task categories",
        path="/task-categories",
        list_key="categories",
    ),
    ResourceSpec(
        name="task-templates",
        help="Reusable task templates",
        path="/task-templates",
        list_key="templates",
    ),
    ResourceSpec(
        name="task-archives",
        help="Archived tasks",
        path="/task-archives",
        list_key="items",
        get="item",
        create=None,
        update=None,
        actions={"restore": Action("POST", "/task-archives/{id}/restore", "Queue a restore")},
    ),
    # ---- assets and scope ----
    ResourceSpec(
        name="assets",
        help="Asset graph entries (domains, IPs, web services, apps)",
        path="/assets",
        list_key="assets",
        get=None,
        update=None,
        actions={"counts": Action("GET", "/assets/counts", "Asset counts per type", needs_id=False)},
    ),
    ResourceSpec(
        name="companies",
        help="Companies and their asset scope",
        path="/companies",
        get="item",
        update="POST",
        update_path="/companies/{id}/scope",
        actions={
            "reattribute": Action(
                "POST", "/companies/reattribute", "Re-run asset attribution", needs_id=False
            ),
        },
    ),
    # ---- findings ----
    ResourceSpec(
        name="findings",
        help="Findings (created by agents; reviewed, edited and deleted here)",
        path="/exploration/findings",
        get="item",
        create=None,
        actions={
            "retest": Action("POST", "/exploration/findings/{id}/retests", "Queue a retest"),
            "retests": Action("GET", "/exploration/findings/{id}/retests", "Retest history"),
            "deepen": Action("POST", "/exploration/findings/{id}/deepen", '{"description": "..."}'),
            "lineage": Action("GET", "/exploration/findings/{id}/lineage", "How the finding was reached"),
            "traffic": Action("GET", "/exploration/findings/{id}/traffic", "Bound traffic evidence"),
            "stats": Action("GET", "/exploration/findings/stats", "Counts by severity", needs_id=False),
            "bulk-status": Action(
                "POST", "/exploration/findings/bulk-status", '{"ids": [...], "status": "..."}', needs_id=False
            ),
            "bulk-delete": _fork(
                "POST", "/exploration/findings/bulk-delete", '{"ids": [...]}', needs_id=False
            ),
            "bulk-affected-party": _fork(
                "POST",
                "/exploration/findings/bulk-affected-party",
                '{"ids": [...], "affected_party": "self|external|unknown"}',
                needs_id=False,
            ),
            "dedupe": _fork(
                "POST", "/exploration/findings/dedupe", "Merge duplicate findings", needs_id=False
            ),
            "remediation": _fork(
                "GET", "/exploration/findings/remediation", "Remediation worklist", needs_id=False
            ),
            "retest-chain": _fork(
                "POST",
                "/exploration/findings/{id}/retest-chain",
                "Retest the finding after the findings its credential came from",
            ),
            "attack-path": _fork(
                "GET", "/exploration/findings/{id}/attack-path", "Attack path to the finding"
            ),
            "cluster": _fork(
                "GET", "/exploration/findings/{id}/cluster", "Root-cause cluster of the finding"
            ),
            "wafir": _fork("GET", "/exploration/findings/{id}/wafir", "WAFIR rules of the finding"),
            "generate-wafir": _fork(
                "POST", "/exploration/findings/{id}/wafir", "Synthesize a WAFIR rule for the finding"
            ),
            "skills": _fork("GET", "/exploration/findings/{id}/skills", "Skills used to reach the finding"),
        },
    ),
    # ---- ARTEX070: retests, WAFIR, clusters, attack paths ----
    ResourceSpec(
        name="retests",
        help="Retest queue: every retest, paged, with the queue state",
        path="/exploration/retests",
        get=None,
        create=None,
        update=None,
        delete=None,
        only=ARTEX070,
        actions={
            "pause": Action("POST", "/exploration/retests/pause", "Pause the queue", needs_id=False),
            "resume": Action("POST", "/exploration/retests/resume", "Resume the queue", needs_id=False),
            "cancel-pending": Action(
                "POST",
                "/exploration/retests/cancel-pending",
                "Cancel the retests not started yet",
                needs_id=False,
            ),
            "resolve": Action(
                "POST",
                "/exploration/findings/retests/resolve",
                'Find the findings named in a text: {"text": "..."}',
                needs_id=False,
            ),
        },
    ),
    ResourceSpec(
        name="retest-batches",
        help='Retest batches; create with {"finding_ids": [...], "notes": "..."}',
        path="/exploration/retests/batches",
        list_key="batches",
        create_path="/exploration/findings/retests/batch",
        update=None,
        only=ARTEX070,
    ),
    ResourceSpec(
        name="wafir",
        help="WAFIR rules: signed WAF rules derived from proven findings",
        path="/exploration/wafir",
        list_key="rules",
        create=None,
        update=None,
        delete=None,
        only=ARTEX070,
        actions={
            "generate": Action(
                "POST",
                "/exploration/wafir/generate",
                "Generate rules for the eligible findings (limit=N)",
                needs_id=False,
                query=True,
            ),
        },
    ),
    ResourceSpec(
        name="clusters",
        help="Root-cause clusters of findings; update the status to confirm or dismiss one",
        path="/exploration/clusters",
        list_key="clusters",
        create=None,
        delete=None,
        only=ARTEX070,
        actions={
            "generate": Action(
                "POST",
                "/exploration/findings/cluster",
                "Run a clustering pass (company_id=N)",
                needs_id=False,
                query=True,
            ),
            "synthesize": Action(
                "POST", "/exploration/clusters/{id}/synthesize", "Write the root-cause report of a cluster"
            ),
        },
    ),
    ResourceSpec(
        name="attack-paths",
        help="Attack paths across findings, and the judged links between them",
        path="/exploration/attack-path/paths",
        get=None,
        create=None,
        update=None,
        delete=None,
        only=ARTEX070,
        actions={
            "infer": Action(
                "POST", "/exploration/attack-path/infer", "Link findings by heuristics", needs_id=False
            ),
            "infer-llm": Action(
                "POST",
                "/exploration/attack-path/infer-llm",
                "Link findings with an LLM (limit=N, profile_id=N)",
                needs_id=False,
                query=True,
            ),
            "eval": Action(
                "POST",
                "/exploration/attack-path/eval",
                "Grade LLM backends on labeled chains",
                needs_id=False,
            ),
            "adjudications": Action(
                "GET", "/exploration/edges/adjudications", "Verdicts on the links", needs_id=False
            ),
            "adjudicate": Action(
                "POST",
                "/exploration/edges/adjudicate",
                "Judge the heuristic links (limit=N, profile_id=N)",
                needs_id=False,
                query=True,
            ),
            "adjudicate-eval": Action(
                "POST",
                "/exploration/edges/adjudicate/eval",
                "Grade LLM backends on labeled links",
                needs_id=False,
            ),
        },
    ),
    # ---- ARTEX070: users ----
    ResourceSpec(
        name="users",
        help="Users and their roles (needs the manager role)",
        path="/users",
        list_key="users",
        delete=None,
        only=ARTEX070,
        actions={
            "set-password": Action("POST", "/users/{id}/password", '{"password": "..."}'),
        },
    ),
    ResourceSpec(
        name="user-sessions",
        help="Sessions of one user; delete one to revoke it (needs the manager role)",
        path="/users/{user}/sessions",
        parent="user",
        list_key="sessions",
        item_path="/users/{user}/sessions/{id}",
        create=None,
        update=None,
        only=ARTEX070,
    ),
    # ---- conversations and agents ----
    ResourceSpec(
        name="conversations",
        help="Chat conversations with an agent",
        path="/conversations",
        list_key="conversations",
        actions={
            "send": Action("POST", "/conversations/{id}/messages", '{"message": "...", "attachments": []}'),
            "messages": Action("GET", "/conversations/{id}/messages", "Messages since a cursor"),
            "stop": Action("POST", "/conversations/{id}/stop", "Stop the running turn"),
            "retest-finding": _fork(
                "GET", "/conversations/{id}/retest-finding", "The finding a retest conversation is about"
            ),
        },
    ),
    ResourceSpec(
        name="agents",
        help="Agent definitions",
        path="/agents",
        list_key="agents",
        id_field="key",
        get="item",
        actions={
            "prompts": Action("GET", "/agents/{id}/prompts", "Prompt versions"),
            "set-prompt": Action("PUT", "/agents/{id}/prompt", '{"template": "...", "note": "..."}'),
            "reset-prompt": Action("POST", "/agents/{id}/prompt/reset", "Restore the default prompt"),
            "config": Action("PUT", "/agents/{id}/config", "Model and runtime options"),
            "visibility": Action("GET", "/agents/{id}/visibility", "Visible MCP servers and skills"),
        },
    ),
    ResourceSpec(
        name="agent-triggers",
        help="Triggers that wake an agent",
        path="/agents/{agent}/triggers",
        parent="agent",
        list_key="triggers",
        item_path="/triggers/{id}",
    ),
    # ---- configuration ----
    ResourceSpec(
        name="llm-profiles",
        help="LLM provider profiles",
        path="/llm/profiles",
        list_key="profiles",
        update="POST",
        update_path="/llm/profiles",
        update_style="upsert",
        actions={
            "activate": Action("POST", "/llm/profiles/active", '{"id": N}', needs_id=False),
        },
    ),
    ResourceSpec(
        name="mcp-servers",
        help="MCP servers available to agents",
        path="/mcp",
        list_key="servers",
        update="POST",
        update_path="/mcp",
        update_style="upsert",
        actions={
            "tools": Action("GET", "/mcp/{id}/tools", "Cached tool list"),
            "refresh": Action("POST", "/mcp/{id}/refresh", "Reconnect and rediscover tools"),
        },
    ),
    ResourceSpec(
        name="skills",
        help="Agent skills",
        path="/skills",
        list_key="skills",
        id_field="name",
        update="PUT",
        update_path="/skills/{id}/meta",
        actions={
            "files": Action("GET", "/skills/{id}/files", "Files of the skill"),
            "usage": Action("GET", "/skills/{id}/usage", "Recent calls"),
        },
    ),
    ResourceSpec(
        name="custom-tools",
        help="Tools (list shows built-in ones too; create, update and delete act on custom tools)",
        path="/tools",
        list_key="tools",
        id_field="key",
        item_path="/tools/custom/{id}",
        create_path="/tools/custom",
        update="PUT",
        update_style="replace",
        actions={"test": Action("POST", "/tools/custom/test", "Dry-run a tool definition", needs_id=False)},
    ),
    ResourceSpec(
        name="notify-channels",
        help="Notification channels",
        path="/notify/channels",
        list_key="channels",
        actions={"test": Action("POST", "/notify/channels/{id}/test", "Send a test notification")},
    ),
    ResourceSpec(
        name="proxy-pool",
        help="Outbound proxy pool entries",
        path="/proxy-pool",
        list_key="entries",
        actions={
            "activate": Action("POST", "/proxy-pool/{id}/activate", "Make this the active proxy"),
            "check": Action("POST", "/proxy-pool/{id}/check", "Probe the proxy", only=OFFICIAL),
        },
    ),
    # ---- interception and traffic ----
    ResourceSpec(
        name="intercept-rules",
        help="Command interception (approval) rules",
        path="/intercept/rules",
        list_key="rules",
        update="PUT",
        update_style="replace",
        actions={"toggle": _toggle("/intercept/rules")},
    ),
    ResourceSpec(
        name="asset-intercept-rules",
        help="Global asset interception rules",
        path="/asset-intercept/rules",
        list_key="rules",
        update="PUT",
        update_style="replace",
        actions={"toggle": _toggle("/asset-intercept/rules")},
    ),
    ResourceSpec(
        name="traffic-hooks",
        help="Traffic tamper hooks",
        path="/traffic/hooks",
        list_key="hooks",
        update="PUT",
        update_style="replace",
        actions={
            "toggle": _toggle("/traffic/hooks"),
            "versions": Action("GET", "/traffic/hooks/{id}/versions", "Saved versions"),
            "rollback": Action("POST", "/traffic/hooks/{id}/rollback", '{"version": N}'),
        },
    ),
    ResourceSpec(
        name="rewrite-rules",
        help="Traffic rewrite rules",
        path="/traffic/rewrite-rules",
        list_key="rules",
        update="PUT",
        update_style="replace",
        actions={"toggle": _toggle("/traffic/rewrite-rules")},
    ),
)

SPECS: dict[str, ResourceSpec] = {spec.name: spec for spec in _SPEC_LIST}


def _body(data: Mapping[str, Any] | None, fields: Mapping[str, Any]) -> dict[str, Any]:
    """Merge a positional mapping and keyword fields into one request body."""
    body = dict(data) if data else {}
    body.update(fields)
    return body


class Collection:
    """CRUD access to one resource, driven by its :class:`ResourceSpec`."""

    def __init__(self, client: ArtexClient, spec: ResourceSpec, parent: ID | None = None) -> None:
        self._client = client
        self.spec = spec
        self.parent = parent

    def __repr__(self) -> str:
        owner = f" {self.spec.parent}={self.parent}" if self.parent is not None else ""
        return f"<{type(self).__name__} {self.spec.name}{owner}>"

    # ---- paths ----

    def _path(self, template: str, id: ID | None = None) -> str:
        values: dict[str, str] = {}
        if "{id}" in template:
            if id is None or str(id) == "":
                raise ValueError(f"{self.spec.name}: an id is required")
            values["id"] = quote(str(id), safe="")
        parent = self.spec.parent
        if parent and f"{{{parent}}}" in template:
            if self.parent is None or str(self.parent) == "":
                raise ValueError(f"{self.spec.name}: a {parent} id is required")
            values[parent] = quote(str(self.parent), safe="")
        return template.format(**values)

    @property
    def _item_template(self) -> str:
        return self.spec.item_path or f"{self.spec.path}/{{id}}"

    def _check_flavor(self, only: str | None, what: str) -> None:
        """Refuse, before any request, what the server's flavor does not have."""
        if only and self._client.flavor != only:
            raise UnsupportedOperationError(
                f"{what} is only available on {FLAVOR_NAMES[only]}; "
                f"this server is {FLAVOR_NAMES[self._client.flavor]}"
            )

    def _unsupported(self, operation: str) -> UnsupportedOperationError:
        return UnsupportedOperationError(
            f"{self.spec.name} cannot be {operation} through the ARTEX API "
            f"(supported: {', '.join(self.spec.operations)})"
        )

    # ---- read ----

    def list_raw(self, **params: Any) -> Any:
        """The list response exactly as the server sent it, envelope included."""
        self._check_flavor(self.spec.only, self.spec.name)
        return self._client.request("GET", self._path(self.spec.path), params=params)

    def list(self, **params: Any) -> Any:
        """List entries. Keyword arguments become query parameters.

        The envelope around the list (``{"tasks": [...]}``) is removed. A
        paginated response that carries more than the list is returned whole.
        """
        result = self.list_raw(**params)
        key = self.spec.list_key
        if key and isinstance(result, dict) and key in result:
            return result[key] or []
        return [] if result is None else result

    def get(self, id: ID, **params: Any) -> Any:
        """Fetch one entry by id."""
        self._check_flavor(self.spec.only, self.spec.name)
        if self.spec.get == "item":
            return self._client.request("GET", self._path(self._item_template, id), params=params)
        if self.spec.get == "list":
            return self._find(id, **params)
        raise self._unsupported("fetched one at a time")

    def _find(self, id: ID, **params: Any) -> Any:
        entries = self.list(**params)
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict) and str(entry.get(self.spec.id_field)) == str(id):
                    return entry
        raise NotFoundError(
            404, f"{self.spec.name} {id!r} not found", method="GET", path=self._path(self.spec.path)
        )

    # ---- write ----

    def create(self, data: Mapping[str, Any] | None = None, /, **fields: Any) -> Any:
        """Create an entry from a mapping, keyword fields, or both."""
        if not self.spec.create:
            raise self._unsupported("created")
        self._check_flavor(self.spec.only, self.spec.name)
        path = self._path(self.spec.create_path or self.spec.path)
        return self._client.request(self.spec.create, path, json=_body(data, fields))

    def update(
        self, id: ID, data: Mapping[str, Any] | None = None, /, *, merge: bool | None = None, **fields: Any
    ) -> Any:
        """Change an entry.

        Where the server replaces the whole entry on update, the fields are
        merged into the current entry first. Pass ``merge=False`` to send
        exactly what you give.
        """
        spec = self.spec
        if not spec.update:
            raise self._unsupported("updated")
        self._check_flavor(self.spec.only, self.spec.name)
        body = _body(data, fields)
        if merge is None:
            merge = spec.update_style in ("replace", "upsert")
        if merge:
            body = {**self._find(id), **body}
        if spec.update_style == "upsert":
            # Listings can carry the id as a string where the save route wants a number.
            body[spec.id_field] = int(id) if str(id).isdigit() else id
        path = self._path(spec.update_path or self._item_template, id)
        return self._client.request(spec.update, path, json=body)

    def delete(self, id: ID, data: Mapping[str, Any] | None = None, /, **options: Any) -> Any:
        """Delete an entry. Options, where the route takes any, go in the body."""
        if not self.spec.delete:
            raise self._unsupported("deleted")
        self._check_flavor(self.spec.only, self.spec.name)
        body = _body(data, options)
        return self._client.request(self.spec.delete, self._path(self._item_template, id), json=body or None)

    def action(
        self, name: str, id: ID | None = None, data: Mapping[str, Any] | None = None, /, **fields: Any
    ) -> Any:
        """Run a named action from the spec, such as ``"control"`` on a task.

        For a ``GET`` action the fields are sent as query parameters.
        """
        action = self.spec.actions.get(name)
        if action is None:
            known = ", ".join(sorted(self.spec.actions)) or "none"
            raise UnsupportedOperationError(f"{self.spec.name} has no action {name!r} (known: {known})")
        self._check_flavor(self.spec.only, self.spec.name)
        self._check_flavor(action.only, f"{self.spec.name} {name}")
        path = self._path(action.path, id)
        body = _body(data, fields)
        if action.method == "GET" or action.query:
            return self._client.request(action.method, path, params=body)
        return self._client.request(action.method, path, json=body or None)


# --------------------------------------------------------------------------
# Resources with operations beyond the generic ones
# --------------------------------------------------------------------------


class Tasks(Collection):
    """Tasks, their lifecycle controls and their nested resources."""

    def list(self, *, company: ID | None = None, **params: Any) -> Any:
        """List tasks, optionally only those of one company."""
        return super().list(company=company, **params)

    _DELETE_FLAGS = (
        "delete_assets",
        "delete_traffic",
        "delete_files",
        "delete_findings",
        "delete_llm_records",
    )

    def delete(self, id: ID, data: Mapping[str, Any] | None = None, /, **flags: bool) -> Any:
        """Delete a task.

        Each flag also removes that kind of data the task produced:
        ``delete_assets``, ``delete_traffic``, ``delete_files``,
        ``delete_findings`` and ``delete_llm_records``. All default to ``False``.
        """
        unknown = set(flags) - set(self._DELETE_FLAGS)
        if unknown:
            raise TypeError(f"unknown delete option: {', '.join(sorted(unknown))}")
        body = {**dict.fromkeys(self._DELETE_FLAGS, False), **(data or {}), **flags}
        return super().delete(id, body)

    def control(self, id: ID, action: str) -> Any:
        """``action`` is ``pause``, ``resume`` or ``resume_planning``."""
        return self.action("control", id, action=action)

    def pause(self, id: ID) -> Any:
        return self.control(id, "pause")

    def resume(self, id: ID) -> Any:
        return self.control(id, "resume")

    def extend(self, id: ID, seconds: int) -> Any:
        """Add ``seconds`` to the task's deadline."""
        return self.action("extend", id, seconds=seconds)

    def archive(self, id: ID) -> Any:
        return self.action("archive", id)

    def set_llm(
        self,
        id: ID,
        profile_ids: list[int],
        *,
        active_profile_id: int | None = None,
        rotate: bool | None = None,
    ) -> Any:
        """Set the ordered LLM profile chain. ``rotate=None`` keeps the current switch."""
        body: dict[str, Any] = {"llm_profile_ids": profile_ids, "active_llm_profile_id": active_profile_id}
        if rotate is not None:
            body["llm_rotate"] = rotate
        return self.action("llm", id, body)

    def set_category(self, id: ID, category_id: int | None) -> Any:
        """Move the task into a category, or out of one with ``None``."""
        return self.action("category", id, category_id=category_id)

    def _nested(self, name: str, task_id: ID) -> Collection:
        return Collection(self._client, SPECS[name], task_id)

    def goals(self, task_id: ID) -> Collection:
        return self._nested("task-goals", task_id)

    def constraints(self, task_id: ID) -> Collection:
        return self._nested("task-constraints", task_id)

    def scope(self, task_id: ID) -> Collection:
        return self._nested("task-scope", task_id)

    def credentials(self, task_id: ID) -> Collection:
        return self._nested("task-credentials", task_id)

    def intercept_rules(self, task_id: ID) -> Collection:
        return self._nested("task-intercept-rules", task_id)

    def attach_assets(self, task_id: ID, asset_ids: list[int], source_summary: str = "") -> Any:
        """Attach existing assets to the task."""
        path = self._path("/tasks/{id}/assets", task_id)
        return self._client.post(path, {"asset_ids": asset_ids, "source_summary": source_summary})

    def detach_asset(self, task_id: ID, asset_id: ID) -> Any:
        path = self._path("/tasks/{id}/assets", task_id) + f"/{quote(str(asset_id), safe='')}"
        return self._client.delete(path)


class TaskArchives(Collection):
    def restore(self, id: ID) -> Any:
        return self.action("restore", id)


class Assets(Collection):
    """The asset graph. Assets are created and deleted in batches."""

    def list(
        self,
        *,
        type: str | None = None,
        dsl: str | None = None,
        task_id: ID | None = None,
        company_id: ID | None = None,
        limit: int = 50,
        offset: int = 0,
        **params: Any,
    ) -> Any:
        """One page of assets. ``dsl`` is an ARTEX asset search expression."""
        return super().list(
            type=type, dsl=dsl, task_id=task_id, company_id=company_id, limit=limit, offset=offset, **params
        )

    def iter(self, *, page_size: int = 200, **filters: Any) -> Iterator[dict[str, Any]]:
        """Yield every matching asset, fetching page after page."""
        offset = 0
        while True:
            page = self.list_raw(**filters, limit=page_size, offset=offset) or {}
            assets = page.get("assets") or []
            yield from assets
            offset += len(assets)
            if not assets or offset >= (page.get("total") or 0):
                return

    def create(
        self,
        assets: Mapping[str, Any] | list[Mapping[str, Any]] | None = None,
        /,
        *,
        task_id: ID | None = None,
        **fields: Any,
    ) -> Any:
        """Insert one asset or a list of them.

        Each asset is a mapping with a ``type`` (``root_domain``, ``subdomain``,
        ``ip``, ``app``, ``service`` or ``endpoint``) and that type's fields.
        Keyword fields describe a single asset:
        ``create(type="root_domain", domain="example.com")``.

        The server answers 200 even when it rejects an entry: check ``errors``
        in the result, which lists each rejected entry by its index.
        """
        if assets is None:
            batch = [dict(fields)]
        elif isinstance(assets, Mapping):
            batch = [{**assets, **fields}]
        else:
            if fields:
                raise ValueError("keyword fields describe one asset; pass them inside the list instead")
            batch = [dict(a) for a in assets]
        body: dict[str, Any] = {"assets": batch}
        if task_id is not None:
            body["task_id"] = int(task_id)
        return self._client.post(self._path(self.spec.path), body)

    def delete(self, *ids: ID | list[ID]) -> Any:  # type: ignore[override]
        """Delete assets by id: ``delete(1, 2)`` or ``delete([1, 2])``."""
        flat: list[int] = []
        for entry in ids:
            flat.extend(int(i) for i in entry) if isinstance(entry, (list, tuple, set)) else flat.append(
                int(entry)
            )
        if not flat:
            raise ValueError("no asset ids given")
        return self._client.delete(self._path(self.spec.path), {"ids": flat})

    def counts(self, task_id: ID | None = None) -> Any:
        return self.action("counts", task_id=task_id)


class Companies(Collection):
    def set_scope(
        self, id: ID, scope: list[Mapping[str, Any]], *, reason: str = "", reset: bool = False
    ) -> Any:
        """Add scope rules, or replace the whole scope with ``reset=True``."""
        return self.update(id, scope=scope, reason=reason, reset=reset)

    def delete(  # type: ignore[override]
        self, id: ID, data: Mapping[str, Any] | None = None, /, *, delete_assets: bool = False
    ) -> Any:
        """Delete a company, and with ``delete_assets`` the assets it owns."""
        return super().delete(id, data, delete_assets=delete_assets)


class Findings(Collection):
    def list(self, *, task: ID | None = None, company: ID | None = None, **params: Any) -> Any:
        """List findings. Pass ``page`` and ``limit`` for a paginated response."""
        return super().list(task=task, company=company, **params)

    def set_status(self, id: ID, status: str) -> Any:
        return self.update(id, status=status)

    def set_severity(self, id: ID, severity: str) -> Any:
        return self.update(id, severity=severity)

    def retest(self, id: ID, **fields: Any) -> Any:
        return self.action("retest", id, **fields)

    def stats(self, company: ID | None = None) -> Any:
        return self.action("stats", company=company)

    def export(
        self, format: str = "json", scope: str = "all", *, ids: list[ID] | None = None, **filters: Any
    ):
        """Export findings as ``md-single``, ``md-zip``, ``csv`` or ``json``.

        ``scope`` is ``all``, ``filtered`` (with filter keywords) or ``selected``
        (with ``ids``). Returns the raw :class:`~artex_client.client.Response`.
        """
        params: dict[str, Any] = {"format": format, "scope": scope, **filters}
        if ids:
            params["ids"] = ",".join(str(i) for i in ids)
        response: Response = self._client.request("GET", f"{self.spec.path}/export", params=params, raw=True)
        return response

    def import_files(self, files: list[Any], company_id: ID | None = None) -> Any:
        """Import findings from Markdown exports (ARTEX070).

        Each entry of ``files`` is a path on disk or a ``(filename, content)``
        pair. WAFIR rules that travel with a finding are imported with it.
        """
        self._check_flavor(ARTEX070, "findings import")
        return self._client.upload(f"{self.spec.path}/import", files, params={"company_id": company_id})

    def retest_chain(self, id: ID, notes: str = "") -> Any:
        """Retest a finding after the findings its credential came from (ARTEX070)."""
        return self.action("retest-chain", id, notes=notes)

    def bulk_delete(self, ids: list[ID]) -> Any:
        """Delete several findings at once (ARTEX070)."""
        return self.action("bulk-delete", ids=[int(i) for i in ids])

    def set_affected_party(self, ids: list[ID], affected_party: str) -> Any:
        """Mark findings as affecting ``self``, ``external`` or ``unknown`` (ARTEX070)."""
        return self.action("bulk-affected-party", ids=[int(i) for i in ids], affected_party=affected_party)

    def wafir(self, id: ID) -> Any:
        """The WAFIR rules of a finding (ARTEX070)."""
        return self.action("wafir", id)

    def generate_wafir(self, id: ID) -> Any:
        """Synthesize a WAFIR rule for a finding (ARTEX070)."""
        return self.action("generate-wafir", id)


class Retests(Collection):
    """The retest queue of ARTEX070."""

    def pause(self) -> Any:
        return self.action("pause")

    def resume(self) -> Any:
        return self.action("resume")

    def cancel_pending(self) -> Any:
        return self.action("cancel-pending")

    def start_batch(self, finding_ids: list[ID], notes: str = "") -> Any:
        """Queue retests for several findings as one tracked batch."""
        batches = self._client.collection("retest-batches")
        return batches.create(finding_ids=[int(i) for i in finding_ids], notes=notes)


class Users(Collection):
    """Users of ARTEX070. Every call needs the ``manager`` role."""

    def set_password(self, id: ID, password: str) -> Any:
        return self.action("set-password", id, password=password)

    def sessions(self, user_id: ID) -> Collection:
        """The sessions of one user: ``list()`` them, ``delete(sid)`` to revoke one."""
        return Collection(self._client, SPECS["user-sessions"], user_id)


class Conversations(Collection):
    def send(self, id: ID, message: str, attachments: list[Any] | None = None) -> Any:
        """Send a message to the conversation's agent."""
        return self.action("send", id, message=message, attachments=attachments or [])

    def messages(self, id: ID, since: int = 0) -> Any:
        return self.action("messages", id, since=since)

    def stop(self, id: ID) -> Any:
        return self.action("stop", id)


class Agents(Collection):
    def triggers(self, agent_key: ID | None = None) -> Collection:
        """Triggers of an agent. Updating or deleting a trigger needs no agent key."""
        return Collection(self._client, SPECS["agent-triggers"], agent_key)


class LLMProfiles(Collection):
    def activate(self, id: ID) -> Any:
        """Make this profile the default one."""
        return self.action("activate", None, id=int(id))


class MCPServers(Collection):
    def tools(self, id: ID) -> Any:
        return self.action("tools", id)

    def refresh(self, id: ID) -> Any:
        return self.action("refresh", id)


class Skills(Collection):
    """Skills and the files inside them."""

    def _file_path(self, name: ID, file: str) -> str:
        return f"/skills/{quote(str(name), safe='')}/files/{quote(file.lstrip('/'), safe='/')}"

    def files(self, name: ID) -> list[str]:
        return (self.action("files", name) or {}).get("files") or []

    def read_file(self, name: ID, file: str) -> str:
        return (self._client.get(self._file_path(name, file)) or {}).get("content", "")

    def write_file(self, name: ID, file: str, content: str) -> Any:
        return self._client.put(self._file_path(name, file), {"content": content})

    def delete_file(self, name: ID, file: str) -> Any:
        return self._client.delete(self._file_path(name, file))


class Settings:
    """The server's settings, a single document that is read and patched."""

    def __init__(self, client: ArtexClient) -> None:
        self._client = client

    def get(self) -> dict[str, Any]:
        return self._client.get("/settings")

    def update(self, data: Mapping[str, Any] | None = None, /, **fields: Any) -> dict[str, Any]:
        """Change the given settings and leave the rest as they are."""
        return self._client.put("/settings", _body(data, fields))


class _Artex070Only:
    """Base of the ARTEX070 features that are not lists of entries."""

    name = ""

    def __init__(self, client: ArtexClient) -> None:
        self._client = client

    def _check(self) -> None:
        if self._client.flavor != ARTEX070:
            raise UnsupportedOperationError(
                f"{self.name} is only available on {FLAVOR_NAMES[ARTEX070]}; "
                f"this server is {FLAVOR_NAMES[self._client.flavor]}"
            )


class Backups(_Artex070Only):
    """Database backups of ARTEX070: start one, wait for it, download it, restore one."""

    name = "backups"

    def start(self) -> dict[str, Any]:
        """Start an export. Returns the job; poll :meth:`status` until ``state`` is ``ready``."""
        self._check()
        return self._client.post("/db-backups")

    def status(self, id: ID) -> dict[str, Any]:
        self._check()
        return self._client.get(f"/db-backups/{quote(str(id), safe='')}")

    def download(self, id: ID) -> bytes:
        """The dump of a job that is ``ready``."""
        self._check()
        response: Response = self._client.request(
            "GET", f"/db-backups/{quote(str(id), safe='')}/download", raw=True
        )
        return response.content

    def restore(self, file: Any) -> dict[str, Any]:
        """Restore the database from a dump. This replaces the server's data.

        ``file`` is a path on disk or a ``(filename, content)`` pair.
        """
        self._check()
        return self._client.upload("/db-backups/restore", [file])


class SSO(_Artex070Only):
    """The single sign-on (OIDC) settings of ARTEX070. Needs the ``manager`` role."""

    name = "sso"

    def get(self) -> dict[str, Any]:
        self._check()
        return self._client.get("/settings/oidc")

    def update(self, data: Mapping[str, Any] | None = None, /, **fields: Any) -> dict[str, Any]:
        """Change ``enabled``, ``enforce``, ``tenant_id``, ``client_id`` or ``client_secret``."""
        self._check()
        return self._client.put("/settings/oidc", _body(data, fields))

    def test(self) -> dict[str, Any]:
        """Check that the saved provider answers."""
        self._check()
        return self._client.post("/settings/oidc/test", {})


class Workspace:
    """Files in the server's workspace directory."""

    def __init__(self, client: ArtexClient) -> None:
        self._client = client

    def list(self, path: str = "") -> Any:
        return self._client.get("/workspace/list", path=path)

    def read(self, path: str) -> Any:
        """Read a text file: ``{"content": ..., ...}``."""
        return self._client.get("/workspace/read", path=path)

    def write(self, path: str, content: str) -> Any:
        """Create or overwrite a text file."""
        return self._client.post("/workspace/write", {"path": path, "content": content})

    def mkdir(self, path: str) -> Any:
        return self._client.post("/workspace/mkdir", {"path": path})

    def delete(self, path: str) -> Any:
        return self._client.request("DELETE", "/workspace/delete", params={"path": path})

    def upload(self, directory: str, files: list[Any]) -> Any:
        """Upload files (paths or ``(filename, bytes)`` pairs) into ``directory``."""
        return self._client.upload("/workspace/upload", files, params={"path": directory})

    def download(self, path: str) -> bytes:
        response: Response = self._client.request(
            "GET", "/workspace/download", params={"path": path}, raw=True
        )
        return response.content
