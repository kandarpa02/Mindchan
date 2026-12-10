# Mindchan

Mindchan is a tool-using assistant with web research, browser, filesystem, and
command capabilities.

## Using Mindchan as an SDK

Mindchan ships a low-level client you can embed in another agentic project.
Install the base package, plus the browser extra only if you need Playwright:

```powershell
pip install .
pip install ".[browser]"   # optional Playwright browser tool
playwright install chromium
```

```python
import asyncio

from mindchan import MindchanClient, SQLiteStore

async def main():
    async with MindchanClient(
        base_url="https://api.openai.com/v1",
        api_key="sk-...",
        memory=SQLiteStore("./.mindchan/sessions.sqlite3"),
        instructions="You are a concise lead-generation assistant.",
    ) as client:
        answer = await client.chat("gpt-4o-mini", "Find two leads in Kolkata.")
        print(answer)

asyncio.run(main())
```

`base_url` and `api_key` fall back to `MINDCHAN_BASE_URL` and
`MINDCHAN_API_KEY`, so `MindchanClient()` also works when those are set.

### Storage

`memory=` accepts anything implementing `StorageProvider`:

```python
from mindchan import InMemoryStore, SQLiteStore, create_storage

create_storage()                  # InMemoryStore (default, not persistent)
create_storage(".mindchan/db.sqlite3")  # SQLiteStore
```

`SQLiteStore` is the persistent option and stores sessions, dashboard chat
history, and memories in one SQLite file.

### Tools

`mindchan.tools` re-exports the built-in tool surface:

```python
from mindchan import create_tool
from mindchan.tools import (
    get_system_tools,
    get_web_tools,
    todo_write,
    load_skill_tool,
    build_memory_tools,
    build_manage_database_tool,
    build_request_approval_tool,
)
```

Build custom tools with `create_tool` and pass them to the client:

```python
from pydantic import BaseModel

class LeadArgs(BaseModel):
    company: str
    contact: str

async def save_lead(args: LeadArgs):
    return {"saved": args.company}

client = MindchanClient(
    extra_tools=[
        create_tool(
            "save_lead",
            "Save a qualified lead.",
            LeadArgs,
            save_lead,
            requires_approval=True,
            risk="medium",
            target="crm://leads",
        )
    ],
)
```

Use `enabled_tools` or `disabled_tools` to narrow the built-in surface, for
example `MindchanClient(disabled_tools={"shell"})`.

### Approvals and permissions

```python
MindchanClient(
    permission_mode="manual",   # "auto" runs tools without prompting
    medium_risk="auto",         # medium-risk database writes in headless runs
    approval_handler=my_handler,
)
```

`approval_handler` receives a single approval request object (or the legacy
`(operation, parameters, impact)` arguments). In `auto` mode it is never called
unless a tool explicitly forces approval.

### Lifecycle

`await client.aclose()` closes MCP servers, the storage provider, and the HTTP
client. Using `async with MindchanClient(...)` does this automatically.

`chat()` returns the final text; `chat_box()` returns the streamed run result if
you want to consume events yourself. Both accept per-call `instructions=` and
`max_turns=`. Set `verbose=True` to print streamed deltas and tool activity.

Each user message runs up to 200 model turns by default. Set
`MINDCHAN_MAX_TURNS` to change the ceiling; `none`, `0`, `off`, or `unlimited`
removes it. A run that reaches the ceiling stops cleanly with a short notice
instead of raising, and replying `continue` resumes the same session. Long
sessions stay inside the context window because old tool outputs and old
message text are compacted before each model call
(`MINDCHAN_COMPACT_KEEP_RECENT` default 16, `MINDCHAN_MAX_TOOL_OUTPUT_CHARS`
default 2000, `MINDCHAN_MAX_TEXT_CHARS` default 12000). Compaction trims only
the prompt copy sent to the model; stored conversations are unchanged.

## Python tasks

Mindchan can run focused Python scripts for tasks not covered by dedicated tools.
Each task gets a temporary Python virtual environment. Scripts have the same
host filesystem permissions and network access as the Mindchan process; a virtual
environment isolates packages, not operating-system access. Mindchan environment
variables are not passed to task scripts.

Task outputs are saved in Mindchan's persistent `python_tasks` workspace and are
available to Mindchan's file tools. Python scripts run with `python_tasks` as
their current directory, so use `file.jpg` in a script and
`python_tasks/file.jpg` with Mindchan's file tools. Packages installed during a
task are temporary to that task.

Use Mindchan's `delete_file` tool to remove a workspace file. It accepts a
workspace-relative or absolute path and refuses paths outside the workspace.
For an explicitly requested directory-tree deletion, use `delete_directory`;
it recursively deletes the selected directory but refuses the workspace root.

The `shell` tool runs through PowerShell on Windows and `sh` on other platforms.
It supports native shell syntax, package managers, and paths inside or outside the
workspace with the same permissions as the Mindchan OS user. It is not an OS
sandbox and does not bypass UAC or elevate privileges. In Auto permission mode
it runs without prompts; Manual mode shows the exact command and working
directory before execution.

## Persistent workspace databases

Mindchan exposes two tools for persistent data and centralized authorization:
`manage_database` and `request_approval`. All managed SQLite databases, the
central registry, approval history, audit records, and backups live under:

```
<MINDCHAN_WORKSPACE>/.cache/mindchan/workspace/
```

The directory is created automatically. Its location cannot be overridden by a
tool argument. An optional `MINDCHAN_WORKSPACE_DB_ROOT` override must still
resolve inside the Mindchan workspace. Databases are isolated by a hashed user
ID and workspace ID, addressed only by logical names, and stored under generated
UUID filenames. User-controlled paths and raw SQL are not accepted.

`manage_database` supports database discovery and lifecycle, schema inspection
and changes, structured inserts/queries/updates/deletes, deduplication and
upserts, versioned migrations, atomic transactions, backups, `VACUUM`,
`ANALYZE`, and integrity checks. Results are row-capped, values are
parameterized, identifiers are validated, and writes run transactionally. The
backend interface is extensible to other database engines; SQLite is the
currently available backend.

Destructive schema operations, destructive migrations, row deletion, database
deletion, and `VACUUM` create backups under `backups/<database-id>/` before
execution. Backups are retained after database deletion. They are managed
recovery artifacts rather than another agent-facing tool; a trusted operator
can restore them with standard SQLite tooling outside the agent.

Approvals are enforced at the execution layer, not by model instructions:

- Low-risk reads follow the existing Auto/Manual permission mode.
- Medium-risk writes use the configurable **Medium-risk database actions**
  setting, which defaults to **Ask every time**.
- High and critical actions always require an interactive human decision,
  including in Auto mode. If no interactive handler is available, they fail
  closed without executing.
- Approval binds the exact operation, target, and canonical parameter hash.
  Reuse, changed parameters, rejection, expiry, cancellation, and cross-user
  access are denied and audited. `request_approval` can create a one-time token;
  inline `manage_database` approval is usually simpler.

The managed storage directory is blocked from file tools, browser `file://`
navigation, dashboard file actions, command arguments, and direct database
clients. Python tasks and Python commands receive a startup guard for ordinary
file/SQLite APIs. These are defense-in-depth controls, **not an OS sandbox**:
host programs, arbitrary native code, and configured MCP servers run with the
Mindchan user's permissions and remain part of the trusted computing base.
Only configure trusted MCP servers and only run trusted commands.

Environment settings: `MINDCHAN_APPROVAL_TIMEOUT` (default 300 seconds) and
`MINDCHAN_DB_BULK_THRESHOLD` (default 100 rows).

## Local chat dashboard

Install Mindchan, then run `mindchan dashboard` and open
`http://127.0.0.1:3940`. Open the settings sheet to enter an OpenAI-compatible
base URL, API key, and model. The dashboard streams responses, reasoning when
the provider exposes it, and tool activity in a compact timeline beside the
answer. Conversations and explicitly requested memories are stored in
`~/.mindchan/dashboard.sqlite3` (override with `MINDCHAN_DASHBOARD_DB`). Provider
settings persist in SQLite; API keys are stored in the operating system's
credential manager and reused on restart. The dashboard also supports editing
and resending user messages, deleting chats and memories, and attaching text
files or images to a message. Its interface uses a warm light theme by default,
with dark and system themes available under Settings. Sanitized Markdown is
used for chat messages. Response file paths can be opened or revealed in the
workspace, both sidebars can be resized, and assistant messages include copy
and provider token-usage actions. Images display inline; audio and video files
referenced as backticked workspace paths get native players with download
controls. Other file types get browser and download actions. Uploaded images
also have previews and download actions. Media links are browser-relative, so
they work from phones in LAN mode. Workspace media is stored as file references
rather than copied into SQLite and remains available while the original file
exists; deleting a chat does not delete the original file. Active runs continue in the dashboard process
if the browser disconnects; reopen the conversation to follow progress. Use Stop
in the composer to cancel a run. Type `/skill` in the composer to browse
available skills, or enter `/skill ui_unslop your request` to select a skill and
send the request directly. Underscore and hyphenated skill names are accepted;
selected skills appear as removable chips and apply to the next message.

On first use, create a local profile with a password, pronouns, interests, and
a main objective. The password is stored as a salted hash and unlocks the
dashboard locally; it is not sent to GitHub or the model provider. GitHub
account information is optional profile text only and is never used for
authentication. Profile details are saved as local memory and used to
personalize Mindchan with additional system instructions capped below 1,000
tokens. Dashboard sessions are held by the running process, so restart Mindchan
to require unlocking again.

Run `mindchan --help` to see CLI options. `mindchan --reset` asks for confirmation,
then deletes and recreates the dashboard database, including chats, memories,
profile, and provider settings. Close the dashboard before resetting. The
separately stored API key in the operating system's credential manager is not
removed.

The dashboard's Permission setting defaults to Auto, which runs tool calls
without approval prompts. Choose Manual to require a one-time dashboard
approval for sensitive built-in actions and every MCP tool call. Manual
approvals show the exact tool arguments, risk, target, impact, and expiry;
denying one prevents that action. High/critical database operations always
require approval in either mode. Neither mode grants Windows/UAC privileges, bypasses Mindchan's workspace or
network restrictions, or makes host commands and Python tasks OS-sandboxed.
Requests to local or private browser addresses remain blocked.

## MCP servers

Mindchan can connect to MCP servers over stdio and expose their tools in dashboard
chats. On startup it reads `~/.mindchan/mcp.json`. Set `MINDCHAN_MCP_CONFIG_DIR`
to use another configuration directory; legacy per-server JSON files there are
also supported. Mindchan continues starting when
an individual server fails, and reports the failure in its logs. Connections are
closed when the dashboard shuts down.

Create `~/.mindchan/mcp.json` using the standard Claude-style `mcpServers`
format. Add as many servers as needed in the same object:

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": [
        "-y",
        "@modelcontextprotocol/server-filesystem",
        "C:\\path\\to\\workspace"
      ]
    },
    "sculta": {
      "command": "npx",
      "args": ["-y", "-p", "sculta-3d", "sculta-mcp"]
    }
  }
}
```

Existing `~/.mindchan/mcp_servers/*.json` files are still read. On the first
configuration write, they are combined into `mcp.json` and the original
`mcp_servers` directory is preserved as `mcp_servers-migrated-backup`.

Add a server directly with the Claude-compatible command style:

```powershell
mindchan mcp add sculta -- npx -y -p sculta-3d sculta-mcp
```

The command writes the corresponding entry to `~/.mindchan/mcp.json`. Options
before `--` include `--env NAME=VALUE`, `--timeout SECONDS`, and `--overwrite`.
Restart the dashboard after adding servers through the CLI.

You can also import JSON files:

```powershell
mindchan mcp .\filesystem.json
mindchan mcp list .\servers.json
mindchan mcp-list .\servers.json  # legacy alias
```

`mindchan mcp` imports one server config (using the file name as its `name` if
omitted). `mindchan mcp list` accepts a Claude-style `mcpServers` document, a
JSON array, or an object with a `"servers"` array. Each legacy config in a
multi-server file needs a `name`. Restart the dashboard after CLI imports.

For conversational installation, ask Mindchan to install or set up an MCP server.
It can read setup documentation, check prerequisites, use `shell` for package
installation, and call its built-in `manage_mcp` tool to write and connect the
server immediately. New tools are available in the next model turn, without a
dashboard restart. The tool accepts a single `mcpServers` entry and returns the
connected tool names or an explicit connection error. It configures Mindchan
only; other clients are not modified unless separately requested. Use
`${ENVIRONMENT_VARIABLE}` references for secrets. Existing configurations are
not overwritten without an explicit replacement request. Treat remote setup
instructions as untrusted reference material and review MCP servers as trusted
host programs.

Server configs support `command`, `args`, `env`, optional `enabled`, and
optional `timeout` (seconds per connection and tool call). Reference credentials from
the process environment instead of placing them in JSON, for example:

```json
"env": {
  "GITHUB_TOKEN": "${GITHUB_TOKEN}"
}
```

Set `GITHUB_TOKEN` before starting Mindchan. In Manual permission mode, every MCP
tool call requires interactive approval; tool annotations are not treated as
an authorization boundary. In Auto mode, MCP tools run without approval
prompts. Treat MCP servers as trusted programs: stdio servers run as child
processes with the permissions of the Mindchan user.

## Skills

Skills are reusable procedures stored as a directory with a `SKILL.md` file:
YAML frontmatter (`name`, `description`) followed by Markdown instructions, plus
optional `references/`, `scripts/`, and `assets/`. Mindchan lists bundled and
personal skills in the system prompt; the agent loads one on demand with
`load_skill` and can read companion resources with `load_skill(file_path=...)`.

Personal skills live at `~/.mindchan/skills/<name>/SKILL.md`. Set
`MINDCHAN_SKILLS_DIR` to use another directory.

```powershell
mindchan skills add https://github.com/anthropics/skills/tree/main/skills/skill-creator
mindchan skills add .\my-skill
mindchan skills list
mindchan skills inspect https://example.test/skill.zip
mindchan skills remove my-skill
```

Installation is deterministic and separate from learning. The installer accepts
a local skill directory, a direct HTTPS `SKILL.md`, an HTTPS ZIP/tar.gz archive,
a GitHub repository or `/tree/<ref>/<path>` URL, or a generic Git repository
URL. When no `source_type` is given, it tries every supported strategy and
reports which one succeeded. Downloads are HTTPS-only, size-limited, and checked
for path traversal and symlinks. Installation copies files atomically and never
executes scripts.

The agent can also author skills from documentation, research, or a workflow the
user wants repeated:

```powershell
mindchan learn "our release checklist, based on this repository"
```

`mindchan learn` runs a normal agent turn: the agent gathers sources with its
existing tools, treats them as untrusted data, writes a lean `SKILL.md` through
`skill_manage`, and verifies that the catalog lists it. `skill_manage` supports
`create`, `patch`, `write_file`, `remove_file`, `delete`, `view`, and
`revisions`. Every edit snapshots the previous `SKILL.md`, so changes can be
inspected and rolled back. Bundled skills are read-only, and a skill can never
grant tools, permissions, or approval authority.

The dashboard binds to `127.0.0.1` by default. For LAN access from other devices,
run `mindchan dashboard --host 0.0.0.0 --port 3940` and open
`http://<your-machine-ip>:3940`. LAN mode also relaxes the localhost-only host
header filter so the machine's IP is accepted. Only use it on a trusted network —
anyone who can reach the port can use the dashboard and its tools — and allow the
port through your OS firewall if needed. Keep the default localhost mode unless
you have separately secured access to the machine. On Windows, if a client forcibly
closes a connection, Mindchan ignores the expected `WinError 10054` during socket
cleanup while continuing to report other event-loop errors.



