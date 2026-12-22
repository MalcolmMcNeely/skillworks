# Sidecar Steering

Part of [the Dev loop](../the-loop.md).

Sidecar Steering is for a developer whose work goes to a team that does not use Skillworks. The team
must be able to go on without the Plugin, so its repo holds no trace of it: no Steering file, no
trailer and no credit for Claude.

The Steering sits in the Sidecar, the folder beside your repo with `-skillworks` on the end of its
name, such as `shop-skillworks` beside `shop`. The Sidecar is a folder beside your repo. The Tracker
keeps specs, tickets and the Landed list there as plain files, and never commits them. When your team
shares its Steering through a [Steering repo](#share-the-steering-through-a-steering-repo), the
Sidecar is also a git clone of it. Its git holds Steering only, and a person commits that by hand.
The Steering being there is what turns the mode on: when the Sidecar
holds `docs/skillworks/loop.json`, every read of a Steering file goes to the Sidecar, and none to the
repo. No setting turns it on, so no setting can disagree with where the Steering sits.

## Steering in both places stops the run

The Steering sits in one place: the repo or the Sidecar. When both the repo and the Sidecar hold
`docs/skillworks/loop.json`, neither copy wins. The preflight stops the run, and names both paths.
Each Session you start warns you, and names both paths, but it still starts.

Remove one of the two. This happens most often when a client takes its Steering from the Sidecar
into its repo: when the repo's copy is the new one, remove the Sidecar's.

## Turn it on

Run setup, with `/skillworks:skillworks-setup`. Its first question asks whether the work goes to a
team that does not use Skillworks. Answer yes. Setup then writes:

- Every Steering file into the Sidecar, under `docs/skillworks/`, with `loop.json` set to PR mode
  and the files Tracker.
- The Sidecar's `CLAUDE.md`, with the `## Agent skills` block and its imports.
- The Sidecar's `.claude/settings.json`, which the loop hands to every Session, and the same settings
  in `.claude/settings.local.json` in the checkout you cloned, for the sessions you start yourself.
- One import of the Sidecar's `CLAUDE.md` in `CLAUDE.local.md`, in the checkout you cloned. Setup makes
  the file when there is none, and keeps all you wrote in one that is there.
- The working folders, `.claude/settings.local.json` and `CLAUDE.local.md` in your repo's git exclude
  file, `.git/info/exclude`, and never in `.gitignore`. So git never shows them.
- A `.gitignore` in the Sidecar that ignores `.specs/`, `landed-commits.tsv` and
  `waiting-map-changes.jsonl`, so a push of the Sidecar sends only Steering. An older Sidecar gets the
  lines it lacks the next time setup runs.
- [The Team plugin](#the-team-plugin), in `plugins/team/` in the Sidecar, for your team's own skills.

The repo's tracked files never change. [Setup](../setup.md#sidecar-steering) says more.

## Approve the import

The Sidecar sits outside your repo, so Claude Code loads the import in `CLAUDE.local.md` only after you
approve it. After setup, start `claude` in the checkout you cloned, and approve the external import when
Claude Code asks. You approve it once for each repo. Setup never approves it for you.

Claude Code does not ask again after a refusal. To approve the import then:

1. Close every running Claude Code. It writes its user file while it runs, so it can undo your edit.
2. With Claude Code closed, open its user file: `.claude.json` in your home folder, or in the folder
   `CLAUDE_CONFIG_DIR` names when you set that.
3. Under `projects`, find the entry for the checkout you cloned. Its key is the checkout's path with
   forward slashes, such as `C:/Projects/shop`.
4. In that entry, set `hasClaudeMdExternalIncludesApproved` to `true`.

Were you already under Sidecar Steering before setup wrote this import? Then run
`/skillworks:skillworks-setup` once more and approve the import.

## When the rules do not load

Claude Code loads each rule with no `paths:`, through the import in `CLAUDE.local.md`.
[Path rules](../steering.md#path-rules) work from the Sidecar too, and the Plugin's hooks load them. The
Plugin's SessionStart hook [pulls the Steering repo](#when-a-session-pulls), says where the Sidecar is, and
warns when the rules cannot load. You and Claude both get the warning, and the Session still starts:

| The warning says | What to do |
|---|---|
| `CLAUDE.local.md` has no import of the Sidecar's `CLAUDE.md` | Run `/skillworks:skillworks-setup` again. |
| The import is not approved | [Approve the import](#approve-the-import). |
| The Session is outside the checkout you cloned | Make the worktree inside `.claude/worktrees/` in the checkout you cloned, and start the Session there. |

A worktree outside the checkout you cloned gets no rules, because Claude Code looks for
`CLAUDE.local.md` only in the folders above a Session. A worktree inside it reads the same file and needs
the same one approval. The loop makes its worktrees inside it.

The hook never writes the import or the approval. After you fix the cause, start a new Session.

## Share the Steering through a Steering repo

A team shares its Steering through a Steering repo: a git repo that holds the whole Steering of one
repo. Each member's Sidecar is a clone of it. The Steering repo's URL sits in the Sidecar's own git
remote, so your repo never names it.

Setup asks for the Steering repo's URL right after you answer yes to Sidecar Steering. You can leave
it empty. [Setup](../setup.md#a-steering-repo) says what it does in each case.

### The first member pushes

The first member already has a Sidecar, with the Steering setup wrote. To share it:

1. Make an empty git repo for the Steering, on your team's host or on a shared drive.
2. Run `/skillworks:skillworks-setup`, answer yes to Sidecar Steering, and give the empty repo's URL.
   Setup adds it as the Sidecar's remote, and prints the commands to run next.
3. Commit the Steering in the Sidecar, and push it. With the Sidecar's name in place of
   `shop-skillworks`:

   ```
   cd ../shop-skillworks
   git add --all
   git commit -m "The team's Steering"
   git push -u origin HEAD
   ```

The Sidecar's `.gitignore` keeps `.specs/`, `landed-commits.tsv` and `waiting-map-changes.jsonl` out, so
the push sends only Steering. Setup commits and pushes nothing itself.

A Sidecar set up before its `.gitignore` can still track `.specs/` in git, from the days when the
Tracker committed. The `.gitignore` does not untrack a file git already tracks, and setup does not
untrack it for you. Untrack it by hand before you push the Steering:

```
cd ../shop-skillworks
git rm -r --cached .specs landed-commits.tsv
git commit -m "Stop tracking the specs"
```

The files stay on disk, and the Tracker reads them there.

When the Steering repo already holds a commit, setup stops and writes nothing, because it never
merges two Steerings by guess. Move your local Sidecar away, and run setup again to clone the team's.

### A new member joins

A new member needs one setup run and the Steering repo's URL. With no Sidecar on disk, run
`/skillworks:skillworks-setup`, answer yes to Sidecar Steering, and give the URL. Setup clones the
Steering repo as the Sidecar. It writes none of the team's Steering: it writes only your repo's git
exclude lines, the import in `CLAUDE.local.md`, and `.claude/settings.local.json`, from the team's
settings. Then [approve the import](#approve-the-import).

A Sidecar that already has a remote is used as it is.

### When a Session pulls

Each Session you start pulls the Steering repo once. The SessionStart hook runs one fast-forward-only
pull in the Sidecar. Claude Code reads the instruction files again after the hook ends, so the rules the
pull brought reach that same Session. So every text in the Session comes from one commit.
`/skillworks:grill`, `/skillworks:implement` and a plain Session all get the newest Steering.

A Sidecar with no remote is not pulled, and the Session says nothing about a pull.

### When a run pulls

A run pulls the Steering repo once, when it starts. `spec-loop` runs the same fast-forward-only pull
in the Sidecar before its preflight reads the Steering. The Sessions of the run pull nothing: the loop
marks each Session it starts, and the hook skips the pull when it sees the mark. So every ticket of the
run reads one commit, even when a teammate pushes while the run goes on.

The run writes the Sidecar's commit to `.spec-loop/<spec>/steering.sha` in your repo, so you can trace
a run's result to the Steering it read. It writes the commit after the pull, and also when the Sidecar
has no remote or the pull failed. A Sidecar that is a plain folder, with no git repo in it, has no
commit, so the run writes none.

### A failed or slow pull

A failed pull does not stop the Session or the run. The hook or the run stops the pull and gives you one
warning. The warning names the reason, and says that the Steering files on disk are read. The Session
or the run then goes on with those files.

The pull fails when:

- The Steering repo cannot be reached.
- The pull would overwrite an edit you have not committed. Your file on disk loads, so your edit wins
  on your machine until you push it.
- The pull runs past its limit. [The pull's limit](#the-pulls-limit) says how to set it.

### Change the Steering

Use plain git in the Sidecar: edit, commit, push. With the Sidecar's name in place of
`shop-skillworks`:

```
cd ../shop-skillworks
git add docs/skillworks
git commit -m "Add a rule on test names"
git push
```

No Skillworks command commits or pushes the Steering. A skill that writes Steering leaves its edit
uncommitted, so you check it before you push. Each teammate gets the change when they next start a
Session.

### The team's settings

The Sidecar's `.claude/settings.json` holds the team's shared Claude Code settings, and you push it
with the rest of the Steering. When a Session's pull changes that file, the hook merges it into
`.claude/settings.local.json` in the checkout you cloned:

- A key in the shared file wins over the same key in your local file.
- The shared entries join your `permissions.allow` and `permissions.deny`.
- Every entry and key that only your local file holds stays. So the "always allow" rules you clicked
  are kept.

Claude Code reads its settings once, when a Session starts. So a settings change applies from the next
Session, and the hook says so. A pull that does not change the shared settings file merges nothing,
and the hook says nothing about settings.

### The pull's limit

`steering-pull-seconds` in the Sidecar's `docs/skillworks/loop.json` sets how many seconds the pull
can run. When the key is missing, the limit is 30 seconds, so setup does not write it. Raise it on a
slow machine or a slow network:

```json
"steering-pull-seconds": 90
```

The limit must be a whole number from 1 to 240. The preflight stops on any other value, and says why.
Claude Code stops the hook at 300 seconds, so a limit of 240 or less always stops the pull first.

The hook and the run read the limit from the copy of `loop.json` on disk, before the pull. A new limit
that a pull brings applies from the next Session or the next run.

## The Team plugin

The Team plugin holds your team's own skills for this repo. Setup makes it in the Sidecar, in
`plugins/team/`, so the client repo never sees it. It is a plugin named `team`, listed in the
Sidecar's Marketplace beside `skillworks`. It is Steering, so you commit it in the Sidecar and push it
to the Steering repo with the rest.

Setup makes it empty: a manifest, `.claude-plugin/plugin.json`, with no version, and a short README.
To add a skill, add a folder to `plugins/team/skills/` with a `SKILL.md` in it. No command makes one.
You type a Team skill as `/team:<name>`, so a skill in `plugins/team/skills/review-sql/` is
`/team:review-sql`. Its name never clashes with a skill the client repo holds.

Every loop Session loads the Team plugin through the Sidecar's `.claude/settings.json`, which turns on
`team@<repo name>-skillworks` and allows `Skill(team:*)`. That rule lets a Team skill that asks for
tools of its own, with `allowed-tools`, run in the loop with no denial.

### When a change reaches a Session

A Team skill or slash command that a teammate pushed reaches the Session whose start pulled it. When
the pull changes the Team plugin, the SessionStart hook tells Claude Code to look for the skills and
commands again. So every text in that Session comes from one commit of the Steering.

Claude Code looks for the `skills/` and `commands/` folders once, when it loads the Team plugin. So the
hook makes each of them, empty, when the Team plugin has none. git keeps no empty folder, so the Sidecar
shows no change. The first Session after setup finds neither folder, so a skill or a slash command that
Session pulls reaches the next Session. From the second Session on, the team's first skill reaches the
Session that pulled it, like every other.

An agent, a hook, an MCP server, an LSP server or a mod that a pull changes reaches the next Session.
Claude Code loads each of them once, when a Session starts.

An edit you make to a Team skill reaches your next Session with no command. Claude Code loads the
Team plugin from its folder in the Sidecar, so there is no install or update to run.

A loop Session pulls nothing, so a run reads the Team plugin as the run's own pull left it.

### What it may hold

The Team plugin may hold every part of a plugin that works beside the Plugin:

- skills, in `skills/`;
- slash commands, in `commands/`;
- agents, in `agents/`;
- `bin` scripts, in `bin/`, with names no Plugin command uses;
- hooks;
- MCP servers;
- LSP servers;
- mods.

Four parts stop every run, and a Session you start yourself warns on each one.
[Stops](stops.md) shows the line each one prints.

- **An output style.** The Plugin forces its own style, so the team's never applies. Put what it says
  in a rule in the Sidecar's `docs/skillworks/rules/`.
- **A `settings.json` that names an `agent`.** That agent would take over every Session, the loop's
  steps too. Keep the agent in `agents/`, and a Session calls it by name.
- **A workflow.** Setup turns workflows off, so it never runs. Write its steps as a Team skill.
- **Rules.** Claude Code does not read rules from a plugin. Put them in the Sidecar's
  `docs/skillworks/rules/`.

A `bin` script with the same name as a Plugin command stops the run too, because one of the two would
run in place of the other. Rename the Team script.

### The rules its tools need

A loop Session runs a tool only when an allow rule lets it, and it gets its rules from the Sidecar's
`.claude/settings.json`. Add each rule to `permissions.allow` there:

- **An MCP server** needs a rule that names the server, such as `mcp__plugin_team_sql` for a server
  named `sql`. A rule that names only the plugin, `mcp__plugin_team`, matches none of its tools.
- **A `bin` script** needs a Bash rule, such as `Bash(team-report:*)` for `bin/team-report`.

The preflight and the loop warn on each one with no rule, name the rule to add, and go on. Leave the
rule out on purpose when a tool is for people and not for the loop.

### A hook that is safe for the loop

A Team hook has the power of the Plugin's own hooks, and it runs in every loop Session. Write it so
it never holds up a step:

- **Set a `timeout`**, in seconds, on each hook. The preflight and the loop warn on a hook with none,
  and go on.

  ```json
  {"hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [
    {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/bin/team-lint", "timeout": 10}
  ]}]}}
  ```

- **Leave no process running.** Wait for each process the hook starts, or stop it before the hook
  ends. A process left behind can keep a loop Session from ending.
- **Never block a Stop every time.** A `Stop` hook that always blocks keeps the Session from ending.
  Block only on a fault the Session can fix, and let it stop once that fault is gone.

A monitor in the Team plugin starts only in a Session you start yourself, and never in the loop.

A worktree you make by hand on Windows gets no Team plugin, as it gets no Plugin. The loop's own
worktrees get both.

## It needs PR mode and the files Tracker

- **PR mode.** `target-branch` is `pr`. For each spec the grill asks you to name a branch, Skillworks
  makes it on `origin`, and the loop Lands each ticket straight on it. Name it by your team's own
  rule, such as `feature/PROJ-12/slug`. When the loop ends, open the one pull request from it, the
  way your team's host does. [The Target branch](target-branch.md) says more.
- **The files Tracker.** `tracker` is `files`. The specs and tickets sit in the Sidecar, so no issue
  on your team's GitHub shows Skillworks. [The Tracker](tracker.md) says more.

Setup refuses the GitHub Tracker in this mode. The preflight stops with any other `target-branch` or
`tracker`, and says which one to write.

## Commits carry no trailer

No commit the loop or Claude makes carries a `Ticket` trailer, a `Skillworks-Session` trailer or a
credit line for Claude. The Plugin's hook adds none, and refuses a credit line the model typed. The
settings setup writes turn Claude Code's own credit off.

The loop still needs to know which commits are a ticket's. Each time a ticket Lands, it adds the
ticket's commits to a list in the Sidecar, `landed-commits.tsv`. The landing, the drift check, the
Name check and `review-changes` read that list where they read the trailer before. A commit you make
by hand is in no list, so it counts toward no ticket.

## A change to the Reuse map waits

The [Reuse map](../reuse-map.md) sits in the Sidecar with the rest of the Steering, so it must not name
code your default branch does not hold yet. When a ticket that changes the map Lands, the loop keeps the
change on a waiting list in the Sidecar, `waiting-map-changes.jsonl`, beside `landed-commits.tsv`. Each
line holds one change, with the spec, the ticket and the branch it waits for.

It stays on this machine. The Sidecar's `.gitignore` names it, so a push of the Steering never sends it,
and a teammate never sees a change that waits on your machine. It works in the same way for a Sidecar
with a Steering repo and with none.

Each run writes the waiting changes that are ready, once, when it starts. It does so after it pulls the
Steering repo, and before it cuts any ticket. A new or moved row is ready when your default branch on
`origin` holds its path. A removal is ready when your default branch no longer holds the path. So a squash
merge counts too.

The grill writes the ready changes too, each time it looks in the map. It looks when the design is about to
make a new Reusable, as [The grill](the-grill.md#the-grill) says. To write them at any other time, ask Claude
to run `write-map-changes` in your repo.

Each of these writes the rows into the map in the Sidecar and commits nothing. A person checks them, then commits
and pushes them, as in [Change the Steering](#change-the-steering). Until then your teammates do not get the
rows. When the Sidecar has a Steering repo, the end of the run reminds you.

When you drop a branch, run `/skillworks:update-reuse-map` to clear its waiting changes. The skill clears a
change only when its branch is gone from `origin` and your default branch does not hold its code. When it
cannot reach `origin`, it clears nothing and tells you. A run of the loop never clears a change.
[When you drop a branch](../reuse-map.md#when-you-drop-a-branch) says more.

The end of each run lists the rows it wrote and the changes still waiting.
[Why a change waits](../reuse-map.md#why-a-change-waits-under-sidecar-steering) says how a change gets on
the list.

## The loop stops when the branch is rewritten under it

Before the loop reads the list, it checks that every commit the list holds is still on the spec's
branch on `origin`. When you rebase, squash or force-push that branch, a listed commit is gone, and
the loop cannot tell which commits are a ticket's. It guesses none: it stops, and names the branch
and the commit. Put the commit back on the branch, or take its line out of the list, and run again.
[When a step fails](stops.md) shows the line.

Rewrite the branch after the loop ends, if your team asks for it, and not while a loop runs on it.

## Move from a Steering branch by hand

Skillworks used to keep this Steering on a branch of its own, `skillworks/steering`, and Export each
finished spec onto your branch. That is gone, and nothing moves it for you. To move:

1. Finish each spec that still runs on a `skillworks/spec/<your branch>` branch, or drop it. The loop
   no longer reads those branches.
2. Copy the Steering from the old branch into the Sidecar. From the checkout you cloned, with the
   Sidecar's name in place of `shop-skillworks`:

   ```
   git fetch origin
   mkdir -p ../shop-skillworks
   git archive origin/skillworks/steering docs/skillworks CLAUDE.md | tar -x -C ../shop-skillworks
   ```

3. In the Sidecar's `docs/skillworks/loop.json`, set `target-branch` to `pr` and `tracker` to
   `files`. An `export` key left there is ignored.
4. Run `/skillworks:skillworks-setup` again, and answer yes. It merges the newer Seeds with your
   team's edits, and writes the settings.
5. Delete the old branches on `origin`, such as `git push origin --delete skillworks/steering`, and
   each `skillworks/spec/` branch you no longer need.

Specs and tickets do not move with the Steering. With the files Tracker kept in committed `.specs/`,
[the Tracker](tracker.md#moving-from-committed-specs) says how to move them.
