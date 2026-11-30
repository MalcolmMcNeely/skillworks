# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues. The skills write both Trackers through `tracker-publish`, one command for each write, and read with the `gh` CLI.

Infer the repo from `git remote -v` — `gh` does this by itself inside a clone.

`tracker` in `docs/skillworks/loop.json` names the Tracker. With `github`, read on. With `files`, specs and tickets are files in the Sidecar, a folder beside the repo, and nothing calls `gh`: "The files Tracker", below, takes the place of every GitHub call and convention in this file. "The ticket shape" holds for both.

## Conventions

- **Create an issue**: `gh issue create --title "..." --body "..."`. Use a heredoc for a multi-line body.
- **Read an issue**: `gh issue view <number> --json number,title,state,labels,body,comments`.
- **List issues**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'`, with `--label` and `--state` filters.
- **Comment**: `gh issue comment <number> --body "..."`
- **Label**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`
- **Close**: `gh issue close <number> --comment "..." --reason completed`. One call, so a guardrail cannot leave a half-applied state.

## When a skill says "publish to the issue tracker"

Run the `tracker-publish` command the skill gives. It writes to either Tracker.

## When a skill says "fetch the relevant ticket"

Run `gh issue view <number> --json number,title,state,labels,body,comments`.

## The ticket shape

Used by `/skillworks:to-tickets`. This is the team's taste in tickets, so edit it to fit how the team works.

- **Size**: each ticket fits in a single fresh context window.
- **Title**: every ticket title begins with "TICKET:".
- **Paths**: avoid specific file paths or code snippets, because they go stale fast. Exception: if a prototype produced a snippet that encodes a decision more precisely than prose can (state machine, reducer, schema, type shape), inline it and note briefly that it came from a prototype. Trim it to the decision-rich parts.
- **Body**: every ticket uses this template.

```markdown
## Parent

A reference to the parent issue on the tracker (if the source was an existing issue, otherwise omit this section).

## What to build

The end-to-end behaviour this ticket makes work, from the user's perspective — not layer-by-layer implementation.

## Acceptance criteria

- [ ] Criterion 1
- [ ] Criterion 2

## Blocked by

- A reference to each blocking ticket, or "None — can start immediately".
```

## Spec loop operations

Used by `/skillworks:to-tickets`, `/skillworks:implement`, `/skillworks:spec-drift-check`, `/skillworks:spec-name-check`, `/skillworks:spec-deepening-check`, `/skillworks:spec-simplify-check`, the `spec-loop` command and the `spec-commits` command.

A **spec** issue is the parent. Its **tickets** are GitHub sub-issues of it. That parentage scopes the loop: a driver reads one spec's children and nothing else, so two people running the loop on two specs cannot take each other's tickets.

Read everything through `gh api`. The `gh` flags for sub-issues and dependencies only arrived in gh 2.94.0; `gh api` works on every version. The skills make no write below by hand: `tracker-publish` makes them, and the calls are here so a person can check what it did.

- **The numeric database id.** Both write endpoints below take an issue's numeric `id` — not its `#number`, and not its `node_id`. `gh issue view --json id` hands you the node id, which they reject. Get the right one with `gh api repos/<owner>/<repo>/issues/<n> --jq .id`.
- **Make a ticket a child of a spec**: `gh api --method POST repos/<owner>/<repo>/issues/<spec>/sub_issues -F sub_issue_id=<ticket-db-id>`. Limits: 100 sub-issues per parent, 8 levels of nesting.
- **List a spec's tickets**: `gh api --paginate repos/<owner>/<repo>/issues/<spec>/sub_issues`.
- **Find a ticket's spec**: `gh api repos/<owner>/<repo>/issues/<n> --jq .parent_issue_url`.
- **Add a blocking edge** ("A blocks B"): POST to **B's** `blocked_by` with **A's** id — `gh api --method POST repos/<owner>/<repo>/issues/<B>/dependencies/blocked_by -F issue_id=<A-db-id>`. There is no `blocking` write endpoint; the asymmetry is deliberate. Limit 50 per relationship type.
- **Is a ticket startable?** `gh api repos/<owner>/<repo>/issues/<n> --jq '.issue_dependencies_summary.blocked_by'`. That field counts **open** blockers only, so `0` means go. Do not count the `dependencies/blocked_by` list instead — it includes closed blockers.
- **Claim a ticket**: `gh issue edit <n> --add-assignee @me`, then pause and read the assignees back. There is no compare-and-swap anywhere on the Issues API, so two claims can both succeed. Reading back detects the race; nothing prevents it.
- **Write a spec**: `tracker-publish spec <slug> <file>`, with the spec's branch last in PR mode. The file opens with `# SPEC: <title>`. The command files one issue with that title, the text below the heading as its body and the `ready-for-agent` label, and prints its number and URL. In PR mode it writes the `## Branch` section from the branch named. The body opens with a hidden line that holds a hash of the spec. A rerun finds the open `ready-for-agent` issue that holds the same spec by that line and prints that one instead, so it files no second spec. A spec with the same title as an open spec and a different body gets an issue of its own, and the command says which open spec shares the title. `/skillworks:to-spec` says how.
- **Write a spec's tickets**: `tracker-publish tickets <spec> <file>...`, every file at once, the same files as with the files Tracker. It files each ticket blockers first as an issue with the `ready-for-agent` label, makes it a sub-issue of the spec, adds a blocking link for each ticket its `blocked-by` names, and prints each issue number. The issue body opens with a hidden line that holds the spec's number, then the text below the ticket's `# ` heading, with no frontmatter. A rerun matches each file to an open sub-issue of the spec by title. A ticket not yet linked to its spec, an open `ready-for-agent` issue with no parent, matches only when its title is the same and its hidden line names the spec, so another spec's ticket is never taken. The rerun files only what is missing and adds only the missing links, so two tickets with one title are turned down. `/skillworks:to-tickets` says how.
- **Record a drift report**: `tracker-publish drift-check <spec> <file>`. The file opens with `## Drift report`, and the command posts it as a new comment on the spec issue and prints the comment's URL. A rerun adds another comment and leaves the old one, since the loop reads the last comment. `/skillworks:spec-drift-check` says how.
- **Record a Name report**: `tracker-publish name-check <spec> <file>`. The file opens with `## Name report`, and the command posts it as a new comment on the spec issue, as for a drift report. `/skillworks:spec-name-check` says how.
- **Record a Deepening report**: `tracker-publish deepening-check <spec> <file>`. The file opens with `## Deepening report`, and the command posts it as a new comment on the spec issue, as for a drift report. `/skillworks:spec-deepening-check` says how.
- **Record a Simplify report**: `tracker-publish simplify-check <spec> <file>`. The file opens with `## Simplify report`, and the command posts it as a new comment on the spec issue, as for a drift report. `/skillworks:spec-simplify-check` says how.
- **Never use `is:blocked` in search** without `-f advanced_search=true`. On the legacy path it silently degrades to a free-text match on the word "blocked" and returns confident nonsense.

Sub-issues carry **no** blocking semantics. A spec with open children is not reported as blocked. Ordering comes from the dependency edges alone.

### Two conventions the loop leans on

These are load-bearing, and [ADR 0021](../adr/0021-the-loop-lands-each-ticket-as-it-finishes.md) says why. Closing with a comment is already the habit. The reference form is new: the commits before it say `Closes #<n>`, which the first rule now turns down.

- **A commit names its ticket.** In the loop, the Plugin's `PreToolUse` hook adds the `Ticket` trailer to every commit a loop Session makes, from the ticket the loop handed that Session, so no model types it. A hand commit still types it: put `Ticket: #<n>` in the message's trailer block — the last paragraph, held off the body by one blank line. Any other trailer sits beside it inside that same block with no blank line between them. Git reads the last paragraph and no earlier one, so a trailer stranded above a blank line is not a trailer.
  - **Read it back**: `git log -1 <commit> --format='%(trailers:key=Ticket,valueonly)'`. That is the whole lookup — no tracker call, no search.
  - **It scopes a spec's checks.** The drift check and the Name check read only the commits whose `Ticket:` trailer names one of the spec's tickets, and never a commit with no trailer. A hand fix that should count for a spec carries `Ticket: #<n>` for one of its tickets.
  - Never use `Closes #<n>`, `Fixes #<n>` or `Resolves #<n>`. Those close the issue the moment the commit lands on the Target branch, and an auto-closed issue carries no Closing note.
- **A ticket is closed with a comment.** `gh issue close <n> --comment "..." --reason completed`. The comment names the commit, what was done and which tests prove it. It is the richest source of intention in this repository, and skills read it back.

A commit also names the Session that made it, though the loop leans on none of it. The Plugin's `PreToolUse` hook adds `Skillworks-Session: <id>` to every `git commit` Claude runs through the Bash or PowerShell tool, in the same trailer block as `Ticket:`. The id is the Session's `session.id`. A commit that more than one Session wrote, such as an amend by a second Session or a Keep of a stopped run, carries one line for each of them. A commit a person makes outside Claude carries none, and Land never asks for one. The hook also adds the credit line for Claude when `co-authored-by` in `docs/skillworks/loop.json` says `show`, and adds none when it says `hide`. With either answer, it refuses a commit whose message holds a credit line for Claude that the model typed, and the Session runs the commit again without it. A credit line that names a person is never refused.

- **Read it back**: `git log -1 <commit> --format='%(trailers:key=Skillworks-Session,valueonly)'`. Each line is one Session. A team with `session-trailer` in `docs/skillworks/loop.json` set to `hide` has no such trailer to read: the hook and the Keep write none.
- **Take the id** to the Stores, where it is the `session.id` on every event that Session sent, or to `claude --resume <id>` on the machine that made the commit. The resume works only there, because the Session's history lives on that machine.

## The files Tracker

Used when `tracker` in `docs/skillworks/loop.json` says `files`. The specs and tickets sit in the Sidecar: a folder beside the repo's main checkout, with the same name and `-skillworks` on the end, such as `shop-skillworks` beside `shop`. Each change to it is a plain file write under a lock held in the Sidecar, and each read takes the same lock, so a read never sees half of a write. Nothing is committed, so a spec or a ticket has no history. Nothing about a spec or a ticket is pushed, so the files Tracker serves one machine. Every worktree of the repo finds the same Sidecar.

Each spec is a folder under `.specs/` in the Sidecar, and each ticket a Markdown file of its own in that folder's `tickets/`:

```
shop-skillworks/
  .specs/
    0007-local-tracker/
      spec.md
      tickets/
        01-read-loop-json.md
        02-close-in-worktree.md
```

The Sidecar sits outside every worktree, so a Session reads it with `tracker-show` and closes a ticket with `tracker-close`, and never opens its files by hand.

### A spec and its tickets

Each file opens with frontmatter. A ticket's body follows "The ticket shape".

```markdown
---
status: open
blocked-by: [1]
---

# TICKET: Close the ticket in the worktree
```

- **`status`**: `open` or `closed`, on `spec.md` and on each ticket.
- **`blocked-by`**: the numbers of the tickets in the same spec that this one waits for.
- **`branch`**: on `spec.md` alone, when `target-branch` says `pr`. It names the spec's own branch, and the loop Lands each ticket there.
- **`hash`**: on `spec.md` alone. `tracker-publish` writes it, so a rerun finds the spec it already wrote.

A ticket's number is local to its spec, so a ticket is named by both: `<spec>/<ticket>`, such as `7/2` for ticket `02` of spec `0007`. The loop hands each Session its ticket in that form, as in `/skillworks:implement 7/2 --finish`.

- **Read a spec or a ticket**: `tracker-show <spec>` prints its `spec.md`, and `tracker-show <spec>/<ticket>`, such as `tracker-show 7/2`, prints the ticket's file, frontmatter and all.
- **Find a ticket's spec**: the number before the `/`.
- **Write a spec**: `tracker-publish spec <slug> <file>`, with the spec's branch last in PR mode. Under the lock, it numbers the spec one above the highest of the Sidecar's specs and of every spec number the loop's state on this machine already uses, and writes the folder with its frontmatter. A rerun with the same spec prints the open spec it already wrote, and writes nothing. `/skillworks:to-spec` says how.
- **Write a spec's tickets**: `tracker-publish tickets <spec> <file>...`, every file at once. `/skillworks:to-tickets` says how.
- **Is a ticket startable?** It is open, and every ticket in its `blocked-by` is closed in the Sidecar.
- **List what is open**: each folder in `.specs/` in the Sidecar whose `spec.md` says `status: open`, and in each one the tickets that are startable. `tracker-show` prints each file.
- **Record a drift report**: `tracker-publish drift-check <spec> <file>`. The file opens with `## Drift report`, and the command puts it at the end of the spec's `spec.md` in place of any earlier one, since there is no issue to comment on. The loop reads it back from there. `/skillworks:spec-drift-check` says how.
- **Record a Name report**: `tracker-publish name-check <spec> <file>`. The file opens with `## Name report`, and the command puts it below the drift report in place of any earlier one. A new drift report takes it away, since a new drift check starts the judging again. `/skillworks:spec-name-check` says how.
- **Record a Deepening report**: `tracker-publish deepening-check <spec> <file>`. The file opens with `## Deepening report`, and the command puts it above the drift report in place of any earlier one, since the Deepening check runs first. A new drift report leaves it where it is. `/skillworks:spec-deepening-check` says how.
- **Record a Simplify report**: `tracker-publish simplify-check <spec> <file>`. The file opens with `## Simplify report`, and the command puts it below any Deepening report and above the drift report, in place of any earlier one, since the Simplify check runs after the Deepening check and before the drift check. A new drift report leaves it where it is. `/skillworks:spec-simplify-check` says how.
- **Claim a ticket**: there are no claims. The Sidecar serves one machine, and `spec-loop` refuses to start a spec that already has a loop running on it, so no two loops build the same ticket.
- **Close a ticket**: `tracker-close <spec>/<ticket> <note-file>`. It sets `status: closed` and puts the note at the end of the ticket's file, under `## Closing note`. On a ticket already closed it changes nothing and says so.

### The two conventions, with files

These stand in for the two above.

- **A commit names its spec and its ticket.** Put `Ticket: <spec>/<ticket>` in the message's trailer block, such as `Ticket: 7/2`, in the same trailer block as any other. Read it back the same way: `git log -1 <commit> --format='%(trailers:key=Ticket,valueonly)'`. A spec's checks read only the commits whose trailer names one of its tickets, and never a commit with no trailer, so a hand fix that should count for a spec carries `Ticket: <spec>/<ticket>` for one of its tickets.
- **Under Sidecar Steering no commit carries a `Ticket:` trailer.** The team the work goes to sees no trace of the loop. The hook adds no trailer and refuses a commit that holds a Claude credit line, and the loop keeps each ticket's Landed commits in a list in the Sidecar, which its checks read in place of the trailer. So write no trailer and no Claude credit line in a commit message, and a commit made by hand counts toward no ticket.
- **A ticket is closed with a Closing note, through `tracker-close`.** The Session commits the code, then closes the ticket in the Sidecar, before the loop Lands it, as with GitHub. The close sets `status: closed`, and the note under `## Closing note` holds what the Closing note holds on GitHub: what was done, which tests prove it, which checks did not run, and any finding left unfixed with the reason. When the Land fails, the loop sets `status: open` again, so a close never outlives the work it closed. Skills read the note back.
- **A spec is closed by its loop.** After the last ticket and the drift check, the loop sets `status: closed` in `spec.md` in the Sidecar. Never close it by hand while a loop runs on it.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a single issue with **child** issues as tickets.

- **Map**: one issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body. `gh issue create --label wayfinder:map`.
- **Child ticket**: an issue linked to the map as a sub-issue, by the call above. Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, assigned to the driving dev.
- **Blocking, frontier query, claim**: as in "Spec loop operations". A ticket is unblocked when every blocker is closed.
- **Resolve**: `gh issue comment <n> --body "<answer>"`, then `gh issue close <n>`, then append a context pointer to the map's Decisions-so-far.
