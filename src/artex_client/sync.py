"""Copy configuration from one ARTEX instance to another.

:func:`plan` compares two instances and returns the changes that would make the
target match the source; :func:`apply` carries them out::

    changes = sync.plan(source, target)
    sync.apply(target, changes)

Ids differ between instances, so entries are matched by what names them: a rule
by its name, an asset rule by its kind and pattern. Only configuration the API
returns in full is covered (:data:`KINDS`). LLM profiles, MCP servers,
notification channels, the proxy pool, custom tools and skills are left out:
the API masks their secrets, so a copy would arrive without them.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .errors import APIError, ArtexError

if TYPE_CHECKING:
    from .client import ArtexClient

SETTINGS = "settings"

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


class SyncError(ArtexError):
    """The sync cannot be planned as asked."""


@dataclass(frozen=True, slots=True)
class SyncKind:
    """One kind of configuration and how its entries are matched and written."""

    name: str  # the resource name in ``resources.SPECS``, or "settings"
    help: str
    key: tuple[str, ...] = ("name",)
    fields: tuple[str, ...] = ()
    partial: bool = False  # the update route takes only the changed fields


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
    note: str = ""
    error: str = ""

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind, "action": self.action, "key": self.key}
        if self.fields:
            out["fields"] = self.fields
        for name in ("note", "error"):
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
                text += f" ({', '.join(self.fields)})"
        if self.note:
            text += f": {self.note}"
        if self.error:
            text += f": FAILED: {self.error}"
        return text


def select_kinds(only: Iterable[str] | None = None, skip: Iterable[str] | None = None) -> list[SyncKind]:
    """The kinds to sync, in the order they must be written."""
    only, skip = list(only or ()), list(skip or ())
    for name in (*only, *skip):
        if name not in KINDS:
            raise SyncError(f"unknown kind {name!r} (known: {', '.join(KINDS)})")
    return [kind for kind in _KIND_LIST if (not only or kind.name in only) and kind.name not in skip]


def _norm(value: Any) -> str:
    return " ".join(str(value).split()).casefold()


def _same(a: Any, b: Any) -> bool:
    # null, "" and an empty list are how the API spells "nothing" in different places.
    if a in (None, "", [], {}) and b in (None, "", [], {}):
        return True
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def _entries(client: ArtexClient, kind: SyncKind) -> list[dict[str, Any]]:
    """The entries of one kind, in the shape they are compared and written in."""
    rows = client.collection(kind.name).list()
    rows = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
    if kind.name == "asset-intercept-rules":
        rows = [row for row in rows if not row.get("builtin")]
    if kind.name == "task-templates":
        names = {c.get("id"): c.get("name") for c in _entries(client, KINDS["task-categories"])}
        rows = [{**row, "category": names.get(row.get("category_id"))} for row in rows]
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


def _withheld(body: dict[str, Any]) -> bool:
    """Whether an entry has a value the source keeps to itself.

    A rewrite rule's sensitive action is listed without its value. An update keeps the
    value the target has stored, but there is nothing to create a new rule from.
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


def _plan_kind(source: ArtexClient, target: ArtexClient, kind: SyncKind, prune: bool) -> list[Change]:
    ours, ours_repeated = _index(_entries(source, kind), kind)
    theirs, theirs_repeated = _index(_entries(target, kind), kind)
    changes: list[Change] = []
    for key, row in ours.items():
        label = _label(row, kind)
        body = {name: row.get(name) for name in kind.fields}
        if key in ours_repeated or key in theirs_repeated:
            side = "source" if key in ours_repeated else "target"
            changes.append(
                Change(kind.name, "skip", label, note=f"more than one entry has this name on the {side}")
            )
        elif key not in theirs:
            if _withheld(body):
                note = "it holds a sensitive value the API does not return; create it on the target by hand"
                changes.append(Change(kind.name, "skip", label, note=note))
            else:
                changes.append(Change(kind.name, "create", label, fields=body, body=body))
        else:
            existing = theirs[key]
            changed = {k: v for k, v in body.items() if not _same(v, existing.get(k))}
            if changed:
                changes.append(
                    Change(kind.name, "update", label, fields=changed, body=body, id=existing.get("id"))
                )
    if prune:
        for key, row in theirs.items():
            if key not in ours and key not in theirs_repeated:
                changes.append(Change(kind.name, "delete", _label(row, kind), id=row.get("id")))
    return changes


def plan(
    source: ArtexClient,
    target: ArtexClient,
    kinds: Sequence[SyncKind] | None = None,
    *,
    prune: bool = False,
) -> list[Change]:
    """Work out what must change on ``target`` to match ``source``. Changes nothing.

    With ``prune``, entries that exist only on the target are deleted too.
    Deletions come last, in reverse order, so a template goes before its category.
    """
    writes: list[Change] = []
    deletes: list[Change] = []
    for kind in kinds if kinds is not None else _KIND_LIST:
        found = (
            _plan_settings(source, target)
            if kind.name == SETTINGS
            else _plan_kind(source, target, kind, prune)
        )
        writes += [c for c in found if c.action != "delete"]
        deletes = [c for c in found if c.action == "delete"] + deletes
    return writes + deletes


def _write(target: ArtexClient, change: Change) -> None:
    if change.kind == SETTINGS:
        target.settings.update(change.body)
        return
    kind = KINDS[change.kind]
    collection = target.collection(kind.name)
    if change.action == "delete":
        collection.delete(change.id)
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

    A change the server refuses is recorded in its ``error`` and the rest still run.
    Returns the changes that failed.
    """
    failed: list[Change] = []
    for change in changes:
        if change.action == "skip":
            continue
        try:
            _write(target, change)
        except APIError as exc:
            change.error = f"error {exc.status}: {exc.message}"
            failed.append(change)
    return failed
