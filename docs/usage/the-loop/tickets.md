# The tickets

Part of [the Dev loop](../the-loop.md).

`/skillworks:spec-loop <spec>` checks that the spec is open, then starts the `spec-loop` script in
the background, and tells you where its log is. The script does the rest. The skill never cuts a
ticket or builds one itself.

The script cuts the tickets as its first step, the **Cut**, after it checks the spec's shape and
before the first ticket, and only when the spec has none. The Cut starts a Session that types
`/skillworks:to-tickets <spec>` and tells it to skip its approval questions, because nobody is at the
terminal to answer them. The slices it shows are written to the loop log, so you can read them while
the work runs. A Cut that filed no tickets is Nudged: the script resumes the same Session, in the
Cut's own worktree, and names what is missing and the `tracker-publish tickets` command that records
it. The Cut gets two Nudges at most. A spec that still has no tickets after the last Nudge stops the
loop with a `STOP` line. A spec that already has tickets, such as one a restarted run meets, skips
the Cut.

Each ticket is a thin slice through every layer, small enough for one Fresh Session, and it names the
tickets that must land before it. With `github`, each one is published as a **sub-issue of the
spec**. With `files`, each one is a file in the spec's `tickets/` folder.
Either way, a ticket belongs to one spec, and that is what stops two people's loops from taking each
other's work.

Each Surface in the spec's Surfaces section goes into the ticket whose change needs it. No ticket only
updates a Surface, so every ticket that Lands leaves each Surface in step.

Before the script starts work, it checks that `claude` is on `PATH`, and that the spec is open.
With `github`, it checks that `gh` is logged in. It checks that no other loop on this machine is
running the same spec, as [the Tracker](tracker.md#one-loop-to-a-spec-and-a-close) says. It records where the Target branch stood
on `origin` in `.spec-loop/<spec>/base.sha`. That file is written once, so a restarted run still
measures from where the first run began.

**Picking a ticket** is a query, not a judgement. The script takes the spec's first open ticket that
has no open blocker and, with `github`, that nobody has claimed.

**Claiming** it, with `github`, assigns itself, waits three seconds, and reads the assignees back.
Another name there means it lets the ticket go and moves on. With `files`, there are no claims, as
[the Tracker](tracker.md#one-loop-to-a-spec-and-a-close) says.

Open tickets that are all blocked or claimed by someone else stop the run with a `STUCK` line.

## The Reusables a ticket names

The Cut reads your [Reuse map](../reuse-map.md) once for the spec. Each ticket that uses a Reusable
carries a `## Reusables` section, so the build knows what to use before it writes code. Each line names
the Reusable, its path, what the ticket uses it for, and its trap when it has one. A ticket with no
Reusable to use or make has no such section.

The section tells the build to use each Reusable where it fits, and leaves it to the build to judge
whether one fits. It holds paths even where "The ticket shape" advises against them, because the path is
what the build needs. You do not have to change your ticket shape for it.

A ticket that makes a new Reusable carries its planned row in the same section: the need, the name, the
path, the trap and the area it goes in. The line is marked **New**. That ticket blocks each ticket that
uses the Reusable. The Cut plans each new Reusable the spec names. It may also plan one the spec does
not name, when two or more tickets need the same new part.

The Cut uses none of the [bad rows](../reuse-map.md#bad-rows) the script found at the start of the run.

When the map is not filled, the Cut searches the code for Reusables the spec's work needs, and writes
the same section from what it finds. It does not write to the map.

## Worktrees and Job branches

Each ticket is built in a worktree of its own, cut from the newest Target branch on `origin`:

| What | Where |
|---|---|
| The worktree | `.claude/worktrees/spec-<spec>/ticket-<n>` |
| The Job branch | `spec-loop/<spec>/ticket-<n>` |

Your own checkout is never worked in. You keep it, on any branch, with any edits in it, for the whole
run. A ticket that Lands has its worktree and its Job branch removed. A ticket that stops keeps both,
so you can read what went wrong.
