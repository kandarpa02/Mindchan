# Mindchan

Mindchan is a tool-using assistant with web research, browser, filesystem, and
command capabilities.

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

The existing `execute_command` tool runs on the host and is not an OS sandbox.
Use it only when host command execution is explicitly intended.

## Local chat dashboard

Install Mindchan, then run `mindchan dashboard` and open
`http://127.0.0.1:3940`. Enter an OpenAI-compatible base URL, API key, and
model in the setup screen. The dashboard streams responses and tool activity,
and stores conversations and explicitly requested memories in
`~/.mindchan/dashboard.sqlite3` (override with `MINDCHAN_DASHBOARD_DB`). Provider
settings persist in SQLite; API keys are stored in the operating system's
credential manager and reused on restart. The dashboard also supports editing
and resending user messages, deleting chats and memories, and attaching text
files or images to a message. Its desktop-first interface uses a true-black
OLED palette, San Francisco with system-font fallbacks, and sanitized Markdown
rendering for chat messages. Response file paths can be opened or revealed in
the workspace, both sidebars can be resized, and assistant messages include
copy and provider token-usage actions. Active runs continue in the dashboard
process if the browser disconnects; reopen the conversation to follow progress.
Use Stop in the composer to cancel a run. Type `/skill` in the composer to
browse available skills; selected skills appear as removable code-style chips
and apply to the next message.

Code Mode opens a native folder picker for a local project, with an option to
create a project folder. Its explorer shows workspace files and folders, and
selecting a text file opens a bounded, read-only source preview beside the chat.
The last selected workspace path is remembered for the next Code Mode session;
agent file changes continue to use Mindchan's workspace-scoped tools. Use the
Activity control in the preview panel to view the current workflow and context.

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
approvals show the exact tool arguments; denying one prevents that action.
Neither mode grants Windows/UAC privileges, bypasses Mindchan's workspace or
network restrictions, or makes host commands and Python tasks OS-sandboxed.
Requests to local or private browser addresses remain blocked.

## MCP servers

Mindchan can connect to MCP servers over stdio and expose their tools in dashboard
chats. On startup it reads `*.json` files from `~/.mindchan/mcp_servers`; set
`MINDCHAN_MCP_CONFIG_DIR` to use another directory. Mindchan continues starting when
an individual configuration or server fails, and reports the failure in its
logs. Connections are closed when the dashboard shuts down.

Create a config file such as `~/.mindchan/mcp_servers/filesystem.json`:

```json
{
  "name": "filesystem",
  "command": "npx",
  "args": [
    "-y",
    "@modelcontextprotocol/server-filesystem",
    "C:\\path\\to\\workspace"
  ],
  "env": {},
  "enabled": true,
  "timeout": 30
}
```

You can import configs with the CLI instead of creating files in that directory
yourself:

```powershell
mindchan mcp .\filesystem.json
mindchan mcp-list .\servers.json
```

`mindchan mcp` imports one server config (using the file name as its `name` if
omitted). `mindchan mcp-list` accepts either a JSON array of config objects or an
object with a `"servers"` array. Each config in a multi-server file needs a
`name`. Both commands validate and install configs into the default directory
or `MINDCHAN_MCP_CONFIG_DIR`; restart the dashboard afterward to connect.

Server configs support `name`, `command`, `args`, `env`, `enabled`, and
`timeout` (seconds per connection and tool call). Reference credentials from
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

The dashboard binds to `127.0.0.1` by default. For LAN access from other devices,
run `mindchan dashboard --host 0.0.0.0 --port 3940` and open
`http://<your-machine-ip>:3940`. LAN mode also relaxes the localhost-only host
header filter so the machine's IP is accepted. Only use it on a trusted network —
anyone who can reach the port can use the dashboard and its tools — and allow the
port through your OS firewall if needed. Keep the default localhost mode unless
you have separately secured access to the machine. On Windows, if a client forcibly
closes a connection, Mindchan ignores the expected `WinError 10054` during socket
cleanup while continuing to report other event-loop errors.



