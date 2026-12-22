# Review: Spec

One axis of the three-axis review. This one asks a single question: **is this the change the ticket asked for?**

Two other axes run beside this one, each in a session of its own. Standards asks whether the code follows the written rules. Architecture asks whether it sits in the right place. Neither is this axis's business, so a finding that belongs to them is dropped rather than reported here.

Code that follows every rule can still build the wrong thing. That is the failure this axis exists to catch, and it is the one the other two cannot see.

## Two modes

**Loop mode** is how the loop's review step runs this axis, through `/skillworks:review-spec`. The argument is the ticket: its issue number with the GitHub Tracker, or `<spec>/<ticket>` with the files Tracker. The change is the working tree. This axis edits what it finds, as "Fix what you find" says.

**Report-only mode** is how `/skillworks:review-changes` runs this axis, in a sub-agent. The caller hands over the diff command, the `--stat -M` command, the commit list, and the ticket or spec. Read the change from those commands, and not from the working tree. Where the caller hands over a spec and no ticket, judge the change against the spec. This axis reports what it finds and edits nothing, so skip "Fix what you find". Every other section holds in both modes.

## What to read

Read each Steering file with `steering-file <path>`, and never by another route. It prints the file from disk. When the file is missing, it says so.

### The ticket

Read the ticket in full, its acceptance criteria included. Read its parent spec too, because a criterion often only makes sense against the job the spec named.

`tracker` in `steering-file docs/skillworks/loop.json` names the Tracker, and `steering-file docs/skillworks/issue-tracker.md` says how to read each one. Read through those docs, and make no call of your own that they do not name.

- **GitHub**: the ticket issue, and the spec issue its parent names.
- **Files**: the ticket's file and the `spec.md` of the folder it sits in. The loop runs this step inside the ticket's worktree, so read both there.

### The review file

This axis always reads its review file, `steering-file docs/skillworks/review-spec.md`. Read it yourself. It holds the team's own checks and a "Do not report" list. The team edits that file, so this file holds no check of its own. It is the only review file this axis reads.

Apply each team check only to the paths it names. A check that names no paths covers the whole change. A team check is a hard breach or a judgement call, as the check says. Skip every path and every kind of finding that "Do not report" names.

If `steering-file docs/skillworks/review-spec.md` says the file is missing, stop. Review nothing and edit nothing. Tell the user that the review file is missing, that `/skillworks:skillworks-setup` writes it, and that nothing was reviewed. In loop mode this is work you cannot do, so begin the report with a line that starts with `BLOCKED` and holds that message: the driver reads that line and stops the loop at once. In report-only mode, that message is the whole report.

### The Reuse map

The Reuse map is the team's list of its Reusables: code the team wants used again and never built a second time. Read it only in these cases:

- The ticket has a `## Reusables` section, and the change leaves out a Reusable that section names.
- The ticket has a line marked **New**.
- The change edits a file of the map.
- The change moves, renames or removes code that more than one feature uses or is meant to, or a Reusable the ticket names.

Read the index, `steering-file docs/skillworks/reuse.md`, then the file of the area that holds the Reusable's row, with `steering-file <path>`. For code that was moved, renamed or removed, read the file of every area the index names, because the row may sit in any of them. An area file that is missing never stops the review. The row's Need says what the Reusable is for, which the ticket's line does not. An unfilled map never means that there are no Reusables, and a Reusable with no row is judged from the ticket's line and the code.

If `steering-file docs/skillworks/reuse.md` says the file is missing, stop, and edit nothing. Tell the user that the index of the Reuse map is missing, that `/skillworks:skillworks-setup` writes it, and that the review was not finished. In loop mode this is work you cannot do, so begin the report with a line that starts with `BLOCKED` and holds that message. In report-only mode, that message is the whole report.

### The change

In report-only mode, run the commands the caller handed over. In loop mode, the step runs before anything is committed, so the change is the working tree:

```bash
git add -N .
git diff HEAD
git diff HEAD --stat
```

If the diff is empty, there is nothing to review. Say so under the `## Spec` heading and end the turn.

Run no tests. This axis judges the change by reading the code and its tests. In loop mode the driver runs the whole Suite as a step of its own, after the review, so a test run here only repeats it and slows the loop.

## What to look for

Three kinds of finding, and every one of them quotes the ticket line it turns on:

1. **Missing or partial.** The ticket asked for it and the change does not deliver it, or delivers part of it.
2. **Not asked for.** The change carries behaviour no line of the ticket asked for.
3. **Asked for, built wrong.** The change looks like it delivers the criterion, but the code would not do what the ticket described.

Walk the acceptance criteria one at a time. A criterion with no evidence in the diff is a finding, not a pass.

Then walk the Reusables. Check each line of the ticket's `## Reusables` section against the code: the change uses the Reusable, or the build left it out with a reason that holds against the code. Extending the Reusable is using it. For a line marked **New**, check that the change makes the Reusable. The reason is in a `CHOSE` line the caller hands over, or in the ticket's Closing note when the ticket is closed. Open the Reusable at its path and judge the reason there: a reason holds when the Reusable does not meet what this ticket needs, and extending it would be wrong for the code that already uses it. A Reusable left out with no reason, or with a reason that does not hold, is a Missing or partial finding, and quotes the line of the section. It is fixed as any other finding is, by using the Reusable or extending it. Where the reason holds, there is no finding. A ticket with no such section adds nothing here.

Then walk the Reuse map. The ticket that builds, moves, renames or removes a Reusable changes the map in the same change. Under Sidecar Steering, which the Session's start names, check the change file in place of the map: `.spec-loop/reuse-map-changes.json` in the worktree, which git ignores, so no diff shows it. The build may not write the map there. Any edit to the map itself is a Not asked for finding there. The change file is one JSON object whose `changes` list holds one entry for each row the ticket owes, and every value in an entry is text:

- `"kind": "added"`, with `area`, `need`, `use` and `path`, with `trap` when there is one, and with `covers`, the work the area covers, when the index does not name the area.
- `"kind": "moved"`, with `old-use` and `old-path` as the row says now, and `use` and `path` as the code now holds.
- `"kind": "removed"`, with `use` and `path` as the row says now.

Hold each entry to what the list below asks of its row. A Reusable an earlier ticket of this spec made may have no row yet, so an entry that moves or removes one the ticket names is right without a row. A ticket that owes the map nothing has no change file, or one with an empty `changes` list, and neither is a finding. In report-only mode the file may be gone, because it goes with the ticket's worktree once the ticket Lands. Then skip this walk, and say so.

Check the map, or the change file, against the code, row by row:

- **A line marked New** owes one row in the area it names, with the path the Reusable was built at, also when the plan gave another. An area that had no file has one now, and the index names it. In the change file, `covers` says what work a new area covers, and no area file is owed.
- **A Reusable the map names that the change moved or renamed** owes its row the new path and the new name.
- **A Reusable the map names that the change removed** owes that its row is gone.
- **Every other line of the map** is as it was at the base of the change. `filled` is too, so a map that was not filled still reads as not filled.

A row the ticket owes and the change lacks is a Missing or partial finding. A row with a wrong path, name or area is an Asked for, built wrong finding. A row for a part that no line marked **New** plans, or any other edit to the map the ticket does not ask for, is a Not asked for finding, because the team decides what goes in the map. Each one quotes the ticket's line, or the row when no line of the ticket names it, and is fixed as any other finding is, with a small edit to the map in the worktree, or to the change file under Sidecar Steering. A row that was already wrong before this change is standing debt, and no finding.

Then walk the Surfaces. A Surface is a place a change can have to reach besides the code that does the work, such as the README or the user docs. The spec's Surfaces section names each Surface the change touches, with what it has to say once the change Lands. Check the change against each Surface the spec names for this ticket: one the ticket names, or one this ticket's change reaches. Open the Surface at the path the spec gives, or at its "Where it lives" in `steering-file docs/skillworks/surfaces.md`, and read whether it says what this change needs. A Surface left out of step is a Missing or partial finding, and quotes the Surfaces section line it turns on. A spec whose Surfaces section says "None", or that has none, adds nothing here.

Then walk the README, when the team has a README Surface: the Surface in `steering-file docs/skillworks/surfaces.md` whose heading is `## The README`, outside a code fence. Its "Where it lives" gives the README's path. The loop changes the README only as it is asked, so every README edit in the change must be one that the spec's README item asks of this ticket, or that the ticket itself asks for. A Gap ticket and a rename ticket each ask for their own README edits, so their edits stand. Any other README edit is a Not asked for finding, and quotes the README line it adds or changes. In loop mode, remove it, and put the README back as it was at `HEAD` for that edit. Without a README Surface, the README is any other file, and this walk adds nothing.

Then walk the team checks in `steering-file docs/skillworks/review-spec.md`. A breach of one is a finding. Name the check and quote the hunk it turns on.

Two things are out of scope, because reporting them makes the axis noise:

- **Standing debt.** Report what this change did, not what the file already was.
- **A criterion another ticket owns.** The ticket names what it leaves to its siblings. Take it at its word.

Where a criterion is deliberately left for later, the ticket says so. Quote that line rather than reporting the gap.

## Judging a Departure

A build that meets two parts of the ticket or the spec that both name one point and disagree takes the stricter one, and writes a line that starts with `DEPARTS`, naming both parts and why. A build can misread a part, and take the looser one, or take a part that only touches the point. Where the caller hands over `DEPARTS` lines, judge each one:

1. Do both parts really name the point? A part that only touches the point does not name it.
2. Was the stricter one taken? Read the code and its tests, and not only the line.

Where the rule did not hold, it is an **Asked for, built wrong** finding. It quotes the part the build should have kept, and it is fixed as any other finding is. Where the rule held, there is no finding.

## Fix what you find

This axis edits the worktree, and it should. A finding you can fix, you fix here. The session that read the ticket against the change is the one that knows what is missing, so a criterion a few lines short is closed here rather than handed on.

Fix only what this axis owns. A finding that belongs to Standards or Architecture is dropped rather than reported here, so it is not yours to fix either.

A hard breach is always fixed and never left. That holds for a breach of a team check marked hard, and for a breach of a rule marked hard. A judgement call may be left, with the reason in the report, and that reason goes on into the Closing note. A gap wide enough to be a ticket of its own is a judgement call of that kind.

The report names every finding either way, and says which ones you fixed.

## How to end the turn

End with the findings under a `## Spec` heading. The driver reads that heading to prove the axis ran, so an axis that found nothing still writes it:

```
## Spec

Every acceptance criterion is delivered. No findings on this change.
```

Under the heading, write one entry for each finding: its kind, the ticket line it turns on, quoted, the file and line, and in loop mode whether you fixed it or left it, with the reason. A criterion that is delivered gets no entry. Write every finding. This last message is the whole report: the loop pastes it, and no earlier message of this session, into the next step's prompt, and in report-only mode it is all the caller gets. So keep each entry short, and never drop a finding to make the report shorter.

A turn that ends without that heading fails the step and stops the loop. The one turn that may end without it is the `BLOCKED` turn for a missing review file or a missing index of the Reuse map.
