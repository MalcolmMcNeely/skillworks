# The Team plugin

This folder is your team's own plugin for this repo. It sits in the Sidecar, so the repo holds no
trace of it, and you push it to the Steering repo with the rest of the Steering. Every Session you
start and every loop Session loads it.

| Folder | What it holds |
|---|---|
| `.claude-plugin/` | `plugin.json`, which names the plugin `team`. Give it no version: a change reaches the next Session with no install. |
| `skills/` | One folder for each skill, with a `SKILL.md` in it. A skill in `skills/review-sql/` is typed `/team:review-sql`. |
| `commands/` | One Markdown file for each slash command. A command in `commands/greet.md` is typed `/team:greet`. |
| `agents/` | One Markdown file for each agent. A Session calls an agent by its name. |
| `bin/` | Scripts a Session runs as commands. Give each one a name no Plugin command uses. |
| `hooks/` | `hooks/hooks.json`, which holds the hooks and names any mod. Set a `timeout` on each hook. |

Two files sit beside these folders, and each one is optional:

| File | What it holds |
|---|---|
| `.mcp.json` | The MCP servers. |
| `.lsp.json` | The LSP servers. |

Do not add an output style, a `settings.json` that names an agent, a workflow or rules. Each one
stops every run.

To add a skill, add a folder to `skills/` with a `SKILL.md` in it. No command makes one.

[The Team plugin](https://github.com/MalcolmMcNeely/skillworks/blob/main/docs/usage/the-loop/sidecar-steering.md#the-team-plugin)
says more.
