# ORBIT

ORBIT is a tool-using assistant with web research, browser, filesystem, and
command capabilities.

## Python tasks

ORBIT can run focused Python scripts for tasks not covered by dedicated tools.
Each task gets a temporary Python virtual environment. Scripts have the same
host filesystem permissions and network access as the ORBIT process; a virtual
environment isolates packages, not operating-system access. ORBIT environment
variables are not passed to task scripts.

Task outputs are saved in ORBIT's persistent `python_tasks` workspace and are
available to ORBIT's file tools. Python scripts run with `python_tasks` as
their current directory, so use `file.jpg` in a script and
`python_tasks/file.jpg` with ORBIT's file tools. Packages installed during a
task are temporary to that task.

Use ORBIT's `delete_file` tool to remove a workspace file. It accepts a
workspace-relative or absolute path and refuses paths outside the workspace.
For an explicitly requested directory-tree deletion, use `delete_directory`;
it recursively deletes the selected directory but refuses the workspace root.

The existing `execute_command` tool runs on the host and is not an OS sandbox.
Use it only when host command execution is explicitly intended.

## Local chat dashboard

Install ORBIT, then run `orbit dashboard` and open
`http://127.0.0.1:3940`. Enter an OpenAI-compatible base URL, API key, and
model in the setup screen. The dashboard streams responses and tool activity,
and stores conversations and explicitly requested memories in
`~/.orbit/dashboard.sqlite3` (override with `ORBIT_DASHBOARD_DB`). Provider
settings persist in SQLite; API keys are stored in the operating system's
credential manager and reused on restart. The dashboard also supports editing
and resending user messages, deleting chats and memories, and attaching text
files or images to a message. Its desktop-first interface uses a true-black
OLED palette, San Francisco with system-font fallbacks, and sanitized Markdown
rendering for chat messages. Response file paths can be opened or revealed in
the workspace, both sidebars can be resized, and assistant messages include
copy and provider token-usage actions. Active runs continue in the dashboard
process if the browser disconnects; reopen the conversation to follow progress.
Use Stop in the composer to cancel a run.

Sensitive tool actions pause for a one-time approval in the dashboard. Orbit
shows the exact tool arguments before proceeding; denying the request prevents
that action. Approvals do not grant Windows/UAC privileges, bypass Orbit's
workspace or network restrictions, or make host commands and Python tasks
OS-sandboxed. Requests to local or private browser addresses remain blocked.

The dashboard binds to `127.0.0.1` by default. Keep it on localhost unless you
have separately secured access to the machine.



