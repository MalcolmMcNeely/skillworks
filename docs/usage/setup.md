# Setup

Setup gets your repo ready for the loop. It checks your machine and your remote, copies a Seed of
each Steering file into your repo, points `CLAUDE.md` at them, and writes the settings the loop needs
to run with nobody watching. Run it once per repo. Run it again whenever you like: it brings in a
newer Seed and keeps your team's edits.

## Before you start

You need these on your machine:

- `git` 2.38 or later. The landing needs 2.38 to tell lost work from work the new base already
  holds. The files Tracker needs no `user.email`: it keeps no claims.
- `gh`, logged in, with the GitHub Tracker only. Check with `gh auth status`.
- `claude` on your `PATH`. The loop starts a Session with it for each step.
- `uv` on your `PATH`. The loop's scripts are Python and run under it.

Your repo needs these:

- An `origin` remote. Setup stops in a repo with no remote, and prints the commands that add one. A
  bare repo on a shared drive is enough.
- A Tracker: where your team keeps its specs and tickets. `github` keeps them as GitHub issues, and
  needs `origin` on GitHub with Issues turned on. `files` keeps them as Markdown files in `.specs/`
  in the Sidecar, a folder beside your repo, and works with any remote, such as GitLab, Bitbucket or
  a bare repo. The Tracker keeps specs, tickets and the Landed list in the Sidecar as plain files,
  and never commits them.
- A Target branch: the branch the loop Lands every ticket on. It can be any branch, such as `master`
  or `develop`, and you must be able to push to it straight away. A rule that asks for a pull request
  or a status check on it stops the loop.
- Or, if your default branch is protected, the Target branch `pr`: you name the branch and open
  the pull request. The grill asks you to name a branch for each spec, Skillworks makes it, and your
  team reviews it as one pull request to the default branch.

[The loop](the-loop/tracker.md) says how to choose a Tracker, and
[the Target branch](the-loop/target-branch.md) how to choose a Target branch.

## Install the Plugin

Clone Skillworks once, anywhere on your machine:

```
git clone https://github.com/MalcolmMcNeely/skillworks.git
```

Then, in a terminal in your repo, start Claude Code with the Plugin from that clone, and run setup:

```
claude --plugin-dir <your clone>/plugins/skillworks
/skillworks:skillworks-setup
```

`--plugin-dir` loads the Plugin for that one Session only, and installs nothing. Setup then installs
the Plugin from your repo's own Marketplace.

## The repo's own Marketplace

Setup gives each repo its own Marketplace, named `<repo name>-skillworks`. It sits at the repo
root, or in the Sidecar under Sidecar Steering. The name comes from your repo's GitHub name, so it
is the same on every machine. Claude Code keeps one source for each Marketplace name on a machine,
so two repos with two names never take the Plugin from each other.

The Marketplace is one file, `.claude-plugin/marketplace.json`. It lists `skillworks`,
and pins it to one commit of Skillworks by its `sha`. The pin starts at the tip of the Skillworks
main branch when setup runs. The settings name the Marketplace by a relative path: `./` in the
shared `.claude/settings.json`, and under Sidecar Steering `../<repo>-skillworks` in
`.claude/settings.local.json` in your main checkout. Nothing in either file belongs to one machine,
so a teammate gets the Plugin on trust, at the same commit as you. Under Sidecar Steering the
Marketplace is part of the Sidecar's Steering: commit it in the Sidecar and push it to the Steering
repo with the rest.

Setup then installs the Plugin once on your machine, so your own Sessions load the Plugin the
Marketplace pins. Claude Code reads a Marketplace from the settings only when a Session starts, and
setup wrote the settings after yours started. So setup registers the Marketplace itself, from its
folder, and then installs:

```
claude plugin marketplace add <the Marketplace's folder> --scope project
claude plugin install skillworks@<repo name>-skillworks --scope project
```

Under Sidecar Steering both take `--scope local`. The add writes an absolute path into the
settings, so setup writes the relative path back afterwards. You see each command run, and setup
says whether it succeeded. When it is your first time, Claude Code may ask you to allow each one.

If either fails, setup says so and gives you one command. Quit and restart Claude Code in your
repo, so the new Session registers the Marketplace from the settings. Then run the command setup
gave you, such as:

```
claude plugin install skillworks@<repo name>-skillworks --scope project
```

Only the Skillworks repo keeps a folder source, `skillworks-local`, so a Skillworks developer tests
the Plugin in their own checkout. No other repo points at the Skillworks folder.

## What setup does

Setup runs these steps on the branch you are on.

1. **Seed the Steering.** Setup first asks whether the work goes to a team that does not use
   Skillworks. Then `seed-steering` copies each Seed to its place, keeps a base copy of it in
   `docs/skillworks/.seeds/`, and adds the loop's working folders to `.gitignore`. It stops in a repo with
   no remote. With yes, it does all of this in the Sidecar instead, as
   [Sidecar Steering](#sidecar-steering) says.
2. **Ask for the Tracker.** Setup suggests `github` when `origin` names `github.com`, and `files`
   otherwise. It writes your answer into `tracker` in `docs/skillworks/loop.json`. With `files`, it tells
   you that `.specs/` sits in the Sidecar and never leaves your machine.
3. **Ask for the Target branch.** Setup suggests your remote's default branch, and offers `pr`. It
   writes your answer into `target-branch` in `docs/skillworks/loop.json`.
4. **Point `CLAUDE.md` at the docs.** Setup asks where your ADRs go, and writes your answer into
   `adr-folder` in `docs/skillworks/domain.md`. Then `seed-agent-skills` builds the `## Agent skills`
   block from your answers. The block names your Tracker, your tracker docs and your domain docs, with
   the folder `adr-folder` names, and imports each rule in `docs/skillworks/rules/` with no `paths:`. A
   [Path rule](steering.md#path-rules) gets no import. The block is a Seed, so on a second run the script
   merges it with your edits, as it merges a Steering file.
5. **Preflight.** `skillworks-preflight` checks the tools, the remote, the Target branch
   `docs/skillworks/loop.json` names, and that `CLAUDE.md` imports each rule with no `paths:`. A
   [Path rule](steering.md#path-rules) needs no import. With `github`, it checks the `gh` login
   too, and then creates the `ready-for-agent` label on GitHub. With `files`, it needs no `gh` and
   creates no label. If a check fails, setup stops there. The `CLAUDE.md` block from step 4 is safe to leave: fix the fault and run setup again. Setup runs it as `skillworks-preflight --setup`,
   which skips the checks of the Plugin's pin, because step 6 writes the Marketplace and installs the
   Plugin. Under Sidecar Steering it also checks the import in `CLAUDE.local.md`. A missing import stops
   setup. An import you have not yet approved does not: setup names the approval as the step left.
6. **Write the settings.** Setup writes the Marketplace, the Plugin, the allowlist,
   `"autoMemoryEnabled": false` and the prompt cache keys into `.claude/settings.json`. Then
   `set-co-authored-by` writes your answer on the credit for Claude into `co-authored-by` in
   `docs/skillworks/loop.json`, and rewrites the `attribution` block from it, as
   [Credit for Claude](#credit-for-claude) says. Last, setup runs the Plugin install once on your
   machine.
7. **Report.** Setup says what it wrote and what it kept, and what your team fills in before the loop
   can finish a ticket.
8. **Ask to fill the Reuse map.** When the [Reuse map](reuse-map.md) is not filled, setup asks whether
   to fill it now. On yes, it searches your code and writes the map in the same Session, as
   `/skillworks:update-reuse-map` does. On no, it names that command, so you can run it later. When the
   map is filled, setup asks nothing.

The allowlist holds a read rule as well. `Read(~/.claude/plugins/**)` opens the installed Plugin's
folder to reading. A skill must read its own files, such as the guides `tdd` reads. The loop's driver
gives each of its Sessions a read rule for the Plugin's folder, so this rule is for a Session you run
by hand. Without it the Session stops to ask you before each read outside the repo.

Expect a permission prompt on a first run, at the seeding and at the preflight. The allowlist that clears it is written
in step 6.

## The questions setup asks

Setup asks seven things on a clean repo: whether the work goes to a team that does not use
Skillworks, your Tracker, your Target branch, where your ADRs go, whether commits credit Claude, the
one yes it needs, and whether to fill the Reuse map now. It asks more only where your repo already
holds an answer of its own. Under Sidecar Steering it asks four of them: the Tracker, the Target branch and the credit are already
settled. It also asks for the Steering repo's URL, and asks that only under Sidecar Steering.

| Question | When setup asks it |
|---|---|
| Does the work go to a team that does not use Skillworks? | Always, first. Setup suggests no, so the common answer is one keypress. If the Sidecar already holds `docs/skillworks/loop.json`, an earlier run said yes, and setup suggests yes. Yes turns on [Sidecar Steering](#sidecar-steering). |
| What is the Steering repo's URL? | Only under Sidecar Steering, right after the first question. A team shares its Steering through a [Steering repo](the-loop/sidecar-steering.md#share-the-steering-through-a-steering-repo). Leave it empty to keep the Sidecar as it is. [A Steering repo](#a-steering-repo) says what setup does with a URL. |
| Which Tracker does your team use? | Always. Setup suggests `github` when `origin` names `github.com`, and `files` otherwise, so the common answer is one keypress. If `tracker` in `docs/skillworks/loop.json` already names another answer, setup suggests that one. |
| Which is your Target branch? | Always. Setup suggests your remote's default branch, so the common answer is one keypress, and offers `pr` for one pull request per spec: you name the branch and open the pull request. If `docs/skillworks/loop.json` already names another answer, setup suggests that one. |
| Where do your ADRs go? | Always. Setup writes your answer into `adr-folder` in `docs/skillworks/domain.md`, and every new ADR goes to that one folder. It suggests one folder. On a second run, it suggests the folder `adr-folder` already names, so your answer survives. Else it looks for folders that hold numbered Markdown files, such as `0001-event-sourced-orders.md`, and have `adr` or `decision` in their path. It lists every one it finds, and suggests the one with the most files. Else it suggests `docs/adr`. A repo set up before this question existed stops at preflight until setup runs again, and one run clears the stop. |
| Should commits and pull requests credit Claude? | Always. On a first run setup suggests `hide`, so the common answer is one keypress. If `co-authored-by` in `docs/skillworks/loop.json` already names an answer, setup suggests that one. [Credit for Claude](#credit-for-claude) says what each answer does. |
| Do you agree to the allowlist and to turning auto-memory off? | Always, once, before it writes `.claude/settings.json`. It reads each allowlist entry out, and the memory line and your answer on the credit for Claude with them. The allowlist lets the loop run `git push`, `gh issue close` and `tracker-publish` with no prompt. That is the point, and also the risk. |
| Which do you keep for this overlap: yours, the Seed's, or a blend? | On a second run, when your edit and the newer Seed's change touch the same lines, in a Steering file or in the `## Agent skills` block. Setup shows both sides, and a blend of the two that the agent writes to fit your repo. It asks once for each overlap, and the script writes the one you pick. |
| Which lines of the newer Seed do you want? | When a Steering file, or the `## Agent skills` block, differs from its Seed and has no base copy, because your repo was set up before base copies existed. Setup shows the difference and changes the file only by the lines you pick. |
| Which Marketplace, or which Plugin setting, do you keep? | When `.claude/settings.json` already names the repo's `<repo name>-skillworks` Marketplace or the Plugin with another value. Setup shows both. |
| Which Plugin pin do you keep? | When setup moves a repo off the old `skillworks@skillworks` layout, and the main checkout and the Sidecar pin two different commits. Setup shows both and recommends the Sidecar's. [A repo on the old layout](#a-repo-on-the-old-skillworksskillworks-layout) says more. |
| Keep auto-memory on, or turn it off? | When `.claude/settings.json` says `"autoMemoryEnabled": true`. With memory on, memory files on each machine steer the loop, so it runs differently from one machine to the next. Setup never changes it without asking. |
| Fill the Reuse map now? | Last, and only when the map is not filled. Setup suggests yes. On yes, it fills the [Reuse map](reuse-map.md) from your code in the same Session, and commits nothing. On no, setup names `/skillworks:update-reuse-map`, the command that fills it later. |

## The files setup writes

Review these before you commit them.

| File | What it holds |
|---|---|
| `docs/skillworks/rules/comments.md` | The comments rule. `doc-comments` ships as `none`. |
| `docs/skillworks/rules/determinism.md` | The determinism rule. It ships as a [Path rule](steering.md#path-rules), so it loads when Claude touches a source file: `.cs`, `.ts`, `.tsx`, `.sh`, `.ps1`, `.mjs` or `.py`. `contexts` starts empty. `clock` ships as `TimeProvider`. |
| `docs/skillworks/rules/file-placement.md` | The file placement rule. `slices`, `concerns` and `test-roots` start empty. `max-types-per-folder`, `source-files`, `test-files`, `skip-folders`, `banned-folder-names` and `name-map` ship with a default. `test-placement` ships as `mirror`. |
| `docs/skillworks/rules/testing.md` | The testing rule: your team's taste in tests. It has no settings. |
| `docs/skillworks/rules/words.md` | The words rule. `banned-words` and `skip-folders` start empty. |
| `docs/skillworks/issue-tracker.md` | How the skills read and write each Tracker: the `gh` calls for `github`, and the `.specs/` files for `files`. The ticket shape, and the two conventions the loop leans on. |
| `docs/skillworks/domain.md` | Where your glossary and your ADRs live. `adr-folder` holds your answer on where new ADRs go. |
| `docs/skillworks/adr-format.md` | The shape of an ADR: its template and its optional sections. It starts with the Skillworks shape. |
| `docs/skillworks/placement-checks.md` | The commands that prove placement. It starts with none. |
| `docs/skillworks/review-standards.md` | What the `standards` review checks: the code smells, and your team's own checks. It starts with no check of your own. |
| `docs/skillworks/review-architecture.md` | What the `architecture` review checks: the failures of placement, and your team's own checks. It starts with no check of your own. |
| `docs/skillworks/review-spec.md` | What the `spec` review checks beyond the ticket: your team's own checks. It starts with no check. |
| `docs/skillworks/suite.json` | Your Suite. It starts with no checks, and the loop stops until you add one. |
| `docs/skillworks/loop.json` | The loop's settings. `tracker` holds your answer, `github` or `files`. `target-branch` starts as your remote's default branch. `co-authored-by` holds your answer on the credit for Claude, `show` or `hide`, and starts as `hide`. |
| `docs/skillworks/surfaces.md` | The places a change can have to reach besides its code. It starts with the README and the user docs. |
| `docs/skillworks/deepening-check.md` | What the Deepening check counts as a Strong deepening opportunity, and your team's own checks. `limit` starts as `3`, and `0` turns the check off. |
| `docs/skillworks/simplify-check.md` | What the Simplify check looks for: the four angles, reuse, simplification, efficiency and altitude, and your team's own checks. `enabled` starts as `true`, and `false` turns the check off. |
| `docs/skillworks/reuse.md` | The index of your [Reuse map](reuse-map.md), your team's own list of the code it wants used again. It names no area, and `filled` starts as `false`. Setup writes no area file. |
| `docs/skillworks/.seeds/` | A base copy of each Seed, exactly as setup last copied it, and a README. `agent-skills.md` is the base copy of the `## Agent skills` block, exactly as setup last wrote it. Setup keeps these, and a second run reads them. Do not edit them. |
| `.gitignore` | The working folders: `.spec-loop/`, `.handoff/`, `.claude/worktrees/` and `.context-backfill/`. Each machine has its own, and nobody commits them. Setup also creates `.handoff/`, where `handoff` saves. `.context-backfill/` holds the Answer sheet of the [Context backfill](context-backfill.md). |
| `CLAUDE.md` | The `## Agent skills` block. A second run merges the block with your edits to it. If your repo has `AGENTS.md` and no `CLAUDE.md`, setup edits `AGENTS.md` instead. |
| `.claude-plugin/marketplace.json` | The repo's own Marketplace, named `<repo name>-skillworks`, which pins the Plugin to one commit. [The repo's own Marketplace](#the-repos-own-marketplace) says more. |
| `.claude/settings.json` | The repo's Marketplace, named by the relative path `./`, the Plugin, the allowlist with its read rule for the installed Plugin's folder, `"autoMemoryEnabled": false`, and the prompt cache keys `promptCacheTtl` and `subagentPromptCacheTtl`, each `"1h"`. The four feature defaults below, and the deny list. An `attribution` block, which setup rewrites from `co-authored-by` each time it runs. On a second run, setup adds a cache key that is missing and keeps one your team set. |

The settings turn off four features Skillworks never uses:

- `"autoCompactEnabled": false`: a Session that fills its context stops, and does not carry on in the Dumb zone.
- `"idleCompaction": false`: a Grill stays in one unbroken context when you step away, even if you turn auto-compaction back on.
- `"disableWorkflows": true`: one workflow can start dozens of agents.
- `"disableClaudeAiConnectors": true`: the loop and most repos never use the claude.ai connectors.

On a second run, setup adds a missing key with its default and leaves a key that holds the default
alone. Where a key holds the other value, setup shows you what that costs and asks which to keep.

The settings also deny the tools Skillworks never calls, so they cost no context:

- `permissions.deny`: `AskUserQuestion`, `ReportFindings`, `ScheduleWakeup`, `SendFeedback`, `NotebookEdit`, `CronCreate`, `CronDelete`, `CronList`, `DesignSync`, `EnterPlanMode`, `ExitPlanMode`, `PushNotification` and `RemoteTrigger`. The Grill does the planning, so the plan mode tools are denied too.

Setup never denies a tool Skillworks calls, such as `Skill`, `Agent`, `Bash` or `Read`. On a second
run, setup reads out each default it would add back and adds only what you agree to. It removes no
deny line, so a tool you got back stays back unless you agree to deny it again.

Setup writes nothing under `~/.claude`. Without Sidecar Steering, it leaves
`.claude/settings.local.json` alone.

## Sidecar Steering

Answer yes to the first question when your work goes to a team that does not use Skillworks.
[Sidecar Steering](the-loop/sidecar-steering.md) keeps every Steering file out of their repo. Setup
then writes:

| Where | What |
|---|---|
| The Sidecar: the folder beside your main checkout with `-skillworks` on the end of its name | Every Steering file above and its base copy, under `docs/skillworks/`. The repo's own Marketplace, `.claude-plugin/marketplace.json`, so your repo gets no Marketplace file. `loop.json` with `target-branch` as `pr` and `tracker` as `files`. `CLAUDE.md` with the `## Agent skills` block and its imports. `.claude/settings.json` with the settings, which the loop hands to every Session. |
| `.claude/settings.local.json` in your main checkout | The same settings, for the sessions you start yourself. After each pull that changes the Sidecar's `.claude/settings.json`, the SessionStart hook merges it into this file again and keeps your own entries. [The team's settings](the-loop/sidecar-steering.md#the-teams-settings) says how. |
| `CLAUDE.local.md` in your main checkout | One import of the Sidecar's `CLAUDE.md`, such as `@../shop-skillworks/CLAUDE.md`, so Claude Code loads the team's rules. Setup makes the file when there is none. When you already have one, setup adds the import and changes nothing else in it. |
| Your repo's git exclude file, `.git/info/exclude` | The working folders, `.claude/settings.local.json` and `CLAUDE.local.md`. Git reads it like `.gitignore`, but nobody else sees it. |
| The Sidecar's `.gitignore` | `.specs/`, `landed-commits.tsv` and `waiting-map-changes.jsonl`, so a push of the Sidecar sends only Steering. An older Sidecar gets the file, or a line it lacks, the next time setup runs. |

The repo's tracked files never change: not `.gitignore`, not `CLAUDE.md`, not `.claude/settings.json`.

Under Sidecar Steering, setup also makes the [Team plugin](the-loop/sidecar-steering.md#the-team-plugin),
an empty plugin named `team` in `plugins/team/` in the Sidecar, for your team's own skills. It lists
the Team plugin in the Sidecar's Marketplace, and turns it on for the loop in the Sidecar's
`.claude/settings.json`, with `Skill(team:*)` in the allowlist. A Sidecar that already holds a Team
plugin keeps it as it is. A team already under Sidecar Steering runs setup again before its next run,
so its Sidecar gains the Team plugin.

Setup turns the Team plugin on for your own Sessions too, in `.claude/settings.local.json` in your
main checkout, and installs it on your machine with
`claude plugin install team@<repo name>-skillworks --scope local`. It writes two rules there, and
reads them out with the rest of the allowlist before it writes:

- `Skill(team:*)`, so a Team skill that asks for tools of its own runs with no prompt. The Sidecar's
  `.claude/settings.json` holds it too, for the loop.
- One read rule for the Team plugin's folder, by its full path on your machine, such as
  `Read(//c/Projects/shop-skillworks/plugins/team/**)`. A Team skill reads its extra files with no
  prompt. This rule sits in your local settings alone, because a full path belongs to one machine.
  The loop needs none.

When the install fails, setup prints the one command to run after you restart Claude Code. A pull
that changes the Sidecar's settings keeps your read rule.

One step is left after setup: start `claude` in your main checkout and approve the external import.
Claude Code asks once for each repo. Setup never approves it for you, and finishes without it.
[Approve the import](the-loop/sidecar-steering.md#approve-the-import) says what to do after a refusal.

- **Setup refuses the GitHub Tracker.** An issue on the other team's GitHub would show them
  Skillworks. The specs and tickets live in the Sidecar.
- **Setup asks no credit question.** The other team sees no credit for Claude, so
  `set-co-authored-by` turns Claude Code's own credit off in both settings files.
- **A second run seeds the Sidecar again.** The Steering being in the Sidecar is what turns the mode
  on.

### A Steering repo

Give the Steering repo's URL when your team shares its Steering. Setup puts the URL only in the
Sidecar's own git `origin`. No file in your repo, in the Sidecar's Steering or in your user files
names it, so each repo can have its own Steering repo.

| Your Sidecar | What setup does |
|---|---|
| Not on disk | Clones the Steering repo as your Sidecar. It writes none of the team's Steering, only your repo's git exclude lines, the import in `CLAUDE.local.md` and `.claude/settings.local.json`. You then approve the import, as after any first run. When the Steering repo is empty, it seeds the clone as a first run does. |
| On disk, with no remote, and the Steering repo is empty | Adds the URL as the Sidecar's remote, and tells you to commit and push the Steering. |
| On disk, with no remote, and the Steering repo holds a commit | Stops and writes nothing. Move your local Sidecar away first, then run setup again to clone the team's Steering. |
| On disk, with a remote | Uses the Sidecar as it is. |

An empty answer leaves the Sidecar as it is. Setup never commits or pushes to the Steering repo.

Setup does not write `.git/config`. The Plugin's hook writes three rules there on the first commit it
rewrites in each clone: `trailer.Skillworks-Session.ifExists=addIfDifferent`,
`trailer.Co-Authored-By.ifExists=addIfDifferent` and `trailer.Ticket.ifExists=replace`. They tell git
to replace a `Ticket` line and not to add a line twice on an amend. The hook writes them again when
one goes missing or holds another value.

[Steering](steering.md) says what each of these files does and what your team can change in it.

## Credit for Claude

Setup asks your team one question: should commits and pull requests credit Claude? The one answer,
`show` or `hide`, covers both. `set-co-authored-by` writes it to `co-authored-by` in `docs/skillworks/loop.json`,
which your team commits, so every developer and every loop Session follows it. Then it writes
Claude Code's `attribution` block in `.claude/settings.json` from the answer.

| Answer | What happens |
|---|---|
| `hide`, the default | No commit and no pull request credits Claude. The `attribution` block holds empty strings for `commit` and `pr`. |
| `show` | The Plugin's hook adds the credit line to each commit Claude makes. The line is always `Co-Authored-By: Claude <noreply@anthropic.com>`. The `attribution` block holds an empty string for `commit` and no `pr`, so Claude Code's own pull request credit applies. |

- **Claude Code's commit credit is always off.** Left on, it tells the model to type a credit line,
  and a typed line can push the `Ticket` trailer out of the lines git reads as trailers. The hook
  adds the line instead, in the right place.
- **Pull requests follow the same answer through Claude Code**, by its own `attribution.pr`.
- **The hook refuses a Claude credit line the model typed**, with `show` and with `hide`. The
  Session removes the line and commits again. The hook never touches a line that credits a person.
- **A repo with no answer keeps Claude Code's own credit.** With no `co-authored-by`, the hook adds
  no credit line and refuses none.
- **Setup rewrites the block from your answer each time it runs.** A block someone edited by hand
  comes back into step. To change your mind, run setup again, or run `set-co-authored-by show` or
  `set-co-authored-by hide`.
- **Setup never writes `"attribution": false`.** Claude Code before v2.1.281 rejects it and skips the
  whole file, which drops the allowlist and the Plugin too. Empty strings hide the line on every
  version.
- **Without Sidecar Steering, setup never writes `.claude/settings.local.json`.** It is gitignored,
  so a loop worktree never sees it, and the choice is your team's and not one developer's.

The `Skillworks-Session` trailer stays on every commit, whichever you answer.

## What your team fills in

The Seeds judge nothing until your team fills them in. Before the loop can finish a ticket:

- **`docs/skillworks/suite.json`**: add the checks that prove your code. [The Suite](suite.md) has the whole
  file. [Turn the rules into tests](#turn-the-rules-into-tests) adds the checks for the rules. Name a
  `baseline` too: the quick command, such as a build, that a run checks your Target branch with
  before the Cut.
- **The allowlist** in `.claude/settings.json`: add each tool your Suite runs, such as a build or a
  test runner. A Session with nobody watching cannot ask you, so a missing entry is a Denial.
- **The rules' settings**, as your team settles them.

Then the loop is ready:

```
/skillworks:grill  →  /skillworks:spec-loop <spec#>
```

## Turn the rules into tests

Setup leaves the rules as prose. An agent reads their settings, but no check enforces them. Run
`/skillworks:architecture-tests` after setup to turn the rules into tests your team owns.

Under [Sidecar Steering](the-loop/sidecar-steering.md) it refuses and writes nothing, because a test
that reads Steering would reach the team's build. Setup then names `/skillworks:grill` as the next
step in its place.

For a repo with a history and no glossary, run `/skillworks:context-backfill` first. It fills your
glossary and your ADRs once, from your code and your history, and writes nothing until you accept
it.
Setup names it as the next step when a commit touches a file setup does not write, and your repo has
no `CONTEXT.md` and no `CONTEXT-MAP.md`. [Context backfill](context-backfill.md) says how it works.

- **What it reads.** Each rule in `docs/skillworks/rules/` and the settings at its end, `CONTEXT-MAP.md`
  where your repo has one, and your repo's languages and test runners.
- **What it asks.** Which rules your team wants enforced. It recommends the rules whose settings are
  filled in, because a rule with empty settings judges nothing.
- **How it chooses.** For each rule and each language, it picks one of two ways. A **common tool** for
  the language, where one fits, such as dependency-cruiser for TypeScript or ArchUnitNET for .NET. It
  prefers a tool your repo already has. Or a **starter test** in your own language and test runner,
  which reads the rule's settings at every run and checks the files. Some rules no tool or file check
  can prove, and it leaves those to your team and says why.
- **How it proves each test.** It writes each test red first, on a breach it builds for the test, so
  you know the test can fail. Then it runs the test on your code and proves it green. A rule your code
  breaks today is reported to you, and never weakened. You choose: fix the code, or change the setting.
- **What it writes.** You approve each write before it happens:
  - `docs/skillworks/suite.json`: each test's command, with the `ignores` that keep it asleep. Where
    the file names no `baseline` yet, it writes one: the quickest command that shows your code
    compiles, such as a build of your .NET solution. A run checks your Target branch with it before
    the Cut.
  - `docs/skillworks/placement-checks.md`: both tables, which check proves which rule, and the exact
    command that runs each check.
  - `.claude/settings.json`: the command of any new tool, in the allowlist. It writes the entries with
    `allow-commands`, which adds each missing entry and removes none. Claude Code can turn down a
    write to this file, even one you approve. If it does, the skill shows you the exact entries and
    the file, and asks you to add them. It reads the file back before it calls the step done, and its
    report names any entry still missing, because the loop can hit a Denial on that command.

Run it again when your team adds a language or a rule. A second run tests only what is new, and keeps
every test you already have. It also names each test that still reads a dropped value of a setting,
such as `doc-comments: true` or `false`. Change that value and that test by hand.

## Run setup again

A second run repairs, and brings in a newer Seed after a Plugin update. A Plugin update alone never
changes your Steering.

### Each Steering file

Setup compares three versions of each Steering file: the base copy in `docs/skillworks/.seeds/`, your
file, and the Plugin's current Seed. The base copy is the Seed as setup last copied it, so setup can
tell your edits from the Plugin's. It says what it did to each file in one line:

| Outcome | When | What setup does |
|---|---|---|
| `wrote` | The Seed is new to your repo, or the file is missing. | Writes the file and its base copy. |
| `updated` | You never edited the file, and the Seed moved on. | Replaces the file and its base copy with the new Seed, and shows the change. |
| `kept ..., which you edited` | You edited the file, and the Seed did not move. | Nothing. |
| `kept ..., the same as the seed` | Your file and its base copy are the same as the Seed. | Nothing. |
| `kept ..., the same as the seed, and brought its base copy up to the seed` | Your file is the same as the Seed, and its base copy is an older Seed. | Replaces the base copy with the Seed. |
| `kept ..., the same as the seed, and wrote its base copy` | Your file is the same as the Seed, and has no base copy. | Writes the base copy. |
| `merged` | You edited the file, and the Seed moved on in other lines. | Applies the Seed's change, keeps your edit, and shows the change. |
| `asks` | Your edit and the Seed's change touch the same lines. | Shows both sides and a blend of the two, and asks which to keep. |
| `kept ..., which differs from the seed` | The file has no base copy, because your repo was set up before base copies existed. | Shows the difference, and asks which lines to take. |
| `kept ..., as you settled it` | You decided on a file with no base copy. | Keeps the file as you left it, and writes its base copy. |

The labels on a shown change say what each side holds:

| Outcome | `---` side | `+++` side |
|---|---|---|
| `updated` | `old-seed/`: the old Seed, which you never edited | `new-seed/`: the new Seed |
| `merged` | `yours/`: your file | `merged/`: your file with the Seed's change applied |
| `kept ..., which differs from the seed` | `yours/`: your file | `seed/`: the current Seed |

An overlap can take a blend in place of either side. The agent writes a blend of your edit and the
Seed's change to fit your repo, and shows it beside both sides. If you pick it, the script writes the
blend in place of the overlap, and the base copy takes the new Seed. The agent writes nothing into
your file itself.

The `## Agent skills` block merges like a Steering file. Setup compares the block in `CLAUDE.md` with
its base copy, `docs/skillworks/.seeds/agent-skills.md`, and with the block your answers build today. It
says what it did in the same outcome lines, names the block by its file, and asks the same questions,
with a blend for an overlap. The block runs from its heading to the next `## ` heading, and setup
changes nothing outside it. When a rerun brings `paths:` to a rule, as it does for `determinism.md` in a
repo set up before that rule was a [Path rule](steering.md#path-rules), the block loses that rule's
import.

Setup writes a deleted Steering file again. Every step of the loop needs its file, so a file never
stays deleted. To use less of a file, empty it down, and keep the file.

Setup changes no file until you have answered every question. A file with no base copy is a question too,
so while one waits, setup changes no other file either. Then it writes the files you decided on and
their base copies, all in one run.

A file with no base copy gets one after you decide on it, even if you take no lines. From then on,
setup can merge it like any other file.

Setup commits nothing. Review each changed file before you commit.

### A repo set up in `docs/agents/`

Setup used to write the Steering in `docs/agents/`. Other tools write there too, so the Steering now
lives in `docs/skillworks/`, and setup moves a repo's Steering from `docs/agents/` to
`docs/skillworks/` for you.

- **When it moves.** `docs/agents/` holds a Steering file, and `docs/skillworks/` holds none. When
  both folders hold Steering files, setup moves nothing.
- **What it moves.** Only the Skillworks files: each Steering file, the base copies in
  `docs/agents/.seeds/`, and each file in `docs/agents/` that `suite.json` names, such as a
  Dockerfile. It changes those paths in `suite.json`, and changes each `@docs/agents/...` import in
  `CLAUDE.md` to the new path. A file git tracks moves with `git mv`, so git sees a rename.
- **What it leaves.** Every other file in `docs/agents/` stays where it is, so another tool still
  finds its files. Nothing is left at a path setup moved.
- **What it says.** Setup lists each file it moved, by its old and its new path, as
  `moved docs/agents/domain.md to docs/skillworks/domain.md`. Read the list, and put back any file
  another tool still needs.

A run that stops for a question moves nothing yet. It lists each move as `would move`, and makes it
on the run that has every answer.

### A repo on the old `skillworks@skillworks` layout

Setup used to name one Marketplace, `skillworks`, in every repo. Claude Code keeps one source for each
Marketplace name on a machine, so two repos on one machine took the Plugin from each other.

Run setup again to move a repo that turns on `skillworks@skillworks` over to a Marketplace of its
own. Setup keeps the commit the repo pinned, so the move changes no Plugin version. You edit no file
by hand.

Until you do, `spec-loop` and `skillworks-preflight` stop the repo. They say the repo turns on
`skillworks@skillworks` with no Marketplace of its own, and tell you to run
`/skillworks:skillworks-setup` again. Setup's own preflight skips that check, so setup can make the
move.

- **What it removes.** The old `skillworks` entry in `extraKnownMarketplaces` and the old
  `skillworks@skillworks` line in `enabledPlugins`, in every settings file setup writes. It writes
  the new ones in their place.
- **The pin it keeps.** The old GitHub `ref` becomes the `sha` of the new Marketplace.
- **Two pins.** Under Sidecar Steering, the main checkout's `.claude/settings.local.json` and the
  Sidecar's `.claude/settings.json` can hold two different refs. Setup shows you both and asks which
  to keep. It recommends the Sidecar's, because every loop Session reads it.
- **No pin.** An old entry that is not a GitHub source counts as no pin, and so does a `ref` that is
  not a full commit, such as a branch name. Setup then pins the tip of Skillworks main, as on a new
  repo.

Setup never removes the machine-wide `skillworks` Marketplace, because repos still on the old layout
read it. When you have moved every repo on your machine, remove it by hand:

```
claude plugin marketplace remove skillworks
```

### The other outputs

- **The label.** With `github`, a label that is there is left alone.
- **`.gitignore`.** Setup adds only the working folders it does not name yet. It never adds one twice.
- **`CLAUDE.md`.** Setup merges your edits to the `## Agent skills` block, as
  [Each Steering file](#each-steering-file) says. It writes a deleted block again, never adds a second
  copy, and leaves every other section alone.
- **`.claude/settings.json`.** Setup adds the allowlist entries that are missing and removes none. It
  rewrites the `attribution` block from `co-authored-by` in `docs/skillworks/loop.json`. It adds `promptCacheTtl` or `subagentPromptCacheTtl`
  where one is missing, and keeps a value your team set. It sets `autoMemoryEnabled` to `false` where
  nothing sets it, and asks before it changes a `true`. It leaves every other key as you have it.
