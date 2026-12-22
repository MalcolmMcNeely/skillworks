# The steps of one ticket

Part of [the Dev loop](../the-loop.md).

<!-- steps -->
build → standards → spec → architecture → fix → sweep → suite → finish

```mermaid
flowchart TD
    build["build<br/>write the change"] --> standards["standards"]
    standards --> spec["spec"]
    spec --> architecture["architecture"]
    architecture --> fix["fix<br/>act on all three reports"]
    fix --> sweep["sweep<br/>cut the comments"]
    sweep --> suite{"suite<br/>green?"}
    suite -- green --> finish["finish<br/>commit and close"]
    suite -- "red, first time" --> fix
    suite -- "red, second time" --> stop(["The loop stops"])
    finish --> land["Land"]
```

Every step but `suite` is a Session of its own, run inside the ticket's worktree.

| Step | What it does |
|---|---|
| `build` | Builds the change test-first, and leaves it uncommitted. |
| `standards` | Reviews the change against your rules. It fixes what it can, and reports the rest. |
| `spec` | Reviews the change against the ticket and the spec, and each Surface the spec names for the ticket. It fixes what it can, and reports the rest. |
| `architecture` | Reviews where the change sits and which way it points. It fixes what it can, and reports the rest. |
| `fix` | Reads all three reports at once, settles any disagreement, and fixes what is left. |
| `sweep` | Cuts the comments the change wrote back to what your rules keep. A comment the change did not touch stays as it is. |
| `suite` | The script runs your Suite. No Session is asked. |
| `finish` | Commits the change, and closes the ticket. The Plugin's hook adds the `Ticket` trailer to every commit a loop Session makes. It never pushes. |

The three reviews start Fresh. A review that resumed the build Session would mark its own work. `fix`
and `finish` resume the build Session, because they act on the code it wrote.

No step opens, marks or merges a pull request. In PR mode, [the end of the run](full-run.md) prints
a hint to open the pull request from the Target branch, and you open it.

With a README Surface, `spec` removes any README edit the README item does not ask for. An edit
stays only when the spec's README item asks it of this ticket, or the ticket itself asks for it, as
a Gap ticket and a rename ticket do. So a build cannot add to the README on its own. With no README
Surface, the README is any other file.

`sweep` comes after `fix`, because every step that writes could put back a comment the sweep cut.

The script reads a fact after each step, because a Session can end cleanly and still do nothing. It
reads the step's result, git and the ticket's state. For example, `build` must leave the worktree
changed, and `finish` must leave a new commit whose `Ticket` trailer git reads, a Clean worktree and a
closed ticket. The hook adds that trailer to every commit a loop Session makes, so the check is a net
for a commit the hook never saw.

**An Edit.** A review can change the code. So the script reads the worktree before and after each
review, and the difference is that review's Edit. It goes to the log as an `EDIT` line and into the
`fix` prompt beside the report. An Edit never stops the loop. It is only never silent.

**The run by hand.** `/skillworks:implement <n>` with no flag runs the same steps in one Session. Its
review is `/skillworks:review-changes`, which runs each axis in a sub-agent of its own. Each
sub-agent follows the same axis steps as the loop's review step, and only reports. By hand, the
reviews edit nothing, and `implement` fixes what they found. Run `/skillworks:review-changes` on
its own to review a branch against a fixed point. For a check on correctness alone, run Claude
Code's own `/code-review`.

## The Reusables in a ticket

A ticket can carry [a `## Reusables` section](tickets.md#the-reusables-a-ticket-names), which names the
code your team wants used again. A ticket with no such section changes nothing here.

Before it writes code, `build` reads the section and uses each Reusable where it fits. When one does not
fit, it extends that Reusable. When that is wrong too, it builds what the ticket needs. While it writes
the code, it opens your [Reuse map](../reuse-map.md) only for a need the section does not cover.

A Reusable left out is a Choice, so `build` writes a `CHOSE` line that names it and says why:

```
CHOSE to leave out the Reusable `LocalDate`, because it shows one day and this ticket shows a span of days.
```

[The list at the end of the run](reading-a-run.md) shows it, and so does the ticket's Closing note.

`spec` checks each line of the section. The change uses the Reusable, or the reason `build` gave holds
against the code. The script hands `spec` each `CHOSE` line about a Reusable, so it can judge the reason.
A Reusable left out with no reason, or with a reason that does not hold, is a finding, and `spec` fixes
it as it fixes any other. In a review by hand it only reports it.

### The Reuse map changes with the code

When your Steering sits in the repo, `build` changes the map in the same change as the code. It writes the
row of a new Reusable its ticket plans, and mends or removes the row of one it moved, renamed or removed.
`fix` mends a row when code moved after `build` wrote it.

Under [Sidecar Steering](sidecar-steering.md#a-change-to-the-reuse-map-waits), `build` leaves the map alone
and writes the same changes to a small file in its worktree. `spec` checks that file in place of the map.
When the ticket Lands, its changes wait in the Sidecar.

`spec` checks that the ticket made each change it owes the map. A missing row, a wrong row, or a row nobody
planned is a finding, and `spec` fixes it as it fixes any other.
[How the loop keeps the map in step](../reuse-map.md#how-the-loop-keeps-the-map-in-step) says what each row
gets.

## The Suite

The Suite is the checks your repo names in `docs/skillworks/suite.json`. The script runs them itself,
reads the exit status, and keeps the output. So the gate that says a ticket is done rests on nothing a
Session said about itself. [The Suite](../suite.md) has the whole file.

Each time a check passes, the Suite keeps a **Proof**: the check, and the exact inputs it passed on.
A check's inputs are every file in the worktree that git does not ignore, less the paths the check
lists under `ignores`. A check whose inputs match a Proof does not run. Its line in the Suite output
says so and names the Proof, so a ticket's record shows what an earlier run proved as well as what
this one did.

Proofs stay in your clone, and every worktree and every loop in it shares them. A Session in the loop
runs only Trials: the few tests near its work, where their check runs. It never runs
`skillworks-suite` over the whole Suite, because the comment sweep edits files after every Session,
and a whole run the sweep changes would be thrown away. The `suite` step is the one whole run.

First the script proves the machine can run the checks that will run. Each `ready` command runs, one
by one. A machine that is not ready is not a red Suite: the loop stops and names what is missing.
Then the checks run together, so the Suite takes as long as its slowest check.

**A red Suite goes round once.** Red on every one of its `runs` belongs to the ticket. The script puts
the red checks into the `fix` prompt, then runs `sweep`, then the Suite again. Green carries on to
`finish`. Red a second time stops the loop. There is never a second round. The checks that passed
before the fix keep their Proofs, and a red check keeps its red, so the second Suite runs only the
checks whose inputs the fix changed.

**`fix` gets the red checks only, each cut to a limit.** Every red check is named, with what it said.
One check gives at most 20,000 characters, and all of them together at most 100,000. When they would
pass the total, each gets an equal share of it. A cut keeps the start and the end of what the check
said, and a line at the cut says how many characters are missing. No setting changes the limits. The
prompt also names the file that holds the whole output, `.spec-loop/<spec>/ticket-<n>-suite.out`, by
its full path. That file is never cut, and only `fix` and `finish` may read it.

**`finish` gets every check, each cut to the same limits.** Every check is named, so the Closing note
can name each one. A check that did not run keeps its line, with the Proof it names. The prompt names
the same file, which holds the whole output. The Flakes are never cut.

**A Flake is green, and never silent.** A check that goes red and then passes on a later run of the
same Suite is a Flake. The `suite` step counts it as passed and goes on to `finish`, with no `fix`.
The log gets a `FLAKE` line naming the check, and its red output is kept in a file of its own under
`.spec-loop/<spec>/`, such as `.spec-loop/<spec>/flake-ticket-<n>-suite-<stamp>.out`. The stamp is the
time to the microsecond, so no later run writes over it. A Flake in the Suite a landing runs gets the
same line and a file named for `land`. The `finish` Session is handed each Flake and its kept file,
and names both in the ticket's Closing note. The ticket's worktree goes when it lands, Flake or not.

**The spec gets a note of the run's Flakes.** When the loop ends, whether the spec completes or the
run stops, the script adds one note to the spec under the heading `## Flakes`. It lists each Flake of
the run: the check, the step it came in, such as `#202 suite` or `the full run`, and the file that
keeps its red output. When [the full run](full-run.md) left its worktree in place, the note names
that path too, so a crash dump is found without a search. A run with no Flake adds no note. The note
goes the way the drift report goes. With the GitHub Tracker it is a new comment on the spec issue.
With the files Tracker it is a section of `spec.md`, above the drift report, and a later run's note
takes its place. The log gets a `NOTE` line when the note is recorded. A note the Tracker turns down
gets a `WARN` line and ends nothing, because the `FLAKE` lines already name each Flake.
