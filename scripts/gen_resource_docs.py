"""Write docs/reference/resource-table.md from the resource table in the package.

The page lists every resource the client knows, with its API paths, operations
and actions. It is generated so that it cannot drift from ``resources.SPECS``.

    python scripts/gen_resource_docs.py           # rewrite the page
    python scripts/gen_resource_docs.py --check   # fail if the page is out of date
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from artex_client.resources import FLAVOR_NAMES, SPECS, ResourceSpec  # noqa: E402

TARGET = ROOT / "docs" / "reference" / "resource-table.md"

NESTED = {
    "task-goals": "client.tasks.goals(task_id)",
    "task-constraints": "client.tasks.constraints(task_id)",
    "task-scope": "client.tasks.scope(task_id)",
    "task-credentials": "client.tasks.credentials(task_id)",
    "task-intercept-rules": "client.tasks.intercept_rules(task_id)",
    "agent-triggers": "client.agents.triggers(agent_key)",
    "user-sessions": "client.users.sessions(user_id)",
}

UPDATE_STYLES = {
    "partial": "partial: only the fields you pass are sent",
    "replace": "replace: your fields are merged into the current entry, then the whole entry is sent",
    "upsert": "save: your fields are merged into the current entry, which is posted back with its id",
}

HEADER = """\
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

"""


def accessor(spec: ResourceSpec) -> str:
    return NESTED.get(spec.name) or "client." + spec.name.replace("-", "_")


def routes(spec: ResourceSpec) -> list[tuple[str, str]]:
    item = spec.item_path or f"{spec.path}/{{id}}"
    rows = [("list", f"`GET {spec.path}`")]
    if spec.get == "item":
        rows.append(("get", f"`GET {item}`"))
    elif spec.get == "list":
        rows.append(("get", f"found in the list by `{spec.id_field}`"))
    if spec.create:
        rows.append(("create", f"`{spec.create} {spec.create_path or spec.path}`"))
    if spec.update:
        rows.append(("update", f"`{spec.update} {spec.update_path or item}`"))
    if spec.delete:
        path = spec.path if spec.name == "assets" else item
        rows.append(("delete", f"`{spec.delete} {path}`"))
    return rows


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def render() -> str:
    out = [HEADER]
    out.append("| Resource | Python | Operations |\n| --- | --- | --- |\n")
    for spec in SPECS.values():
        anchor = spec.name
        ops = ", ".join(spec.operations) + (f" ({FLAVOR_NAMES[spec.only]} only)" if spec.only else "")
        out.append(f"| [`{spec.name}`](#{anchor}) | `{accessor(spec)}` | {ops} |\n")
    for spec in SPECS.values():
        out.append(f"\n## {spec.name}\n\n{spec.help}.\n\n")
        if spec.only:
            out.append(f"- Server: {FLAVOR_NAMES[spec.only]} only\n")
        out.append(f"- Python: `{accessor(spec)}`\n")
        cli = f"artex-cli {spec.name}" + (f" --{spec.parent} ID" if spec.parent else "")
        out.append(f"- Command line: `{cli}`\n")
        out.append(f"- Id field: `{spec.id_field}`\n")
        if spec.update:
            out.append(f"- Update style: {UPDATE_STYLES[spec.update_style]}\n")
        out.append("\n| Operation | Route |\n| --- | --- |\n")
        for name, route in routes(spec):
            out.append(f"| {name} | {route} |\n")
        if spec.actions:
            out.append("\n| Action | Route | Notes |\n| --- | --- | --- |\n")
            for name, action in spec.actions.items():
                note = cell(action.help) + (f" ({FLAVOR_NAMES[action.only]} only)" if action.only else "")
                out.append(f"| `{name}` | `{action.method} {action.path}` | {note} |\n")
    return "".join(out)


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        if not TARGET.exists() or TARGET.read_text() != text:
            print(f"{TARGET.relative_to(ROOT)} is out of date; run python scripts/gen_resource_docs.py")
            return 1
        return 0
    TARGET.write_text(text)
    print(f"wrote {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
