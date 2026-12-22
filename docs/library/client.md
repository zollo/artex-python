---
label: The client
icon: plug
order: 500
---

# The client

`ArtexClient` stands for one ARTEX server. It holds the address and session token, sends
requests, and exposes one attribute per resource.

```python
from artex_client import ArtexClient

client = ArtexClient("http://127.0.0.1:8787")
client.login("ARTEX", "your-password")
```

## Constructor

```python
ArtexClient(
    base_url="http://127.0.0.1:8787",
    *,
    token=None,
    timeout=30.0,
    verify=True,
    trust_env=True,
    user_agent=None,
)
```

| Argument | Meaning |
| --- | --- |
| `base_url` | Address of the ARTEX panel. A trailing `/` or `/api` is accepted and ignored. Anything that is not an `http` or `https` URL raises `ValueError`. |
| `token` | A session token from an earlier login. Leave it out and call `login()` to get one. |
| `timeout` | Seconds to wait for a response. Each request can override it. |
| `verify` | `True` verifies TLS certificates with the system store. `False` skips verification. A path names a CA bundle. An `ssl.SSLContext` is used as it is. |
| `trust_env` | Honour `HTTP_PROXY`, `HTTPS_PROXY` and `NO_PROXY`. Pass `False` to ignore them. |
| `user_agent` | The `User-Agent` header. The default is `artex-client/<version>`. |
| `flavor` | `"official"` or `"artex070"`. Leave it out and the client asks the server when it matters. See [Server flavors](../guides/server-flavors.md). |

`ArtexClient.from_env(**kwargs)` builds a client from `ARTEX_URL`, `ARTEX_TOKEN` and `ARTEX_FLAVOR`, and
passes any other keyword argument to the constructor.

## Attributes

`client.base_url`, `client.token`, `client.timeout` and `client.user_agent` are plain
attributes. You can read and set them, for example to store a token between runs.

`repr(client)` shows the address and whether a token is set, never the token itself.

## Resources

| Attribute | Resource |
| --- | --- |
| `client.tasks` | Tasks, with nested goals, constraints, scope, credentials and intercept rules |
| `client.task_categories` | Task categories |
| `client.task_templates` | Reusable task templates |
| `client.task_archives` | Archived tasks |
| `client.assets` | The asset graph |
| `client.companies` | Companies and their scope |
| `client.findings` | Findings |
| `client.conversations` | Chat conversations with an agent |
| `client.agents` | Agent definitions, with nested triggers |
| `client.llm_profiles` | LLM provider profiles |
| `client.mcp_servers` | MCP servers |
| `client.skills` | Agent skills and their files |
| `client.custom_tools` | Custom tools |
| `client.notify_channels` | Notification channels |
| `client.proxy_pool` | Outbound proxies |
| `client.intercept_rules` | Command interception rules |
| `client.asset_intercept_rules` | Global asset interception rules |
| `client.traffic_hooks` | Traffic tamper hooks |
| `client.rewrite_rules` | Traffic rewrite rules |
| `client.settings` | The server's settings document |
| `client.workspace` | Files in the server's workspace |

Each is described in [Working with resources](resources.md) and in the pages under
[Resources](../resources/tasks.md).

### Look a resource up by name

`client.collection(name, parent=None)` returns a resource by its registry name, the same
name the command line uses. This is useful for code that works on any resource.

```python
client.collection("tasks")                  # the same object as client.tasks
client.collection("task-goals", parent=3)   # goals of task 3
client.collection("nope")                   # KeyError, with the known names
```

## Authentication methods

| Method | What it does |
| --- | --- |
| `auth_status()` | Whether the admin password is set: `{"initialized": bool}`. |
| `login(username, password)` | Log in, keep the token on the client and return it. |
| `init_password(password, setup_token)` | Set the first password. Returns the token, or `None`. |
| `change_password(old_password, new_password)` | Change the password. Existing sessions end. |
| `logout()` | Revoke the session and drop the token. |

See [Authentication](../getting-started/authentication.md).

## Server information

| Method | What it does |
| --- | --- |
| `me()` | The logged-in user. The fields differ by [server flavor](../guides/server-flavors.md). |
| `flavor` | `"official"` or `"artex070"`. Detected on first use unless you passed `flavor=`. |
| `detect_flavor()` | Ask the server which ARTEX it is. Needs no login. |
| `health()` | Server version, build and isolation mode. Needs no login. |
| `ready()` | Readiness probe. Raises `ServerError` while the server is not ready. |
| `stats(task=None)` | Dashboard counters, for the active task or for `task`. |
| `set_active_task(task_id)` | Make a task the active one. |

```python
import time
from artex_client import ArtexConnectionError, ServerError


def wait_until_ready(client, attempts=30):
    for _ in range(attempts):
        try:
            client.ready()
            return
        except (ArtexConnectionError, ServerError):
            time.sleep(2)
    raise TimeoutError("ARTEX did not become ready")
```

## Threads and processes

A client keeps no connection open between requests. The only state that changes is
`client.token`, which `login` and `logout` set. Sharing one logged-in client between
threads is fine as long as they do not log in or out at the same time. For separate
processes, pass the token to each and build a client there.

## Proxies and redirects

With `trust_env=True` the client uses the proxy settings in the environment. Redirects are
always refused, so the token is never replayed to another address. If the panel sits behind
something that redirects (for example `http` to `https`), you get an `APIError` that names
the target. Fix `base_url` to point at the final address.
