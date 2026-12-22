# The Reuse map

A **Reusable** is code your team wants used again and never built a second time, such as a component,
a service or a helper that serves more than one feature. The **Reuse map** is your team's own list of
its Reusables. Each row names a need and the Reusable that meets it. It is not a full list of your code.

The map is [Steering](steering.md), so your team owns it. It is not a rule: `CLAUDE.md` does not import
it and no hook loads it, so it costs a Session nothing until the Session reads it. At the start of a run
the loop checks its rows, as [Bad rows](#bad-rows) says. The grill, the Cut, the build and the `spec`
review use the map, as [How the loop uses the map](#how-the-loop-uses-the-map) says, and the build
[keeps it in step](#how-the-loop-keeps-the-map-in-step) with its own work.

## The index

Setup writes one file, `docs/skillworks/reuse.md`. It is the index of the map, and it holds:

- **How to read the map.**
- **Areas:** a table with one row for each area. A row names the area, the work it covers, and its file
  as a full path from the repo root. Your team picks the areas, so the map fits a front end, a back end
  or any other repo.
- **Leave out:** a list of the parts that never go in the map.
- **State:** a YAML block at the end that says whether the map has been filled.

Setup names no area. Under [Sidecar Steering](steering.md#steering-in-the-sidecar) the map sits in the
Sidecar, at the same paths.

## An area file

The rows sit in one file for each area, in `docs/skillworks/reuse/`. Setup writes none of these files,
because the areas are yours to pick. Each file holds one table, with one row for each Reusable:

| Column | What it holds |
|---|---|
| Need | What a person who writes code is looking for. |
| Use | The name of the Reusable that meets the need. |
| Path | Where it lives, as one full path from the repo root. |
| Trap | What goes wrong when it is used without care. It may be empty. |

An area file's table looks like this:

```markdown
| Need | Use | Path | Trap |
|---|---|---|---|
| Show a date in the reader's own time zone | `LocalDate` | `src/shared/local-date.ts` | It takes a time in UTC only. |
```

Text outside a table belongs to your team, in the index and in each area file. Use it to explain what a
row cannot hold.

## A map that is not filled

The index ends with the state of the map. Setup writes `filled: false`.

| State | What it means |
|---|---|
| `filled: false` | Nobody has searched the code for Reusables yet. |
| `filled: true` | The code has been searched. A filled map with no row means the search found none. |

An unfilled map never means "there are no Reusables". `/skillworks:update-reuse-map` sets `filled` to
`true` once it has searched the code, also when it finds no Reusable. If you fill the map by hand, set it
yourself.

## How the loop uses the map

The grill looks in the map only when the design is about to make a new Reusable. A helper agent reads the
index and the file of each area the need falls in, and brings back a few lines. So you hear that one already
exists before you agree to a second. When the map is not filled, the helper says so, and looks in the code
for that one need. [The grill](the-loop/the-grill.md#the-grill) says what you hear.

A new Reusable you settle on becomes a decision of the spec. The decision says that the part is a Reusable,
what need it meets, and that it goes in the map. The Cut then plans it in a ticket, and the
[drift check](the-loop/drift-check.md) judges whether it was built.

The Cut is the step that breaks a spec into tickets. The Cut reads the index, then the file of each area
the spec's work touches, once for the whole spec. It writes the Reusables each ticket uses into that
ticket, so no build has to search for them again.
[The Reusables a ticket names](the-loop/tickets.md#the-reusables-a-ticket-names) says what a ticket holds.

When the map is not filled, the Cut searches the code itself for Reusables the spec's work needs. So the
loop helps you before you fill the map. The Cut never writes to the map.

The build uses the Reusables its ticket names. While it writes the code, it opens the map only for a need
the ticket does not cover. Then it reads the index and the file of each area that need falls in. When the map is not filled,
the build takes that as "nobody knows yet", and looks in the code before it writes a new part.

The `spec` review checks each Reusable the ticket names. The change uses it, or the build left it out for
a reason that holds. When the build left one out, it opens the map to read what the Reusable is for. It
also opens the map to check the rows the ticket had to change.
[The Reusables in a ticket](the-loop/steps.md#the-reusables-in-a-ticket) says what each step does, and
where you see a Reusable that was left out.

The [Simplify check](the-loop/simplify-check.md) stays as the net. It does not read the map. It looks for
copied code after every ticket has Landed, so it still finds a copy of code the map does not name.

## How the loop keeps the map in step

When your Steering sits in the repo, the build changes the map in the same change as the code. So the map
and the code Land together. The loop asks you nothing about it.

| What the ticket does | What the build writes to the map |
|---|---|
| Builds a new Reusable the ticket plans | Its row, with the path it was built at, also when the plan gave another. An area with no file yet gets one, and the index names the area. |
| Moves or renames a Reusable the map names | The new path and the new name, in its row. |
| Removes a Reusable the map names | It takes the row out. |

The build changes only the rows its ticket is about, and keeps the rest of the file as it was. A map that
is not filled gets the row too, and still says `filled: false`.

The loop never adds a part that no ticket planned as a Reusable, however useful the part looks. It never
mends a row that was wrong before the ticket. Both are yours to do, by hand or with
`/skillworks:update-reuse-map`.

The `spec` review checks that the ticket made each change it owes, and fixes one that is missing or wrong.
The end of the run lists each row the run wrote, as [Reading a run](the-loop/reading-a-run.md) shows. A
ticket that did not Land adds nothing to that list.

Under [Sidecar Steering](steering.md#steering-in-the-sidecar) the same changes wait first, as the next
section says.

## Why a change waits under Sidecar Steering

Under Sidecar Steering the map sits in the Sidecar. Your whole team reads the map there, and the code is
still on the spec's branch. A row for that code would send a teammate to a file that is not there. So the
build does not touch the map, and each change waits until the spec's branch is merged:

1. The build writes the ticket's changes to a small file in its own worktree,
   `.spec-loop/reuse-map-changes.json`. It writes the same changes it would make to the map: a new row
   with its area, a moved or renamed row, or a row to take out.
2. The `spec` review checks that file as it checks a change to the map.
3. When the ticket Lands, the loop puts its changes on a waiting list in the Sidecar,
   `waiting-map-changes.jsonl`, with the spec, the ticket and the branch. A ticket that does not Land adds
   nothing.

The end of the run lists each change still waiting, and the branch it waits for, as
[Reading a run](the-loop/reading-a-run.md) shows. The list holds the changes of every spec, and not of this
run alone. [Sidecar Steering](the-loop/sidecar-steering.md#a-change-to-the-reuse-map-waits) says where the
list is kept.

When the loop cannot read a ticket's file, it gives a warning that names the ticket, and the run goes on.
Once the branch is merged, run `/skillworks:update-reuse-map` to bring the map in step.

### When a waiting change is written

You merge the spec's branch, and the next run writes the change. When a run starts, it asks `origin` for your
default branch as it is now, and writes each change that is ready:

| The change | It is ready when |
|---|---|
| A new row, or a moved or renamed one | Your default branch holds the row's new path. |
| A row to take out | Your default branch no longer holds the row's old path. |

The loop looks at the path and not at the commit, so a plain merge and a squash merge both count. When two
tickets changed the same Reusable, such as one that added it and one that moved it, the map gets one row,
for the code as it is now.

A write changes only the rows it is about. Every other line stays as it was, your uncommitted edits among
them. An area with no file yet gets one, and the index names the area. `filled` does not change.

The grill writes the ready changes too, each time it looks in the map. To write them at any other time, ask
Claude to run the `write-map-changes` command in your repo.

A change that cannot be written gives a warning and keeps waiting, and the run goes on. This happens when
the map has no row for a Reusable that moved, or when the loop cannot read `origin`.

### When you drop a branch

A branch you drop is never merged, so its changes would wait for ever. Delete the branch on `origin`. The next
time you run `/skillworks:update-reuse-map`, it clears each waiting change whose branch is gone from `origin`
and whose code your default branch does not hold. The list at its end names each change it cleared, with its
branch. After that, the end of a run no longer reports them.

- **A merge that deleted the branch loses nothing.** Your default branch holds the code, so the skill writes
  the change to the map.
- **A branch still on `origin` keeps its changes waiting**, even when nobody works on it.
- **When the skill cannot reach `origin`, it clears nothing**, and tells you.

A run of the loop never clears a waiting change. With the Steering in the repo no change waits, so the skill
says nothing about them.

### Who pushes the map

You do. No script commits or pushes the map. The rows sit in your Sidecar as uncommitted edits, so check them,
then commit and push them as you do any other [Steering](the-loop/sidecar-steering.md#change-the-steering).
Your teammates get the rows after that. When the map holds uncommitted changes, the end of the run says to
commit and push them. A Sidecar with no Steering repo has nowhere to push, so it gets no such line.

## Fill the map

Type this in your repo:

```
/skillworks:update-reuse-map
```

Setup ends by asking whether to fill the map now, when it is not filled, and on no it names this command.

Only a person can start it. Claude never starts it by itself, because the search is long.

Helper agents search the code, each in its own folders, and return rows. A part goes in only when more than
one feature uses it or is meant to. The skill picks the areas from what the agents find, writes the area
files, names each area in the index, and sets `filled` to `true`. It asks you nothing on the way. It ends
with a list of the rows it added, mended and removed, the waiting changes it cleared, and anything it could
not settle.

The skill commits nothing. Read the change, take out any row you do not want, and commit the rest. Under
[Sidecar Steering](steering.md#steering-in-the-sidecar) the skill writes the map in the Sidecar and never
in the repo. If your Sidecar is a clone of a Steering repo, commit and push the change there.

If your team keeps an older list of its Reusables, in a file of the map or in a rule, the skill puts it in
the table shape and keeps its meaning. It does not change the rule. Once the rows are in the map, take the
old list out of the rule yourself.

When the index is missing, the skill stops, and tells you to run `/skillworks:skillworks-setup`.

## Run the skill again

Run it again when the code has changed, or when a row points to a file that is not there. A second run
keeps what you have:

- It adds only the rows that are missing.
- It changes or removes a row only when the row's path points to no file or folder. It follows a rename
  when it can show one, and removes the row when the part is gone. When it cannot tell, it leaves the row
  and names it at the end.
- It leaves all other text and rows as you wrote them, your uncommitted edits among them.

## Bad rows

A bad row is a row whose path is not a file or a folder on the Target branch. A row that names no path is
one too, and so is an area whose file is missing. A rename or a removal made by hand is the usual cause.

At the start of a run the loop checks every row. It reads the map from the Target branch on `origin`, or
from the Sidecar under [Sidecar Steering](steering.md#steering-in-the-sidecar). So a change to the map in
your repo counts once it is on that branch.

A bad row never stops a run. The loop skips it: it tells the Session that cuts the tickets which rows are
bad, and to use none of them. The end of the run lists each one, as
[Reading a run](the-loop/reading-a-run.md) shows. No script mends a row.

To mend the bad rows, run `/skillworks:update-reuse-map`, or change the rows by hand. Then commit the
change.

The end of the run also says when the map is not filled. That never stops a run either.

## Leave a part out

If you only take a row out, the next run adds it back. To keep a part out for good, take its row out and
name the part under "Leave out" in the index, one bullet for each:

```markdown
- `OldDatePicker` in `src/shared/old-date-picker.ts`: we are taking it away.
```

The skill never adds a part this list names. It does not take out a row that is already there, so take
that row out yourself.

## When the index is missing

The index always exists, like every file setup seeds. When it is missing, the loop stops at its
preflight, before any ticket runs:

```
ABORT docs/skillworks/reuse.md is missing, and setup seeds it. Run /skillworks:skillworks-setup to write it again.
```

A team set up before the Reuse map existed has its loop stopped at the preflight until it runs
`/skillworks:skillworks-setup` again. That run writes the index and keeps your edits to every other
Steering file. [Run setup again](setup.md#run-setup-again) says how.
