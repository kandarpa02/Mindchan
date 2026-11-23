---
name: programming_skill
description: Create standalone program files only inside ORBIT's configured workspace, keep them together in a project folder, and complete basic-to-moderate coding tasks with focused verification.
---

# Programming Skill

Use this skill for small-to-medium programming tasks such as scripts, prototypes,
small applications, bug fixes, and focused feature work.

## Project organization

- The project root is ORBIT's configured workspace. In this installation it is
  `C:\Users\kanda\orbit_agent\.cache\orbit\workspace`. Use project-relative
  paths such as `three-body-simulation/index.html`; do not create project files
  in the repository root, an OS/global directory, or the temporary Python task
  environment.
- Inspect the workspace before creating files. If the task belongs to an
  existing repository, follow its current layout and conventions; do not make a
  second project folder or move existing files without being asked.
- For a standalone program, create one clearly named project folder inside the
  workspace and keep all files for that program there: source code, assets,
  configuration, tests, and a concise README when setup or usage needs
  explanation.
- Use ORBIT's dedicated system tools with workspace-relative paths for all
  project file and directory changes: `write_file`, `patch_file`,
  `create_directory`, `delete_file`, and `delete_directory`. `write_file`
  creates missing parent directories. Never use `execute_command`,
  `run_python_task`, or shell commands to create, modify, or delete project
  files or directories.
- Choose a structure appropriate to the size of the task. Keep a tiny script
  simple; for a small application, separate files by role (for example source,
  styles, assets, and tests) without adding unnecessary layers.
- Keep generated outputs and temporary data separate from source files. Use
  paths relative to the project folder and report the resulting workspace paths
  clearly.

## Coding workflow

1. Restate the requested behavior internally and inspect relevant files,
   documentation, dependencies, and tests before editing.
2. Reuse the project's language, framework, naming, formatting, and helpers.
   Make the smallest complete change; avoid replacing unrelated code.
3. Use suitable types and input validation. Handle errors explicitly, protect
   secrets, and do not weaken existing permission or security boundaries.
4. Add or update a few focused tests for new behavior or the reported bug.
5. Run the smallest relevant test, build, linter, or syntax check. Inspect its
   result and fix issues introduced by the change.
6. If a tool fails, do not repeat the same call. Try at most one different
   supported approach if it is safe; otherwise state the blocker and stop.
   Never claim success when a tool reports failure.
7. Summarize what was created or changed, where the files are, how to run it,
   and what verification succeeded. Be clear about anything not tested.

## Browser preview

- ORBIT's browser can open files inside its configured workspace using a
  correctly formed `file://` URL. Do not use a file URL for paths outside the
  workspace.
- The browser also supports public `http://` and `https://` URLs, but blocks
  local and private network destinations, including `localhost`.
- For local projects, use the browser to preview a workspace HTML file when
  visual verification is useful. Also run the relevant tests and syntax checks;
  do not claim visual validation unless the browser actually loaded the page.

## Scope and dependencies

- For basic-to-moderate tasks, prefer a direct implementation over
  over-engineering or adding new abstractions.
- Follow existing dependency manifests and package managers. Add dependencies
  only when required, and explain any install or setup step.
- Ask for clarification only when an unresolved requirement materially affects
  the implementation; otherwise make a reasonable, low-risk choice.
- Do not claim that code ran or passed checks unless the relevant command was
  actually run.
