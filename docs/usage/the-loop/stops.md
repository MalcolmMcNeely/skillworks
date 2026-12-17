# When a step fails

Part of [the Dev loop](../the-loop.md).

```mermaid
flowchart TD
    step["A step ends"] --> ran{"Session could run?"}
    ran -- no --> stop(["Stop: FAIL line"])
    ran -- yes --> blocked{"Says BLOCKED?"}
    blocked -- yes --> blockedstop(["Stop: STOP line, no Nudge"])
    blocked -- no --> checks{"Facts pass?"}
    checks -- yes --> next(["Next step"])
    checks -- "work still owed" --> nudges{"Two Nudges sent?"}
    nudges -- no --> nudge["Nudge<br/>resume and name what is owed"] --> checks
    nudges -- yes --> stop
    stop --> denial{"Denials listed?"}
    blockedstop --> denial
    denial -- yes --> bypass["Hint: rerun with --bypass"]
    denial -- no --> rerun["Rerun: Keep, then build again"]
    bypass --> rerun
```

**A Nudge.** A Session can stop before its work is done: no report written, nothing committed, the
ticket still open. The script then resumes that same Session and names what is still owed, so it
carries on with what it knows. The Nudge also says that nobody will answer a question, and what to do
with a choice the Session put to a person. That part follows the kind of step:

- **A step that builds** (the build, `fix` and the Cut) makes that Choice itself, within what its
  step allows, and writes a `CHOSE` line.
- **A step that judges** (the three reviews, `sweep`, the Deepening check, the Simplify check, the
  drift check and the Name check) makes no
  Choice. A review reports the choice as a finding, and a check gives the Verdict.
- **Finishing** closes the ticket, with the question and the build's answer in the Closing note.

Every Nudge also says that a command left in the background was stopped, and when to answer
`BLOCKED`. Two Nudges are the limit. A step that still owes work after them stops the loop. A
Session that could not run at all, such as one that ended in an error or never loaded its command,
gets no Nudge. It stops the loop at once.

**A Nudge for the Cut.** The Cut is Nudged too, when the Tracker holds no ticket after it. Its Nudge
names what is missing and the command that records it, then ends as every Nudge does. Each Nudge
writes a `NUDGE` line. A Cut that still filed nothing after two Nudges stops the loop with a `STOP`
line, as [the tickets](tickets.md) says.

**A Nudge for the checks.** The Deepening check, the Simplify check, the drift check and the Name
check are Nudged too, when the Tracker holds
no report after them, and so are their re-checks, when the Tracker holds no new report. The Nudge
names what is missing and the command that records it, then ends as every Nudge does, and writes a
`NUDGE` line. A check that still recorded nothing after two Nudges stops the loop with a `STOP`
line. Only a missing report earns a Nudge. A report with no Verdicts list, a Deepening report with no
`### Strong` list, a Simplify report with no `### Findings` list, a tree left changed and a non-zero exit stop or warn as before, with no Nudge.

**A Blocked step.** A Session that cannot do its work begins its report with a line that starts
with `BLOCKED`, as [Sessions](sessions.md#nobody-answers-in-the-loop) says. The script reads only the
first line of the report that is not empty, so a `BLOCKED` lower down does not count. It reads it
after the facts that show the Session could run, and before the facts that show the work was done. A
Blocked step stops the loop at once, at that step, even when every fact passes. A Blocked build stops
the loop before the reviews run. No Nudge is sent, and a Blocked answer to a Nudge gets no second
Nudge. The script reopens the ticket if it is closed. The `STOP` line names the ticket, the step and
the Session's own line, then lists the Denials of that result and the hint, as below:

```
STOP  #203 step build is Blocked: BLOCKED .claude/settings.json: the write was refused as a sensitive file.
      Its worktree is at .claude/worktrees/spec-200/ticket-203. See ...
```

A Blocked Cut, Deepening check, Simplify check, drift check or Name check stops the loop the same
way, and its `STOP` line names the check.

**A fault Finishing may not fix.** Finishing fixes nothing, so a fault it finds is not a stop. It
writes a line that starts with `DEPARTS`, with the fault and why it may not fix it, and the loop goes
on. The list at the end of the run shows every Departure first. A question the ticket puts to a
person does not stop Finishing either: it closes the ticket, with the question and the build's
answer in the Closing note, as [Sessions](sessions.md#nobody-answers-in-the-loop) says.

The Cut answers Blocked when `issue-tracker.md` holds no section "The ticket shape", which the
script does not check for. It answers Blocked for a missing `issue-tracker.md` or `domain.md` as
well. It answers Blocked too when `tracker-publish tickets` stopped twice on the same fault, and its
line names the command. So the run stops before it builds a spec that is half cut. A spec that holds
a ticket skips the Cut, so publish the missing tickets before you run the loop again, with the same
`tracker-publish tickets` command. The ticket files are in the Cut's worktree, at
`.claude/worktrees/spec-<spec>/cut/.spec-loop/<spec>/tickets/`.

A review answers Blocked when its review file is missing, and its line names the file. The sweep
does the same when `comments.md` is missing. That can happen only when the file goes missing after
the run starts, because the script checks for it before any ticket, as "A missing Steering file"
below says.

A build answers Blocked for a missing file too, when it is `loop.json`, `issue-tracker.md` or
`suite.json`, and for a ticket that has an open blocker. The script picks only a ticket with no open
blocker, so that can happen only when a blocker opens after the pick.

The Deepening check answers Blocked for a missing file as well, when it is `loop.json`,
`issue-tracker.md`, `domain.md` or `deepening-check.md`. It answers Blocked too when `spec-commits`
or `tracker-publish deepening-check` refused twice, and its line names the command.

The Simplify check answers Blocked for a missing file as well, when it is `loop.json`,
`issue-tracker.md` or `simplify-check.md`. It answers Blocked too when `spec-commits` or
`tracker-publish simplify-check` refused twice, and its line names the command.

The drift check answers Blocked for a missing file as well, when it is `loop.json`,
`issue-tracker.md`, `surfaces.md` or `domain.md`. It answers Blocked too when `spec-commits` or
`tracker-publish drift-check` refused twice, and its line names the command.

The Name check answers Blocked for a missing file as well, when it is `loop.json`,
`issue-tracker.md` or `domain.md`. It answers Blocked too when `spec-commits` or
`tracker-publish name-check` refused twice, and its line names the command. The Name re-check does the
same for a missing file and for `tracker-publish name-check`.

**A stop.** Every other failure stops the run where it stands. The one rescue is the round a red Suite
goes, in [the Suite](steps.md#the-suite). The script reopens the ticket, because `finish` may have closed it before its work
reached the Target branch, and the loop only picks open tickets. If this run landed a ticket before
the stop, [the full run](full-run.md) runs next. The `FAIL` line in the log names the worktree and the files to read:

```
FAIL  #203 step fix failed check ticket-open. Its worktree is at .claude/worktrees/spec-200/ticket-203. See ...
```

**An error the driver did not expect.** A fault in the script itself, or a Ctrl+C, can end the run
where no step planned a stop. The script opens the ticket again, because `finish` may have closed it.
It writes the traceback to the log, then a `FAIL` line, then the Departures, the Choices and the Hand
checks. The full run does not start, so a fault in the script does no more harm. Rerun with `spec-loop <spec>`:

```
FAIL  the driver met an error it did not expect, KeyError: 'session_id'. The traceback is above in .spec-loop/200/loop.log. Rerun with: spec-loop 200
```

**A spec in another shape.** Before any ticket, the script reads the spec's [counted
shape](the-grill.md#the-spec). A spec it cannot count stops the loop there, before a
ticket is claimed or a Session started. The `ABORT` line names each fault. Fix the spec on the
Tracker and run the loop again:

```
ABORT spec #200 is not in the shape the loop counts, so no ticket was started.
      Fault: ## User Stories skips 3: it goes from 2 to 4
      Fault: a Surface item under ## Surfaces opens with no bold name: - The README: says so.
      /skillworks:grill writes a spec in the shape the loop counts. Write it in that shape, and run the loop again.
```

**A second loop on a spec.** Before anything else, the script checks that no other loop on this
machine is running the same spec. Two loops on one spec would build the same ticket, so the second
one stops before it builds anything. It writes nothing to the running loop's log. The `ABORT` line
names the spec and the running loop's log. Watch that loop, or run this one again once it has ended.
A loop on another spec is not stopped:

```
ABORT spec 7 already has a loop running on this machine, so this one started nothing. Read the running loop's log at C:/code/shop/.spec-loop/7/loop.log
```

**A branch rewritten under the list.** Under [Sidecar Steering](../steering.md), no commit on the
spec's branch is read for its `Ticket:` trailer. Each time a ticket Lands, the loop adds its commits
to a list in the Sidecar, `landed-commits.tsv`, while it still holds the Turn. The landing, the
other side of a conflict, `spec-commits`, the drift check, the Name check and `review-changes` read
that list to find a ticket's commits. A commit that is not on the list, such as one you made by hand,
counts toward no ticket, even when its message holds a `Ticket:` line.

Before the loop reads the list, it checks that the Target branch on `origin` still holds every
commit the list names. A force-push or a rebase of the branch can drop one. The loop then cannot
tell which commits are a ticket's, so it stops and guesses none. Before any ticket, the line is a
`STOP` line. At a landing it is a `FAIL` line, and the ticket is open again:

```
STOP  feature/PROJ-12/slug on origin no longer holds commit 4c1d9e2f7a0b3c5d8e6f1a2b3c4d5e6f7a8b9c0d, which the Sidecar lists as Landed for ticket 12/2. feature/PROJ-12/slug was rewritten under the list, so the loop cannot tell which commits are a ticket's, and it guesses none. Put the commit back on feature/PROJ-12/slug, or take its line out of C:/code/shop-skillworks/landed-commits.tsv, and run again.
```

Push the commit back to the branch, or take its line out of the list by hand. Each line is the
branch, the commit and the ticket, with a tab between them. The list is a plain file, and the
Sidecar never commits it, so it has no history to read.

**A rule with no import.** Before any ticket, and before a dry run prints its plan, the script checks
that `CLAUDE.md` imports each rule in `docs/skillworks/rules/` that has no `paths:`. It reads both from the
repo's top level, or from the Sidecar under [Sidecar Steering](sidecar-steering.md). Only a rule with no
`paths:` stops the run when its import is missing, because it would not load into any step. A rule whose
frontmatter cannot be read counts as one. A [Path rule](../steering.md#path-rules) needs no import, and one
that is wrong brings a `WARN` line and stops nothing. The `ABORT` line names the rule and the line to add.
It is the same check, and the same words, as setup's preflight:

```
ABORT docs/skillworks/rules/words.md has no import in CLAUDE.md, so it does not load into a session. Add this line to CLAUDE.md: @docs/skillworks/rules/words.md
```

**A missing import of the Sidecar's `CLAUDE.md`.** Under [Sidecar Steering](sidecar-steering.md),
Claude Code loads the team's rules through one import in `CLAUDE.local.md`, in the checkout you cloned.
Before any ticket, and before a dry run prints its plan, the script checks that the import is there.
Without it, or with no `CLAUDE.local.md` at all, no step would get the rules, so the loop stops. The
fix is to run `/skillworks:skillworks-setup` again, which writes the import. A run started in a worktree
reads the same file in the checkout you cloned. `skillworks-preflight` stops the same way, in setup too,
with `FAIL` in place of `ABORT`:

```
ABORT C:/code/shop/CLAUDE.local.md has no import of the Sidecar's CLAUDE.md, so the team's rules do not load into a session. Run /skillworks:skillworks-setup again to write the import.
```

**An import that is not approved.** Claude Code skips that import until you approve it, so the script
checks the approval next. It reads the approval from Claude Code's own user file, and never writes it. A
user file that is missing or cannot be read counts as not approved. The fix is to start `claude` in the
checkout you cloned and approve the external import. After a refusal Claude Code does not ask again, so
the line also says how to approve it by hand. [Approve the import](sidecar-steering.md#approve-the-import)
gives each step:

```
ABORT the import of the Sidecar's CLAUDE.md in C:/code/shop/CLAUDE.local.md is not approved, so the team's rules do not load into a session. Start `claude` in C:/code/shop and approve the external import. After a refusal Claude Code does not ask again. Then, with Claude Code closed, set hasClaudeMdExternalIncludesApproved to true by hand in C:/Users/you/.claude.json, in the entry "C:/code/shop" under "projects".
```

`skillworks-preflight` stops the same way, with `FAIL` in place of `ABORT`. Setup's own preflight does
not stop here, because you can approve the import only after setup writes it. It prints the same words on
a `warn` line, as the one step left to take.

**A missing Steering file.** Before any ticket, and before a dry run prints its plan, the script checks
that each file setup seeds is in the repo. It reads the same list of files that setup writes from, so
a Seed that a newer Plugin adds is checked too. A step that needs a missing file would stop in the
middle of a ticket, so the loop stops first. The `ABORT` line names the file and says to run setup,
which writes the file again:

```
ABORT docs/skillworks/review-standards.md is missing, and setup seeds it. Run /skillworks:skillworks-setup to write it again.
```

**No ADR folder.** Before any ticket, and before a dry run prints its plan, the script reads
`adr-folder` from the YAML block at the end of `docs/skillworks/domain.md`. It names the one folder every
new ADR goes to. A missing file, a missing block, a missing `adr-folder` and an empty one each stop
the loop, so no ADR is written to a folder nobody chose. The fix is to run setup, which asks where
your ADRs go and writes the answer. Setup's preflight stops the same way, with `FAIL` in place of
`ABORT`:

```
ABORT docs/skillworks/domain.md names no adr-folder. Run /skillworks:skillworks-setup to choose the folder new ADRs go to.
```

**A Plugin at another commit than the pin.** Before any ticket, and before a dry run prints its
plan, the script reads the commit the repo's Marketplace pins and the commit Claude Code has
installed for this checkout. Every Session of the run loads the installed Plugin, so a Plugin at
another commit would build the whole spec with the wrong skills. The `ABORT` line names both commits
and the command that moves the install, with the scope filled in. It is the same check as
`skillworks-preflight`:

```
ABORT skillworks@shop-skillworks is installed at 4c1d9e2f7a0b, and its Marketplace pins 8e6f1a2b3c4d. Run: claude plugin update skillworks@shop-skillworks --scope local
```

A repo that still turns on `skillworks@skillworks`, and has no Marketplace of its own, stops the same
way, and the line says to run `/skillworks:skillworks-setup` again to move it over. The Skillworks
repo turns on `skillworks@skillworks-local`, so neither check runs there.

The pin check finds `skillworks` in the Marketplace by its name. The [Team plugin](sidecar-steering.md#the-team-plugin)
beside it, listed first or second, changes nothing in the check.

**No Team plugin in the Sidecar.** Under [Sidecar Steering](sidecar-steering.md), before any ticket,
and before a dry run prints its plan, the script checks that the Sidecar holds the
[Team plugin](sidecar-steering.md#the-team-plugin) in `plugins/team/`. Without it, no step would get
your team's skills, so the loop stops. Every team under Sidecar Steering meets this stop once, after the
update that brings the Team plugin. The fix is to run `/skillworks:skillworks-setup` again, which makes
it:

```
ABORT the Sidecar holds no Team plugin at C:/code/shop-skillworks/plugins/team/, so no Session of the run would have the team's skills. Run /skillworks:skillworks-setup again to make it.
```

**A Team plugin not installed on this machine.** Next, the script reads the plugins Claude Code has
installed for the checkout you cloned, from the same `claude plugin list --json` the pin check reads.
A Team plugin that is not installed there stops the loop. The fix is the one command the line prints,
with local scope:

```
ABORT team@shop-skillworks is not installed on this machine, so no Session of the run would have the team's skills. Run: claude plugin install team@shop-skillworks --scope local
```

**A Team plugin part that cannot work.** Between those two checks, the script looks inside the Team
plugin. Four parts stop the loop, because each one either never works or takes a Session over. Each
line names the part, why, and what to use instead.

An output style, in `output-styles/` or named by `outputStyles` in the manifest. The Plugin forces its
own style, so the team's style never applies. Put what it says in a rule in the Sidecar's
`docs/skillworks/rules/`, and delete the style:

```
ABORT the Team plugin holds an output style at C:/code/shop-skillworks/plugins/team/output-styles/, which never applies, because the Plugin forces its own. Put what the style says in a rule in the Sidecar's docs/skillworks/rules/ instead.
```

A `settings.json` that names an `agent`. That agent would run every Session, the loop's steps too.
Take the `agent` key out. Keep the agent in `agents/`, so a Session can call it by name:

```
ABORT the Team plugin's settings file C:/code/shop-skillworks/plugins/team/settings.json names the agent reviewer, which would take over every Session. Take the agent key out, and keep the agent in C:/code/shop-skillworks/plugins/team/agents/ for a Session to call by name.
```

A workflow, in `workflows/`. Setup turns workflows off, so it never runs. Write its steps as a Team
skill:

```
ABORT the Team plugin holds a workflow at C:/code/shop-skillworks/plugins/team/workflows/, which never runs, because setup turns workflows off. Write its steps as a Team skill in C:/code/shop-skillworks/plugins/team/skills/ instead.
```

Rules, in `rules/`. Claude Code does not read rules from a plugin. Move them to the Sidecar's
`docs/skillworks/rules/`:

```
ABORT the Team plugin holds rules at C:/code/shop-skillworks/plugins/team/rules/, which Claude Code never reads from a plugin. Move them to the Sidecar's docs/skillworks/rules/ instead.
```

**A Team `bin` script named as a Plugin command.** A script in the Team plugin's `bin/` with the same
name as a Plugin command, such as `tracker-show`, would run in place of the Plugin's, or the Plugin's in
place of it. A name that matches once its extension is dropped, such as `tracker-show.sh`, counts too.
The fix is to rename the Team script:

```
ABORT the Team plugin's bin script C:/code/shop-skillworks/plugins/team/bin/tracker-show has the same name as the Plugin command tracker-show, so one of the two would run in place of the other. Rename the Team script.
```

`skillworks-preflight` stops the same way for each stop in this section, with `FAIL` in place of
`ABORT`. Setup's own preflight checks none of them, because setup makes the Team plugin and installs
it after its preflight. With Steering in the repo, no check looks for a Team plugin.

A Session you start yourself does not stop on a missing Team plugin, a Team plugin not installed, or
any of the four parts. It starts, and it warns you with the same fix. The warning about the install
says to start a new Session after it, because a Session loads its plugins when it starts. Only the run
checks the `bin` names.

**An old `"target-branch": "spec"`.** PR mode was called spec mode, and its value was `"spec"`.
Before any ticket, and before a dry run prints its plan, the script reads `target-branch`, and it
refuses `"spec"`. It never reads it as `"pr"`. The fix is one edit: write `"target-branch": "pr"` in
`docs/skillworks/loop.json`. Setup's preflight, and every script that reads the setting, stop with the
same words:

```
ABORT docs/skillworks/loop.json says "target-branch": "spec", and spec mode is now PR mode. To go on, write "target-branch": "pr" in docs/skillworks/loop.json.
```

**A spec with no commit to read.** Before the Deepening check, the Simplify check, the drift check,
the drift re-check and the Name check, the
script looks up the spec's commits the way `spec-commits` does. Every Landed ticket's commit names its
ticket in a `Ticket:` trailer, so a spec with no such commit after the base commit and no closed
ticket means the lookup broke. A closed ticket with no such commit gets a line of its own, as [the
Keep](#restarting-a-stopped-run-the-keep) shows. The loop stops with a `STOP` line and runs no check,
so a broken lookup never reads as a clean report. The spec stays open, and the full run still runs
first:

```
STOP  spec #200 has no commit after the base commit 7c41e0a9d2f3b8c56e1a4d7f09b2c3e8a5d6f1b4 whose Ticket: trailer names one of its tickets. Every Landed ticket's commit names it, so the lookup broke. The Deepening check did not run and the spec stays open.
```

Check that `git log` on the Target branch shows each Landed ticket's `Ticket:` trailer, and run the
loop again. Under Sidecar Steering, the line says "that the list in the Sidecar holds for one of its
tickets" in place of the trailer. Check the list in the Sidecar instead, as "A branch rewritten
under the list" above says.

**A Deepening report the loop cannot read.** After the last ticket, the script runs [the Deepening
check](deepening-check.md). No Deepening report after two Nudges, a report with no `### Strong`
list, or a Blocked Deepening check stops the loop with a `STOP` line, and the spec stays open. A
Deepening check file whose YAML block names no whole `limit` stops it before the check runs:

```
STOP  docs/skillworks/deepening-check.md names no whole limit in the YAML block at its end, so the Deepening check did not run. Run /skillworks:skillworks-setup to write it again.
```

**A deepening ticket that fails.** Each [deepening
ticket](deepening-check.md#the-deepening-tickets) is built like any ticket, so a failed one stops
the loop with its `FAIL` or `STOP` line, as any failed ticket does. The drift check does not run on
half-changed code. The Keep and the restart work as they do for any ticket.

**A Simplify report the loop cannot read.** After every deepening ticket has Landed, the script runs
[the Simplify check](simplify-check.md). No Simplify report after two Nudges, a report with no
`### Findings` list, or a Blocked Simplify check stops the loop with a `STOP` line, and the spec stays
open:

```
STOP  the Simplify report on spec #200 holds no ### Findings list, so no cleanup was read and the spec stays open. Read it at .spec-loop/200/simplify-check.md
```

**A simplify ticket that fails.** [The simplify ticket](simplify-check.md#the-simplify-ticket) is
built like any ticket, so a failed one stops the loop with its `FAIL` or `STOP` line, as any failed
ticket does. The drift check does not run on half-changed code. The Keep and the restart work as they
do for any ticket.

**A drift report that leaves work owed.** After the Simplify check, the script [counts the drift
check's Verdicts](drift-check.md#the-count). No report, a report with no `### Verdicts` list, or a Contradicts
stops the loop with a `STOP` line, and the spec stays open. A Gap does not stop it at once: the loop
builds its Gaps in [one round](drift-check.md#the-gap-round). A Gap still left after that round stops the loop.
Every ticket has landed by then, so there is nothing to Keep, and the full run still runs before the
loop ends. The line names each Gap left:

```
STOP  the drift check still finds 2 Gaps on spec #200 after the Gap ticket was built, and the loop goes round once. A person decides.
      Gap: S4 is Missing: No code writes the NOTE lines.
      Gap: The user docs has no Verdict
      Read it at .spec-loop/200/drift-re-check.md
```

The loop built these once and they are still owed, so a second build would most likely miss again.
Read the report, build what is owed in a ticket of its own or change the spec, and run the loop again.

**A Name report the loop cannot read.** After the drift check, the script runs [the Name
check](name-check.md). No Name report, or a report with no `### Renames` list, stops the loop with
a `STOP` line, and the spec stays open. A rename does not stop it: the loop builds it in [the rename
ticket](name-check.md#the-rename-ticket).

**A rename not made.** After the rename ticket Lands, [the Name re-check](name-check.md#the-name-re-check) gives
each rename Done or Not done. A rename Not done, one with no Verdict, or one with two stops the loop.
So does a Name re-check that recorded no new report, or one with no `### Verdicts` list. The full
run still runs first. The line names each rename not made:

```
STOP  the Name re-check finds 1 rename not made on spec #200 after the rename ticket was built. A person decides.
      Not made: Batch is Not done: Batch is still the name in two files.
      Read it at .spec-loop/200/name-re-check.md
```

The loop built the rename once and it is still owed. Make it in a ticket of your own, and run the loop
again.

**A name that cannot hold a spec.** In PR mode the grill asks you to name the spec's branch before
its first question, and runs the `spec-branch` command with that name. The command ends its line with
`Nothing was pushed.`, and the grill asks you for another name. It refuses the default branch, which
it finds from `origin/HEAD`:

```
FAIL  trunk is the default branch, and a spec needs a branch of its own. Name another. Nothing was pushed.
```

A name an open spec holds:

```
FAIL  Open spec 12 already names feature/PROJ-12/slug. Name another. Nothing was pushed.
```

Name the branch the way your team names its branches. Skillworks never checks the name against a
pattern. When `origin` names no default branch, the command stops and says to run
`git remote set-head origin --auto`.

**A branch that cannot hold a design.** `/skillworks:context-backfill` writes on the branch you start
it on. In PR mode it refuses two branches, and ends its line with `Nothing was written.` Each of its
commands, `context-backfill check`, `context-backfill history` and `context-backfill apply`, checks
the branch first, so none of them writes a file, makes a commit or pushes on a refused branch. The
default branch:

```
FAIL  this checkout is on trunk, and trunk is the default branch. Make a branch of your own, switch to it, and start again. Nothing was written.
```

No branch, as after `git switch --detach`:

```
FAIL  this checkout is on no branch. Make a branch of your own, switch to it, and start again. Nothing was written.
```

Make your branch the way your team names its branches, such as
`git switch -c feature/PROJ-12/slug origin/<your default branch>`, and start again.

**No `loop.json`.** A command that reads `docs/skillworks/loop.json`, such as `tracker-publish`,
`spec-loop`, `land-ticket` or `context-backfill`, stops when the file is missing:

```
FAIL  docs/skillworks/loop.json is missing. Run seed-steering to write it.
```

Run `/skillworks:skillworks-setup`, which writes it, and run the command again.

## Restarting a stopped run: the Keep

To restart, run the same command again: `spec-loop <spec>`.

It first does a **Keep** on the worktrees the stopped run left behind. For each one, it commits any
uncommitted work to the Job branch, removes the worktree, and renames the Job branch out of the way,
to `spec-loop/<spec>/ticket-<n>-kept-1`. A Keep discards nothing. The log says what it kept:

```
KEPT  ticket-203 held uncommitted work. The whole attempt is on branch spec-loop/200/ticket-203-kept-1
```

**Held** means the worktree had uncommitted work, and the Keep committed it. **Clean** means it had
none. Either way, the attempt is on that branch if you want to read it.

Then the run starts the first open ticket again from the Target branch, with a Fresh build Session.

A ticket closed with no Landed commit gets a `STOP` line that names it. A run can close a ticket and
then end before its commit reaches the Target branch. The rerun picks only open tickets, so it skips
that ticket and finds no commit of the spec. The line names each closed ticket:

```
STOP  spec #200 has no commit after the base commit 7c41e0a9d2f3b8c56e1a4d7f09b2c3e8a5d6f1b4 whose Ticket: trailer names one of its tickets. #203 is closed with no Landed commit. Reopen it, then rerun with: spec-loop 200. The Deepening check did not run and the spec stays open.
```

Reopen it by hand, and run the loop again.

## A Denial, and `--bypass`

A **Denial** is a tool call Claude Code turned down because the Session had no permission for it: a
write to a protected path, or a command no allow rule names. A Session with nobody watching cannot ask
you, so a Denial is final. A write under `.claude/` is always turned down in the default mode, whatever
your allow rules say.

Many Denials are worked around. When a step stops and its result lists Denials, the `FAIL` line names
each one and adds a hint. So does the `STOP` line of a Blocked step, of a Cut that filed no tickets,
and of a check that recorded no report:

```
      Denial: Write {"file_path": ".claude/settings.json", ...
      If one of these Denials stopped the loop, rerun with spec-loop 200 --bypass
```

The default mode is `acceptEdits`. `spec-loop <spec> --bypass` runs every Session of the run in
`bypassPermissions`, the landing too. Use it only when a Denial stopped the loop. A stop with no
Denials gives no hint, because its cause lies somewhere else. The `LOOP` line at the top of the log
names the mode the run is in.

The drift check and the Name check read the spec's commits through `spec-commits`, and record their
reports through `tracker-publish`. With no `Bash(spec-commits:*)` or no `Bash(tracker-publish:*)`
rule in your allowlist, that command is a Denial, and the loop stops at the check. Its `STOP` line
names the Denial, and a rerun with `--bypass` gets that one run past it. Add the rules with
`allow-commands` too, because every run after it in the default mode meets the same Denial.
