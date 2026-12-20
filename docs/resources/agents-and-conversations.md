---
label: Agents and conversations
icon: hubot
order: 400
---

# Agents and conversations

!!!
The field names in the examples on this page show the pattern of a call. The ARTEX server
defines which fields and values each resource takes. To see the current shape, read an
existing entry, for example with `artex-cli agents get recon`.
!!!

## Agents

An agent definition is identified by its `key`, a short name such as `recon`, not by a
number.

```python
client.agents.list()
client.agents.get("recon")
client.agents.create(key="triage", name="Triage")
client.agents.update("triage", name="Triage (night shift)")
client.agents.delete("triage")
```

### Prompts and configuration

| Action | What it does |
| --- | --- |
| `prompts` | List the agent's prompt versions. |
| `set-prompt` | Save a new prompt: `template` and an optional `note`. |
| `reset-prompt` | Restore the default prompt. |
| `config` | Set model and runtime options. |
| `visibility` | Show which MCP servers and skills the agent can see. |

```python
client.agents.action("prompts", "recon")
client.agents.action("set-prompt", "recon", template="...", note="tighter scope rules")
client.agents.action("reset-prompt", "recon")
client.agents.action("visibility", "recon")
```

### Triggers

A trigger wakes an agent, for example on an interval. Triggers belong to an agent:

```python
triggers = client.agents.triggers("recon")
trigger = triggers.create(interval_sec=600)
triggers.list()
```

A trigger is updated and deleted by its own id, so those two calls need no agent key:

```python
client.agents.triggers().update(trigger["id"], interval_sec=900)
client.agents.triggers().delete(trigger["id"])
```

```bash
artex-cli agent-triggers list --agent recon
artex-cli agent-triggers create --agent recon -s interval_sec=600
artex-cli agent-triggers update 2 -s interval_sec=900
```

## Conversations

A conversation is a chat with an agent.

```python
conversation = client.conversations.create(title="Scoping questions")
client.conversations.list()
client.conversations.update(conversation["id"], title="Scoping: Acme")
client.conversations.delete(conversation["id"])
```

### Messages

```python
client.conversations.send(conversation["id"], "Summarise what we know about acme.example")
client.conversations.messages(conversation["id"])            # every message
client.conversations.messages(conversation["id"], since=42)  # only those after a cursor
client.conversations.stop(conversation["id"])                # stop the running turn
```

`send` returns once the server has accepted the message. The agent answers in its own time,
so poll `messages` with the last cursor you saw:

```python
import time

cursor = 0
client.conversations.send(cid, "List the open findings for task 3")
while True:
    result = client.conversations.messages(cid, since=cursor)
    ...  # handle the new messages and advance the cursor
    time.sleep(2)
```

The shape of the messages response, including how it names the cursor, is defined by the
ARTEX server. Print one response to see it.

```bash
artex-cli conversations action send 5 -s message="Summarise task 3"
artex-cli conversations action messages 5 -s since=0
```
