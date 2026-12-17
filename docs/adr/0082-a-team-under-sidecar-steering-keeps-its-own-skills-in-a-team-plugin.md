# A team under Sidecar Steering keeps its own skills in a Team plugin

Under Sidecar Steering the repo must hold no trace of Skillworks, so a team's own skills had no home.
Now the Sidecar holds a Team plugin, named `team`, beside the Plugin in the repo's Marketplace. It is
Steering: setup makes an empty one for every team under Sidecar Steering, and the team pushes it to the
Steering repo with the rest. The developer's own Sessions and every loop Session load it, so a skill the
team writes for the repo is there when the loop builds. A team whose Steering sits in its repo keeps its
skills in the repo's `.claude/skills/`, which Claude Code already loads.

The Team plugin may hold every part of a plugin that works beside the Plugin: skills, slash commands,
agents, `bin` scripts, hooks, MCP servers, LSP servers and mods. A part that cannot work, or that would
take a loop Session over, stops the run: an output style, because the Plugin forces its own; a plugin
`settings.json` that names an agent, because that agent takes over every Session; workflows, which setup
turns off; and rules, which Claude Code does not read from a plugin. A `bin` script named as a Plugin
command stops the run too, because it runs in place of the Plugin's. A tool with no permission rule only
warns, because a team may keep a tool for people and away from the loop.

One rule, `Skill(team:*)`, lets every Team skill run with no prompt, in the loop and for people. A team
member could already grant Claude any right through the shared settings, through the same Steering repo,
so the rule adds no new way in.

This amends ADR 0078, whose Marketplace listed one plugin.

## Considered options

**The Sidecar's `.claude/skills/`, reached by `--add-dir` in the loop and by `additionalDirectories` in
the main checkout.** Rejected. Each member must trust the Sidecar folder by hand before a Session loads
it, a client skill with the same name wins the bare name, the shared settings merge would carry a path
that names the wrong folder, and each skill that asks for tools needs a rule of its own.

**A Team plugin for every team, whatever holds its Steering.** Rejected. A team with Steering in its repo
already has a way that works, and a second one adds setup for no gain.

**The repo's name as the plugin's name.** Rejected. A repo's name can hold capitals and dots, which a
plugin name cannot, and the permission rule and the folder would differ from repo to repo.

**Make the Team plugin only when the team asks for one.** Rejected. Every check would have to allow for a
Team plugin that may not be there, and a team that wants its first skill would run setup again.

## Consequences

Every team under Sidecar Steering runs setup again before its next run, because the preflight stops a run
when the Sidecar has no Team plugin, or when this machine has not installed it.

A pulled change to a skill or a slash command reaches the Session that pulled it. A pulled change to an
agent, a hook, an MCP server, an LSP server or a mod waits for the next Session.

A team hook has the power of the Plugin's own hooks. It can approve a tool call, slow every step, or keep
a Session from ending, so the docs tell a team how to write one that is safe for the loop.

A worktree a person makes by hand on Windows gets no Team plugin, as it gets no Plugin. The loop's own
worktrees get both.
