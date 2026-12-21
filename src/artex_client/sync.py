"""Copy configuration from one ARTEX instance to another.

:func:`plan` compares two instances and returns the changes that would make the
target match the source; :func:`apply` carries them out::

    changes = sync.plan(source, target)
    sync.apply(target, changes)

Ids differ between instances, so entries are matched by what names them: a rule
by its name, an asset rule by its kind and pattern.

Some kinds hold secrets: LLM profiles, MCP servers, notification channels, the
proxy pool and custom tools. The API never returns a stored secret, so these
are left out unless asked for (``select_kinds(secrets=True)``), and are then
copied *without* their secrets: a new entry arrives without its key and a
secret the target already has is kept. :attr:`Change.withheld` names what was
not copied.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .errors import ArtexError

if TYPE_CHECKING:
    from .client import ArtexClient

SETTINGS = "settings"
SKILLS = "skills"

#: What the API sends in place of a stored secret, alone or followed by a hint.
MASK = "__masked__"

#: Settings that mean the same on every instance. Secrets (search keys, proxies),
#: ``triage_profile_id`` (an id of this instance), ``python_interpreter`` (a path on
#: this host) and ``notify_public_base_url`` (this instance's own address) are not copied.
SETTINGS_KEYS: tuple[str, ...] = (
    "traffic_capture",
    "traffic_retention_days",
    "agent_traffic_binding",
    "triage_min_confidence",
    "llm_record",
    "web_search_enabled",
    "web_search_backend",
    "workers",
    "task_concurrency_enabled",
    "task_concurrency_limit",
    "llm_pool_enabled",
    "llm_pool_bind_fallback",
    "constraints_inject_planner",
    "constraints_inject_worker",
    "noa_compaction",
    "notify_enabled",
    "notify_digest_interval_min",
    "notify_summary_max_runes",
    "notify_assets_max_shown",
    "noise_profile",
)

_SERVER_FIELDS = frozenset({"id", "created_at", "updated_at"})


class SyncError(ArtexError):
    """The sync cannot be planned as asked."""


@dataclass(frozen=True, slots=True)
class SyncKind:
    """One kind of configuration and how its entries are matched and written."""

    name: str  # the resource name in ``resources.SPECS``, or "settings"
    help: str
    key: tuple[str, ...] = ("name",)
    fields: tuple[str, ...] = ()  # what is copied; empty: all the entry has, less ``ignore``
    ignore: tuple[str, ...] = ()  # what the server works out itself
    partial: bool = False  # the update route takes only the changed fields
    secrets: bool = False  # entries hold secrets the API does not return
    needs: str = ""  # a secret without which an entry cannot be created


_KIND_LIST: tuple[SyncKind, ...] = (
    SyncKind(SETTINGS, "Server settings that are not secrets and not tied to one instance"),
    SyncKind("task-categories", "Task categories", fields=("name",), partial=True),
    SyncKind(
        "task-templates",
        "Task templates, with their category matched by name",
        fields=("name", "description", "goal", "category", "intercept_rules"),
        partial=True,
    ),
    SyncKind(
        "intercept-rules",
        "Command interception (approval) rules",
        fields=(
            "name",
            "enabled",
            "priority",
            "match_target",
            "match_type",
            "pattern",
            "action",
            "message",
            "timeout_enabled",
            "timeout_seconds",
            "timeout_action",
        ),
    ),
    SyncKind(
        "asset-intercept-rules",
        "Global asset interception rules (built-in ones are left alone)",
        key=("kind", "pattern"),
        fields=("enabled", "kind", "pattern", "note"),
    ),
    SyncKind(
        "rewrite-rules",
        "Traffic rewrite rules",
        fields=("name", "enabled", "phase", "priority", "matchers", "actions", "note"),
    ),
    SyncKind(
        "traffic-hooks",
        "Traffic tamper hooks",
        fields=("name", "enabled", "phase", "priority", "matchers", "source", "note"),
    ),
    SyncKind(SKILLS, "Agent skills and their text files", fields=("files",)),
    SyncKind(
        "llm-profiles",
        "LLM profiles, without API key, proxy and custom headers",
        ignore=("is_default", "api_key_hint"),
        secrets=True,
    ),
    SyncKind(
        "mcp-servers",
        "MCP servers, without their env values",
        ignore=("last_connect_at", "last_connect_ok", "last_connect_err", "tools"),
        secrets=True,
    ),
    SyncKind(
        "notify-channels",
        "Notification channels, without webhook addresses and tokens",
        ignore=("secret_keys",),
        partial=True,
        secrets=True,
    ),
    SyncKind(
        "proxy-pool",
        "Proxy pool entries the target already has (label and on/off only)",
        key=("label",),
        fields=("label", "enabled", "address"),
        partial=True,
        secrets=True,
        needs="address",
    ),
    SyncKind(
        "custom-tools",
        "Custom tools, without header values, proxy and body of HTTP tools",
        key=("key",),
        fields=("key", "description", "schema", "agents", "enabled", "kind", "exec", "deferred"),
        secrets=True,
    ),
)

KINDS: dict[str, SyncKind] = {kind.name: kind for kind in _KIND_LIST}


@dataclass(slots=True)
class Change:
    """One step of a sync: create, update or delete an entry, or skip it."""

    kind: str
    action: str  # "create" | "update" | "delete" | "skip"
    key: str
    fields: dict[str, Any] = field(default_factory=dict)  # what changes on the target
    body: dict[str, Any] = field(default_factory=dict, repr=False)  # the entry as it should be
    id: Any = None  # the entry's id on the target
    withheld: list[str] = field(default_factory=list)  # secrets of the entry that are not copied
    note: str = ""
    error: str = ""

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind, "action": self.action, "key": self.key}
        if self.fields:
            out["fields"] = {"files": _summary(self)} if self.kind == SKILLS else self.fields
        for name in ("withheld", "note", "error"):
            if getattr(self, name):
                out[name] = getattr(self, name)
        return out

    def describe(self) -> str:
        """One line for a person, such as ``update intercept-rules "rm -rf" (enabled, action)``."""
        text = f"{self.action:<6} {self.kind}"
        if self.kind != SETTINGS:
            text += f" {json.dumps(self.key, ensure_ascii=False)}"
        if self.action == "update" and self.fields:
            if self.kind == SETTINGS:
                pairs = (f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in self.fields.items())
                text += " " + ", ".join(pairs)
            else:
                text += f" ({', '.join(_summary(self))})"
        notes = [self.note] if self.note else []
        if self.withheld and self.action == "create":
            notes.insert(0, f"WITHOUT {', '.join(self.withheld)}")
        if notes:
            text += ": " + "; ".join(notes)
        if self.error:
            text += f": FAILED: {self.error}"
        return text


def _summary(change: Change) -> Any:
    """What a change touches. For a skill, the paths of its files and not their contents."""
    if change.kind != SKILLS:
        return change.fields
    paths = sorted(change.fields.get("files", {}))
    return paths + [f"delete {path}" for path in change.body.get("delete", ())]


def select_kinds(
    only: Iterable[str] | None = None, skip: Iterable[str] | None = None, *, secrets: bool = False
) -> list[SyncKind]:
    """The kinds to sync, in the order they must be written.

    The kinds that hold secrets are left out unless ``secrets`` is true or
    ``only`` names them.
    """
    only, skip = list(only or ()), list(skip or ())
    for name in (*only, *skip):
        if name not in KINDS:
            raise SyncError(f"unknown kind {name!r} (known: {', '.join(KINDS)})")
    return [
        kind
        for kind in _KIND_LIST
        if (kind.name in only if only else secrets or not kind.secrets) and kind.name not in skip
    ]


def _norm(value: Any) -> str:
    return " ".join(str(value).split()).casefold()


def _same(a: Any, b: Any) -> bool:
    # null, "" and an empty list are how the API spells "nothing" in different places.
    if a in (None, "", [], {}) and b in (None, "", [], {}):
        return True
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _masked(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(MASK)


def _clean(value: Any) -> Any:
    """An entry without the ``*_set`` flags that only say a secret is stored."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if not k.endswith("_set")}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _without_secrets(value: Any, existing: Any, path: str, withheld: list[str]) -> Any:
    """``value`` as it can be written to the target.

    A masked value stands for a secret the source did not send. Its place is
    taken by what the target has there (its own placeholder, which the server
    reads as "keep"), or by nothing. ``withheld`` collects where that happened.
    """
    if isinstance(value, dict):
        existing = existing if isinstance(existing, dict) else {}
        out: dict[str, Any] = {}
        for key, item in value.items():
            if key.endswith("_set"):
                continue
            if _masked(item):
                withheld.append(f"{path}{key}")
                if key in existing:
                    out[key] = existing[key]
            else:
                out[key] = _without_secrets(item, existing.get(key), f"{path}{key}.", withheld)
        return out
    if isinstance(value, list):
        return [_without_secrets(item, None, path, withheld) for item in value]
    return value


def _skill_files(client: ArtexClient, row: dict[str, Any]) -> tuple[dict[str, str], int]:
    """The text files of a skill by path, and how many files are not text."""
    files: dict[str, str] = {}
    binary = 0
    for path in row.get("files") or ():
        if str(path).endswith("/"):
            continue
        content = client.skills.read_file(row["name"], path)
        if "\ufffd" in content or "\x00" in content:
            binary += 1  # JSON cannot carry it intact
        else:
            files[path] = content
    return files, binary


def _entries(client: ArtexClient, kind: SyncKind) -> list[dict[str, Any]]:
    """The entries of one kind, in the shape they are compared and written in."""
    rows = client.collection(kind.name).list()
    rows = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
    if kind.name == "asset-intercept-rules":
        rows = [row for row in rows if not row.get("builtin")]
    if kind.name == "custom-tools":
        rows = [row for row in rows if not row.get("system") and row.get("kind") != "builtin"]
    if kind.name == "task-templates":
        names = {c.get("id"): c.get("name") for c in _entries(client, KINDS["task-categories"])}
        rows = [{**row, "category": names.get(row.get("category_id"))} for row in rows]
    if kind.name == SKILLS:
        loaded = []
        for row in rows:
            files, binary = _skill_files(client, row)
            loaded.append({**row, "files": files, "binary": binary})
        rows = loaded
    return rows


def _index(rows: list[dict[str, Any]], kind: SyncKind) -> tuple[dict[tuple, dict[str, Any]], set[tuple]]:
    """Entries by key, and the keys that more than one entry has."""
    found: dict[tuple, dict[str, Any]] = {}
    repeated: set[tuple] = set()
    for row in rows:
        key = tuple(_norm(row.get(part, "")) for part in kind.key)
        if key in found:
            repeated.add(key)
        found[key] = row
    return found, repeated


def _label(row: dict[str, Any], kind: SyncKind) -> str:
    return " ".join(str(row.get(part, "")) for part in kind.key)


def _body(row: dict[str, Any], kind: SyncKind, existing: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """What to write for a source entry, and which of its secrets are not in it."""
    names = kind.fields or tuple(k for k in row if k not in _SERVER_FIELDS and k not in kind.ignore)
    body = {name: row.get(name) for name in names}
    withheld: list[str] = []
    if kind.secrets:
        body = _without_secrets(body, existing, "", withheld)
        # An LLM profile's key and headers are not even listed masked, only flagged.
        if row.get("api_key_hint"):
            withheld.append("api_key")
        if row.get("custom_headers_set"):
            withheld.append("custom_headers")
    return body, withheld


def _sensitive_rule(body: dict[str, Any]) -> bool:
    """Whether a rewrite rule has an action whose value the source keeps to itself.

    An update keeps the value the target has stored, but the server will not
    create a rule with a sensitive action and no value.
    """
    actions = body.get("actions")
    return isinstance(actions, list) and any(isinstance(a, dict) and a.get("value_set") for a in actions)


def _plan_settings(source: ArtexClient, target: ArtexClient) -> list[Change]:
    ours, theirs = source.settings.get(), target.settings.get()
    changed = {
        key: ours[key]
        for key in SETTINGS_KEYS
        if key in ours and key in theirs and not _same(ours[key], theirs[key])
    }
    return [Change(SETTINGS, "update", SETTINGS, fields=changed, body=changed)] if changed else []


def _plan_skill(row: dict[str, Any], existing: dict[str, Any] | None, prune: bool) -> Change | None:
    name = row["name"]
    note = f"{row['binary']} file(s) that are not text are left out" if row.get("binary") else ""
    if existing is None:
        meta = {k: row[k] for k in ("description", "license", "compatibility", "mcps") if row.get(k)}
        body = {"name": name, **meta, "files": row["files"]}
        return Change(SKILLS, "create", name, fields={"files": row["files"]}, body=body, note=note)
    changed = {p: c for p, c in row["files"].items() if existing["files"].get(p) != c}
    extra = sorted(set(existing["files"]) - set(row["files"])) if prune else []
    if not changed and not extra:
        return None
    return Change(
        SKILLS, "update", name, fields={"files": changed}, body={"delete": extra}, id=name, note=note
    )


def _plan_kind(source: ArtexClient, target: ArtexClient, kind: SyncKind, prune: bool) -> list[Change]:
    ours, ours_repeated = _index(_entries(source, kind), kind)
    theirs, theirs_repeated = _index(_entries(target, kind), kind)
    id_field = "name" if kind.name == SKILLS else kind.key[0] if kind.name == "custom-tools" else "id"
    changes: list[Change] = []
    for key, row in ours.items():
        label = _label(row, kind)
        existing = theirs.get(key)
        if key in ours_repeated or key in theirs_repeated:
            side = "source" if key in ours_repeated else "target"
            changes.append(
                Change(kind.name, "skip", label, note=f"more than one entry has this name on the {side}")
            )
            continue
        if kind.name == SKILLS:
            change = _plan_skill(row, existing, prune)
            changes += [change] if change else []
            continue
        body, withheld = _body(row, kind, existing or {})
        if existing is None:
            if _sensitive_rule(body):
                note = "it holds a sensitive value the API does not return; create it on the target by hand"
                changes.append(Change(kind.name, "skip", label, note=note))
            elif kind.needs in withheld:
                note = f"its {kind.needs} is a secret the API does not return; add it on the target by hand"
                changes.append(Change(kind.name, "skip", label, note=note))
            else:
                changes.append(Change(kind.name, "create", label, fields=body, body=body, withheld=withheld))
            continue
        current = _clean(existing)
        changed = {k: v for k, v in body.items() if not _same(v, current.get(k))}
        if changed:
            changes.append(
                Change(
                    kind.name,
                    "update",
                    label,
                    fields=changed,
                    body=body,
                    id=existing.get(id_field),
                    withheld=withheld,
                )
            )
    if prune:
        for key, row in theirs.items():
            if key not in ours and key not in theirs_repeated:
                changes.append(Change(kind.name, "delete", _label(row, kind), id=row.get(id_field)))
    return changes


def plan(
    source: ArtexClient,
    target: ArtexClient,
    kinds: Sequence[SyncKind] | None = None,
    *,
    prune: bool = False,
) -> list[Change]:
    """Work out what must change on ``target`` to match ``source``. Changes nothing.

    ``kinds`` defaults to :func:`select_kinds`, which leaves out the kinds that
    hold secrets. With ``prune``, entries that exist only on the target are
    deleted too. Deletions come last, in reverse order, so a template goes
    before its category.
    """
    writes: list[Change] = []
    deletes: list[Change] = []
    for kind in kinds if kinds is not None else select_kinds():
        found = (
            _plan_settings(source, target)
            if kind.name == SETTINGS
            else _plan_kind(source, target, kind, prune)
        )
        writes += [c for c in found if c.action != "delete"]
        deletes = [c for c in found if c.action == "delete"] + deletes
    return writes + deletes


def _write_skill(target: ArtexClient, change: Change) -> None:
    name = change.key
    if change.action == "create":
        meta = {k: v for k, v in change.body.items() if k not in ("files", "delete")}
        # The server wants a description; the skill's own SKILL.md replaces the scaffold right after.
        target.skills.create({"description": name, **meta})
    for path, content in change.fields.get("files", {}).items():
        target.skills.write_file(name, path, content)
    for path in change.body.get("delete", ()):
        target.skills.delete_file(name, path)


def _write(target: ArtexClient, change: Change) -> None:
    if change.kind == SETTINGS:
        target.settings.update(change.body)
        return
    kind = KINDS[change.kind]
    collection = target.collection(kind.name)
    if change.action == "delete":
        collection.delete(change.id)
        return
    if kind.name == SKILLS:
        _write_skill(target, change)
        return
    body = dict(change.body if change.action == "create" or not kind.partial else change.fields)
    if "category" in body:
        # A template names its category by id, and ids differ between instances.
        name = body.pop("category")
        ids = {_norm(c.get("name", "")): c.get("id") for c in _entries(target, KINDS["task-categories"])}
        body["category_id"] = ids.get(_norm(name)) if name else None
        if name and body["category_id"] is None:
            change.note = f"category {name!r} does not exist on the target; left without one"
    if change.action == "create":
        collection.create(body)
    else:
        collection.update(change.id, body, merge=False)


def apply(target: ArtexClient, changes: Iterable[Change]) -> list[Change]:
    """Carry out the changes on ``target``.

    A change that fails is recorded in its ``error`` and the rest still run.
    Returns the changes that failed.
    """
    failed: list[Change] = []
    # A new MCP server is connected to before the server answers, which can take a while.
    timeout, target.timeout = target.timeout, max(target.timeout, 60.0)
    try:
        for change in changes:
            if change.action == "skip":
                continue
            try:
                _write(target, change)
            except ArtexError as exc:
                status = getattr(exc, "status", None)
                message = getattr(exc, "message", None) or str(exc)
                change.error = f"error {status}: {message}" if status else message
                failed.append(change)
    finally:
        target.timeout = timeout
    return failed
