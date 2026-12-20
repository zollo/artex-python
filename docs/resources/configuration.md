---
label: Platform configuration
icon: gear
order: 300
---

# Platform configuration

These resources configure what agents can use: models, MCP servers, skills, tools,
notifications and outbound proxies.

## LLM profiles

A profile describes one LLM provider endpoint and model.

```python
client.llm_profiles.list()
profile = client.llm_profiles.create(
    name="primary",
    base_url="https://llm.example/v1",
    model="...",
    api_key="...",
)
client.llm_profiles.update(profile["id"], model="...")
client.llm_profiles.activate(profile["id"])     # make it the default profile
client.llm_profiles.delete(profile["id"])
```

!!!
The server rejects a `base_url` that does not resolve or that points at a loopback address.
!!!

Updates use the save style: your fields are merged into the current profile first, and the
API key is kept, because the server masks it in listings and keeps the stored value when it
gets the mask back. See [How updates behave](../library/updates.md).

A task can use an ordered chain of profiles:

```python
client.tasks.set_llm(3, [profile["id"], 5], rotate=True)
```

## MCP servers

```python
client.mcp_servers.list()
server = client.mcp_servers.create(name="scanner", url="https://mcp.example/sse")
client.mcp_servers.update(server["id"], enabled=False)
client.mcp_servers.tools(server["id"])      # the cached tool list
client.mcp_servers.refresh(server["id"])    # reconnect and rediscover tools
client.mcp_servers.delete(server["id"])
```

MCP servers use the save style too.

## Skills

A skill is identified by its `name` and contains files.

```python
client.skills.list()
client.skills.create(name="recon", description="Passive reconnaissance")
client.skills.update("recon", description="Passive and active reconnaissance")

client.skills.files("recon")                          # the file names
client.skills.read_file("recon", "SKILL.md")          # the content, as text
client.skills.write_file("recon", "SKILL.md", "# Recon\n")
client.skills.delete_file("recon", "notes/old.md")

client.skills.action("usage", "recon")                # recent calls
client.skills.delete("recon")
```

`update` changes the skill's metadata. Use `write_file` to change its content.

## Custom tools

`client.custom_tools.list()` shows built-in tools as well as custom ones. `create`,
`update` and `delete` act on custom tools only. A tool is identified by its `key`.

```python
client.custom_tools.list()
client.custom_tools.action("test", **definition)     # dry-run a definition
client.custom_tools.create(definition)
client.custom_tools.update("my-tool", description="...")
client.custom_tools.delete("my-tool")
```

Updates use the replace style and are merged for you.

## Notification channels

```python
channel = client.notify_channels.create(name="ops", type="webhook", url="https://hooks.example/artex")
client.notify_channels.action("test", channel["id"])    # send a test notification
client.notify_channels.update(channel["id"], enabled=False)
client.notify_channels.delete(channel["id"])
```

!!!
The server rejects a webhook URL that points at a loopback address.
!!!

## Proxy pool

Outbound proxies that tasks can send traffic through.

```python
entry = client.proxy_pool.create(url="socks5://proxy.example:1080")
client.proxy_pool.action("check", entry["id"])       # probe the proxy
client.proxy_pool.action("activate", entry["id"])    # make it the active proxy
client.proxy_pool.delete(entry["id"])
```

## Field names

The field names in the examples on this page (such as `name`, `url` and `type`) show the
pattern of a call. The server defines which fields each resource takes, and they can change
between ARTEX versions. The quickest way to see the current shape is to read an existing
entry:

```bash
artex-cli llm-profiles list
artex-cli notify-channels get 1
```

## From the command line

```bash
artex-cli llm-profiles list -o table
artex-cli llm-profiles update 4 -s model=another-model
artex-cli llm-profiles action activate -s id=4

artex-cli mcp-servers action refresh 2
artex-cli skills action files recon
artex-cli notify-channels action test 1
artex-cli proxy-pool action check 5
```
