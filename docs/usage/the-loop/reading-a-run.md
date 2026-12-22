# Reading a run

Part of [the Dev loop](../the-loop.md).

The log is `.spec-loop/<spec>/loop.log`. Every step's result and error output sits beside it.
The Position is `.spec-loop/<spec>/position.json`, beside the log. It holds where the loop is now, and
the driver writes over it each time the loop moves on.
The loop pane reads the Position to show where each loop is, as [Watching a run](watching-a-run.md) says.
Each line starts with the date and the time it was written, in UTC, so the runs of two days in one
log can be told apart. A line that goes on from the line above it, such as a `Denial:` line, has no
date or time of its own.

```
2026-09-28 15:55:20 SHAPE spec #200 holds 14 stories, 6 decisions and 1 Surface, so the drift check's Verdicts can be counted
2026-09-28 15:55:22 START #202 TICKET: Preflight checks for uv
2026-09-28 15:55:32 STEP  #202 build        2/6
2026-09-28 15:57:40 DENY  #202 build        0 Denials
2026-09-28 15:57:41 STEP  #202 standards    2/6
2026-09-28 15:59:37 DENY  #202 standards    1 Denial
      Denial: Bash {"command": "cd scripts && uv run pytest"}
2026-09-28 15:59:38 EDIT  #202 standards    changed scripts/preflight.py
2026-09-28 16:02:18 STEP  #202 fix          2/6
2026-09-28 16:29:50 DENY  #202 fix          0 Denials
2026-09-28 16:29:54 STEP  #202 finish       2/6
2026-09-28 16:56:40 DENY  #202 finish       0 Denials
2026-09-28 16:56:48 ok    #202 landed on master as bfa44a6 in 1 try, holding the Turn for its push
2026-09-28 16:56:52 DONE  #202  bfa44a6
2026-09-28 16:57:06 STEP  #203 build        3/6  ~245m left
```

Under Sidecar Steering, the landing adds a line after its `landed` line, when it has added the
ticket's commits to the list in the Sidecar:

```
2026-09-28 16:56:49 ok    12/2 listed its 2 commits in the Sidecar
```

A write of the Position can fail, such as when the pane reads the file at the moment the driver
replaces it on Windows. The driver tries a held file again for up to a second. The end write, which
says `finished` or `stopped`, tries for up to 30 seconds. Only when the write still fails does the
driver write a line that names the error, and the loop goes on:

```
2026-09-28 16:58:10 WARN  the Position was not written, PermissionError: [WinError 5] Access is denied
```

The line is harmless. The next heartbeat writes the Position again. After the end write no heartbeat
comes, so after a failed end write the pane shows the loop as `gone`.

The `SHAPE` line comes first. It says the spec is in the counted shape, and how many items it holds.
A spec in another shape gets an `ABORT` line in its place, and nothing after it.

A spec that already has a loop running on this machine gets no `SHAPE` line. The second loop prints
one `ABORT` line that names the spec and the running loop's log, writes nothing to that log, and
stops. Read the log it names to follow the loop that is running.

A spec with no tickets gets a `CUT` line after it. The slices the Cut showed follow it, as that
Session wrote them, and then the first `START` line:

```
2026-09-28 15:55:21 CUT   spec #200 has no tickets, so a Session cuts them first
1. **Title**: Preflight checks for uv
   **Blocked by**: none
```

The Cut's result and error output sit beside the log as `cut.json` and `cut.err`.

A `DENY` line follows every result a Session returns. It gives the count of Denials in that result,
and lists the first three below it on `Denial:` lines. A Denial is a tool call the Session was not
allowed to make. The line is there when the count is 0 as well, and when the step passed, so a
Session that found a way round a Denial still shows it. A Nudged step has one `DENY` line for each
result. The Session that resolves a conflict at the landing has one too, as
`DENY  #202 resolve      0 Denials`, and its result sits beside the log as `ticket-202-resolve.json`.
The `suite` step starts no Session, so it has none. The Cut, the Deepening check, the Simplify
check, the drift check and the Name check name the spec, and the file their result sits in:

```
2026-09-28 15:55:21 DENY  spec #200 cut          5 Denials, and the first 3 follow
      Denial: Write {"file_path": ".claude/rules/words.md", "content": "# Words\n\nThe YAML block at...
      Denial: Bash {"command": "cd docs && git log --oneline"}
      Denial: Bash {"command": "cd docs && git status"}
```

A Session that wrote a Departure, made a Choice or named a Hand check gets a line for each, after
its `DENY` line. A `DEPRT` line holds a Departure, a `CHOSE` line holds a Choice and a `HAND` line
holds a Hand check. The driver reads a `DEPARTS`, `CHOSE` or `HAND CHECK` line only at the start of a
line, so a Session that names one in the middle of a line writes none. Each names the ticket and the
step, or the spec and the check, and then holds the Session's own line as it wrote it:

```
2026-09-28 15:57:40 DEPRT #202 build        DEPARTS the ticket checks for uv 0.4 and decision 3 for any uv, so I took the ticket's, the stricter.
2026-09-28 15:57:40 CHOSE #202 build        CHOSE the uv check in preflight.py, because the ticket names no file and the other checks sit there.
2026-09-28 15:57:40 HAND  #202 build        HAND CHECK run spec-loop on a machine with no uv, and read the ABORT line.
```

When the run ends, the driver writes every Departure, every Choice and every Hand check of the run
again, as one list after a `LIST` line. The Departures come first, then the Choices, then the Hand
checks. The `LIST` line counts all three. The driver writes the list at a clean finish, after the
`END` line, and at an early stop, after the `STOP`, `FAIL`, `RED` or `ABORT` line. A run with no
Departure, no Choice and no Hand check has no list:

```
2026-09-28 18:52:31 END   spec #200 complete. Every ticket is on master.
2026-09-28 18:52:31 LIST  this run wrote 1 Departure, made 1 Choice and named 1 Hand check
      #202 build        DEPARTS the ticket checks for uv 0.4 and decision 3 for any uv, so I took the ticket's, the stricter.
      #202 build        CHOSE the uv check in preflight.py, because the ticket names no file and the other checks sit there.
      #202 build        HAND CHECK run spec-loop on a machine with no uv, and read the ABORT line.
```

The list shows each Choice, Departure and Hand check once, so its counts are true. Only the build,
`fix` and the Cut write these lines. The driver hands `fix` the lines the build wrote for its
ticket, and `fix` writes a line only for one that is not among them. `fix` gets no line that the
build of another ticket wrote.

Each Departure in the list is a point where two parts of the ticket or the spec disagree. Read them
first. Each Hand check in the list is a check for you to run. When the loop ends, the Session that
started it names each item in the list to you, one by one.

After these lists, the driver lists each row this run wrote to [the Reuse map](../reuse-map.md), with the
ticket that wrote it. A row is `added`, `changed` or `removed`. With the Steering in the repo, the list
holds the rows of the tickets that Landed:

```
2026-09-28 18:52:31 LIST  this run wrote 3 changes to the Reuse map
      #202 added `Layout` to docs/skillworks/reuse/forms.md, at src/layout.py
      #203 changed `Mailer` to `Post` in docs/skillworks/reuse/mail.md, now at src/post.py
      #203 removed `OldForm` from docs/skillworks/reuse/forms.md
```

Under [Sidecar Steering](sidecar-steering.md) a change to the map waits until its branch is merged. There
the driver lists each change still waiting, with the ticket that made it and the branch it waits for. A
change an earlier run left waiting is in the list too:

```
2026-09-28 18:52:31 LIST  2 changes to the Reuse map wait for their branch to merge
      7/1 added `Layout` to the area Forms, at src/layout.py, waiting for feature/PROJ-12/slug
      7/2 changed `Mailer` to `Post`, now at src/post.py, waiting for feature/PROJ-12/slug
```

[Why a change waits](../reuse-map.md#why-a-change-waits-under-sidecar-steering) says more.

When such a run starts, it writes each waiting change whose code your default branch now holds. The rows
it wrote are in the first list, with the ticket that made each change. That ticket can be from an earlier
spec. Nobody has committed those rows yet. When the Sidecar has a Steering repo and the map holds
uncommitted changes, yours or the loop's, the driver reminds you to commit and push them, and names the
Sidecar's folder:

```
2026-09-28 18:52:31 LIST  this run wrote 1 change to the Reuse map
      6/3 added `Mailer` to docs/skillworks/reuse/mail.md, at src/mailer.py
2026-09-28 18:52:31 LIST  the Reuse map holds changes nobody has committed. Check them, then commit and push them in C:/Projects/shop-skillworks
```

A change the loop could not write gives a `WARN` line when the run starts, and keeps waiting. The run goes
on. The same holds when the loop cannot read `origin`.

Then the driver says what it found in the Reuse map at the start of the
run. One `LIST` line counts the bad rows and names the command that mends them, and each bad row
follows it. Another `LIST` line says that the map is not filled, and names the command that fills it.
Each of the five is there only when it has something to say, after a stop as well as after a clean finish:

```
2026-09-28 18:52:31 LIST  the Reuse map has 1 bad row. Run /skillworks:update-reuse-map to mend it
      `Form` in docs/skillworks/reuse/forms.md: its path src/form.py is not on master
2026-09-28 18:52:31 LIST  the Reuse map is not filled, so nobody has searched the code for Reusables yet. Run /skillworks:update-reuse-map to fill it
```

None of them stops a run. [Bad rows](../reuse-map.md#bad-rows) says what makes a row bad. A run that stops
before it has fetched the Target branch has not read the map, so it says nothing about it.

A check that flakes in a ticket's `suite` step, or in its landing, adds a `FLAKE` line that names
the check and the file that keeps its red output:

```
2026-09-28 16:27:40 FLAKE #202 suite        dotnet test Skillworks.slnx went red and then passed. Its red output is kept at .spec-loop/200/flake-ticket-202-suite-20260928T162740512804Z.out
```

After the last ticket, the Deepening check adds its own lines, then the Simplify check, then the
drift check, then the Name check, then the full run:

```
2026-09-28 18:24:10 SCOPE the Deepening check reads 23 commits of spec #200, and leaves out 4 other commits after the base commit
2026-09-28 18:24:10 deepening-check looking for modules spec #200 left shallow.
2026-09-28 18:31:39 deepening-check the report is recorded on spec #200. Read it at .spec-loop/200/deepening-check.md
2026-09-28 18:31:39 deepening-check no deepening is owed on spec #200
2026-09-28 18:31:40 SCOPE the Simplify check reads 23 commits of spec #200, and leaves out 4 other commits after the base commit
2026-09-28 18:31:40 simplify-check looking for code spec #200 made harder than it has to be.
2026-09-28 18:36:12 simplify-check the report is recorded on spec #200. Read it at .spec-loop/200/simplify-check.md
2026-09-28 18:36:12 simplify-check no cleanup is owed on spec #200
2026-09-28 18:36:13 SCOPE the drift check reads 23 commits of spec #200, and leaves out 4 other commits after the base commit
2026-09-28 18:36:13 drift-check all tickets closed. Checking the result against spec #200.
2026-09-28 18:40:12 drift-check the report is recorded on spec #200. Read it at .spec-loop/200/drift-check.md
2026-09-28 18:40:12 COUNT the spec holds 21 items, and the drift report gives 21 Verdicts
2026-09-28 18:40:12 NOTE  Unrequested: A helper that trims the log's lines to 80 characters.
2026-09-28 18:40:13 SCOPE the Name check reads 23 commits of spec #200, and leaves out 4 other commits after the base commit
2026-09-28 18:40:13 name-check checking the names spec #200 brought in against the glossary.
2026-09-28 18:44:02 name-check the report is recorded on spec #200. Read it at .spec-loop/200/name-check.md
2026-09-28 18:44:02 name-check no rename is owed on spec #200
2026-09-28 18:44:02 FULL  #202, #203 landed in this run, so the whole Suite runs on the newest origin/master with no Proofs and no images
2026-09-28 18:52:30 FULL  run 1 passed
2026-09-28 18:52:30 FULL  master at 4c1d9e2 passed the whole Suite
2026-09-28 18:52:31 END   spec #200 complete. Every ticket is on master.
```

A full run with a Flake names the check, the file that keeps its red output, and the worktree it
leaves:

```
2026-09-28 18:52:30 FULL  run 2 passed
2026-09-28 18:52:30 FLAKE full-run          dotnet test Skillworks.slnx went red and then passed. Its red output is kept at .spec-loop/200/flake-full-run-20260928T185230204417Z.out
2026-09-28 18:52:30 FULL  its worktree is left at .claude/worktrees/spec-200/full-run. The next full run of spec #200 removes it.
2026-09-28 18:52:30 FULL  master at 4c1d9e2 passed the whole Suite
```

A `SCOPE` line comes before the Deepening check, the Simplify check, the drift check, the drift
re-check and the Name check. It says how many
of the spec's commits the check reads, and how many other commits after the base commit it leaves
out: a hand commit with no `Ticket:` trailer, or another spec's ticket. Under Sidecar Steering it
leaves out every commit the list in the Sidecar does not hold, a hand commit with a `Ticket:` line
too. The script judges nothing
here. It prints the counts, and the check judges. A spec with no commit to read gets a `STOP` line
in place of the `SCOPE` line, as [When a step fails](stops.md) shows.

The `COUNT` line says how many items the spec holds and how many Verdicts the report gave. A `NOTE`
line names each Unrequested item. A `WARN` line names a Verdict for an item the spec does not hold.

When the Deepening check lists a Strong candidate, [the deepening
tickets](deepening-check.md#the-deepening-tickets) add their lines before the drift check's. A
`STRONG` line names each line of the `### Strong` list, and a `FILED` line names each deepening
ticket. A list longer than the limit gets a `WARN` line. The tickets' own lines follow:

```
2026-09-28 18:31:39 STRONG The order intake module: three shallow modules each parse one part of an order. Fold them into one module whose interface takes the whole order.
2026-09-28 18:31:40 FILED #209 under spec #200 deepens The order intake module, so the loop builds it through every step
2026-09-28 18:31:41 START #209 TICKET: Deepen The order intake module
2026-09-28 19:10:02 DONE  #209  3f8b0c1
```

The list at the end of the run names each deepening ticket the run built, after a `LIST` line of its
own:

```
2026-09-28 20:02:11 LIST  this run built 1 deepening ticket
      #209 TICKET: Deepen The order intake module
```

When the Simplify check lists a finding, [the simplify ticket](simplify-check.md#the-simplify-ticket)
adds its lines after the deepening tickets' and before the drift check's. A `FINDING` line names each
line of the `### Findings` list, and a `FILED` line names the simplify ticket. The ticket's own lines
follow:

```
2026-09-28 19:16:30 FINDING `src/orders/totals.py`, efficiency: the tax rate is read for every line. Read it once before the loop.
2026-09-28 19:16:31 FILED #210 under spec #200 makes 1 cleanup, so the loop builds it through every step
2026-09-28 19:16:32 START #210 TICKET: Make the cleanups the Simplify check found
2026-09-28 19:48:05 DONE  #210  6a2e9d4
```

The list at the end of the run names the simplify ticket the run built, after a `LIST` line of its
own:

```
2026-09-28 20:02:11 LIST  this run built the simplify ticket
      #210 TICKET: Make the cleanups the Simplify check found
```

A judge your team turned off does not run. In place of its lines, the log gets one `NOTE` line that
says so, and [the Deepening check](deepening-check.md#turning-it-off) and [the Simplify
check](simplify-check.md#turning-it-off) say how to turn each one off:

```
2026-09-28 18:24:10 NOTE  the Deepening check is off, because docs/skillworks/deepening-check.md sets limit to 0
2026-09-28 18:24:10 NOTE  the Simplify check is off, because docs/skillworks/simplify-check.md sets enabled to false
```

Each judge runs once for each spec. On a rerun, a judge that already filed a ticket under the spec
does not run again. In place of its lines, the log gets one line that names the tickets it filed, and
the loop builds each one still open:

```
2026-09-28 18:24:10 deepening-check spec #200 already holds the Deepening check's tickets, #209, so the check runs once and does not run again
```

A judge that filed no ticket does not run again either, because its report is on the Tracker. The
log gets one line that says so, and the loop reads that report as the check's:

```
2026-09-28 18:24:10 simplify-check spec #200 already holds the Simplify report, so the check runs once and does not run again
```

The drift check works the same way. On a rerun it counts the drift report already on the Tracker, and
the log says so:

```
2026-09-28 18:36:13 drift-check spec #200 already holds the drift report, so the check runs once and does not run again
```

The Name check works the same way. On a rerun it reads the Name report already on the Tracker, and
the log says so:

```
2026-09-28 18:40:13 name-check spec #200 already holds the Name report, so the check runs once and does not run again
```

When the count finds a Gap, [the Gap round](drift-check.md#the-gap-round) adds its lines before the full run's. A
`GAP` line names each Gap, and the `FILED` line names the Gap ticket. The ticket's own lines follow,
then the drift re-check's:

```
2026-09-28 18:40:12 COUNT the spec holds 21 items, and the drift report gives 20 Verdicts
2026-09-28 18:40:12 GAP   S4 is Missing: No code writes the NOTE lines.
2026-09-28 18:40:12 GAP   The user docs has no Verdict
2026-09-28 18:40:14 FILED #210 under spec #200 builds 2 Gaps, so the loop goes round once
2026-09-28 18:40:15 START #210 TICKET: Build the Gaps the drift check found
2026-09-28 19:31:02 DONE  #210  9e3a1f0
2026-09-28 19:31:03 SCOPE the drift re-check reads 24 commits of spec #200, and leaves out 4 other commits after the base commit
2026-09-28 19:31:03 drift-re-check the Gap ticket is closed. Checking S4, The user docs against spec #200 again.
2026-09-28 19:39:47 drift-re-check the report is recorded on spec #200. Read it at .spec-loop/200/drift-re-check.md
2026-09-28 19:39:47 COUNT the re-check was asked about 2 items, and the drift report gives 2 Verdicts
```

When the Name check finds a rename, [the rename ticket](name-check.md#the-rename-ticket) adds its lines before
the full run's. A `NAME` line names each rename, a `NOTE` line names each concept with no glossary
word, and the `FILED` line names the rename ticket. The ticket's own lines follow, then the Name
re-check's:

```
2026-09-28 18:44:02 NAME  `Batch`: it now names a whole run of tickets, and the glossary calls that a Job.
2026-09-28 18:44:02 NAME  Gap and Hole: two tickets named one owed item two ways, and no glossary word.
2026-09-28 18:44:02 NOTE  Gap and Hole has no glossary word, so the rename takes the name the code and the spec use most. A person settles the word.
2026-09-28 18:44:04 FILED #211 under spec #200 makes 2 renames, so the loop builds it and checks each one
2026-09-28 18:44:05 START #211 TICKET: Make the renames the Name check found
2026-09-28 19:20:41 DONE  #211  5b7c2d4
2026-09-28 19:20:42 name-re-check the rename ticket #211 is closed. Checking it made each rename on spec #200.
2026-09-28 19:24:10 COUNT the rename ticket owes 2 renames, and the Name re-check gives 2 Verdicts
2026-09-28 19:24:10 name-re-check every rename is made on spec #200
```

A `STOP` line names each Gap left after the round, each Contradicts, each rename not made and a spec
with no commit to read, as [When a step fails](stops.md) shows. Under Sidecar Steering, a `STOP` or
`FAIL` line names a branch rewritten under the list, and the commit it no longer holds. It comes last, after the
full run's lines, in place of `END`, and only a `LIST` can follow it. `END` comes only on
[a clean finish](full-run.md#a-clean-finish).

The count on a `STEP` line counts closed tickets, so a restarted run starts at its real place. The time left is the
mean of the tickets this run has finished, with the one now running counted as still to do.

Expect a long run. A ticket can take from half an hour to a few hours.

`spec-loop <spec> --dry-run` prints the whole plan instead of running it: the `SHAPE` line, every
ticket, its worktree and Job branch, every step's command and facts, the landing steps, and what comes
after the last ticket: the Deepening check, the deepening tickets, the Simplify check, the simplify
ticket, the drift check, the Gap round, the Name check, the rename ticket, the Name re-check and the
full run. The Deepening check prints as the `deepening-check` step, with its call, `claude -p
"/skillworks:spec-deepening-check <spec> <base>" --session-id <new id>`, and the `deepening-ticket` line says
each ticket it files is built through every step. The Simplify check prints as the `simplify-check` step,
with its call, `claude -p "/skillworks:spec-simplify-check <spec> <base>" --session-id <new id>`, and the
`simplify-ticket` line says the ticket it files is built through every step. The drift check prints
as the `drift-check` step, with its call, `claude -p "/skillworks:spec-drift-check <spec> <base>"
--session-id <new id>`. The drift re-check is not a step, and it prints on its own `drift-re-check`
line, with the Gap items after the base. The Name check prints as the `name-check` step, with its
call, `claude -p "/skillworks:spec-name-check <spec> <base>" --session-id <new id>`. The Name
re-check is not a step either, and it prints on its own `name-re-check` line, with the rename ticket
after the base. A judge your team turned
off prints as its step with `off:` and the setting that turns it off, such as `deepening-check off:
docs/skillworks/deepening-check.md sets limit to 0`, and its ticket line is left out.
Last, it prints the paragraph every Session is told after its command. A
spec in another shape stops the dry run at its `ABORT` line, as it would stop a run. It starts no
Session and reaches no remote.

A dry run on a spec with no tickets still checks the shape first. Then it says that a Session would
cut the tickets first, and prints the Cut as the `cut` step. It prints the steps each ticket will
take, with `<ticket>` where the number goes, then the landing steps and what comes after the last
ticket.

## The Journal

A step's result file, such as `ticket-202-standards.json`, holds the newest result of that step. A
Nudge, a second fix or a rerun writes over it. The Journal keeps them all.

The Journal is `.spec-loop/<spec>/journal.jsonl`, beside the log. It has one JSON object on each
line, and each one is an entry for one Session result. The driver adds the entry as the result
comes in, before it acts on the result. It never changes or removes an entry, so a rerun adds new
entries below the old ones. Ticket steps, the Session that resolves a conflict at the landing, the
Cut, the Deepening check, the Simplify check, the drift check, the Name check, their re-checks, and
each Nudge of any of them all add entries.
The `suite` step starts no Session, so it adds none.

One entry holds:

| Field | What it holds |
|---|---|
| `at` | The date and the time in UTC, as on a log line: `2026-09-28 15:59:37` |
| `ticket` | The ticket number, or `null` for the Cut and the checks |
| `spec_step` | `Cut`, `Deepening check`, `Simplify check`, `drift check`, `Name check` or `Name re-check`, or `null` for a ticket step |
| `step` | The step, such as `build`, `standards` or `resolve`, or the name of the Cut or the check, such as `cut`, `drift-check`, `drift-re-check`, `name-check` or `name-re-check` |
| `attempt` | `0` for the first result of the step, `1` and `2` for the answer to the first and the second Nudge |
| `status` | The exit status of the Session |
| `failed` | The checks the result failed. It is `[]` when none failed, and `null` when no check was judged, such as after a non-zero exit |
| `denials` | The count of Denials in the result |
| `blocked` | The Session's `BLOCKED` line, or `null` |
| `choices` | Each `CHOSE` line of the result |
| `hand_checks` | Each `HAND CHECK` line of the result |
| `departures` | Each `DEPARTS` line of the result |
| `result` | The whole result as the Session returned it. When it is not JSON, this holds its raw text |

```
{"at": "2026-09-28 15:59:37", "ticket": "202", "spec_step": null, "step": "standards", "attempt": 0, "status": 0, "failed": ["axis-reported"], "denials": 1, "blocked": null, "choices": [], "hand_checks": [], "departures": [], "result": {"is_error": false, "session_id": "...", "result": "I will wait for the tests to finish."}}
```

## Step times

A Step time says when one piece of a run started and when it ended. A piece is a step, or work the
driver does itself between steps: the baseline, each ticket's Land and the full run. The Cut, each
step of a ticket and each check are pieces too.

The Step times are `.spec-loop/<spec>/step-times.jsonl`, beside the Position and the Journal. The
file has one JSON object on each line, and each one is the Step time of one piece. The driver adds
the entry when the piece ends, a stop included. A piece that is still running has no entry yet.

The driver never changes or removes an entry. A spec that stops and starts again adds the entries of
its new run below the old ones, so the file holds one entry for each piece of each start. A re-check
adds an entry under its check's step, such as `drift-check`, and never under a name of its own. A
dry run adds no entry.

One entry holds:

| Field | What it holds |
|---|---|
| `name` | The piece: `baseline`, `cut`, a ticket step such as `build` or `suite`, `land`, a check such as `drift-check`, or `full-run` |
| `ticket` | The ticket number, or `null` for a piece of the spec, such as the baseline or a check |
| `run` | The run the piece belongs to. It is the `run` the Position names while that run goes on |
| `started` | When the piece started, in UTC, as in the Position: `2026-09-28T15:59:37Z` |
| `ended` | When the piece ended, in the same form |

```
{"name": "standards", "ticket": "202", "run": "4f6c...", "started": "2026-09-28T15:59:37Z", "ended": "2026-09-28T16:03:12Z"}
```

## Counting runs

`spec-loop-counts` counts how the steps of the loop's runs ended. It reads the Journal and the log,
and nothing else. It starts no Session, and it names no model and no effort.

```
spec-loop-counts 200
spec-loop-counts
```

With a spec number, it counts that spec. With none, it counts every spec folder under `.spec-loop/`
that holds a Journal. A folder with no Journal holds a run from before the Journal existed, so it is
left out. The first line names the specs it counted. Four tables follow:

```
Specs counted: 200, 214

## How steps ended

| Step | Results | Nudges | Blocked | Departures | Choices | Hand checks |
|---|---|---|---|---|---|---|
| build | 6 | tree-changed 1 | 1 | 1 | 2 | 1 |
| standards | 7 | axis-reported 2 | 0 | 0 | 0 | 0 |
| finish | 5 | ticket-closed 1 | 0 | 0 | 1 | 0 |

Log lines: FAIL 1, STOP 1, RED 0, ABORT 0

## What a Nudge got

| Step | Nudged | Passed | Blocked | Failed |
|---|---|---|---|---|
| build | 1 | 1 | 0 | 0 |
| standards | 1 | 0 | 0 | 1 |
| finish | 1 | 1 | 0 | 0 |

## Denials

| Step | Results with a Denial | Denied calls |
|---|---|---|
| build | 2 | Bash 5, Write 1 |

## Which model ran

| Model | Results |
|---|---|
| claude-haiku-4-5-20251001 + claude-opus-5-5 | 3 |
| claude-opus-5-5 | 15 |
```

- **How steps ended** gives, for each step, its Session results, the Nudges for each failed check,
  its Blocked stops, its Departures, its Choices and its Hand checks. Below it, `Log lines` counts
  the `FAIL`, `STOP`, `RED` and `ABORT` lines of the log.
- **What a Nudge got** gives, for each step that was Nudged, how many times it then passed, how many
  times it answered Blocked, and how many times it failed after the last Nudge. A run with no Nudge
  says so in place of the table.
- **Denials** gives, for each step, the results that hold a Denial, and the denied calls by tool name.
  A run with no Denial says so in place of the table.
- **Which model ran** gives the results for each model that a result's own `modelUsage` field names. A
  result that names more than one model is a row of its own. A result that names none, such as one
  that is not JSON, is counted under `none named`.
