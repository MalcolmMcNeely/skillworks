---
name: grill
argument-hint: "[the idea or plan]"
description: A relentless interview to sharpen a plan or design, writing the glossary and ADRs as it goes and publishing the spec at the end.
disable-model-invocation: true
---

# Grill

Drive a design from the first question to a published spec.

## Process

### 1. Find the Target branch

Read `target-branch` in `steering-file docs/skillworks/loop.json`:

- A branch name is the Target branch. Go on to step 2.
- `pr` is PR mode. Each spec has a branch of its own, and the developer names it by the team's own rule. Ask the developer to name the spec's branch before the first question. Then run `spec-branch` with that name, the one command that makes it, so the steps are the same in every run:

  ```bash
  spec-branch <name>
  ```

  It makes the branch on `origin` from the default branch, opens the grill worktree on it, and prints the worktree's path. A branch that is already there, on `origin` or in this clone, is used as it is. When the checkout is on that branch, the checkout is the grill worktree, and the path it prints is the checkout's. That branch is the Target branch, and the grill worktree is where every word and ADR is read and written. Keep the name and the path: `skillworks:domain-modeling` writes there, and `skillworks:to-spec` publishes with the name. When it refuses, the name cannot hold a spec, such as the default branch, or a name an open spec holds. Pass on what it said, ask for the name again, and run `spec-branch` with the new name. Ask no design question until it prints a path.

The checkout stays on the branch it is on for the whole grill. A developer who starts on the default branch can start a second grill beside this one. In PR mode switch no branch in the checkout, open no pull request, and make no `gh` call to find the default branch. The developer opens the one pull request, from the spec's branch, after the loop Lands the spec's tickets on it.

### 2. Interview under both disciplines

Call the Skill tool with "skillworks:grilling", then with "skillworks:domain-modeling". The first owns the questions, the
second owns the words. Both run on every round.

**Check the Reuse map when the design is about to make a new Reusable.** A Reusable is code the team
wants used again and never built a second time, and the Reuse map is the team's list of them. Before
you ask about the new part, start one general-purpose helper agent, because it runs a command. Give it
the need in one sentence, and tell it to read `${CLAUDE_SKILL_DIR}/REUSE-MAP.md` and do what it says.
Never read the map in this Session, because the grill needs its room for the design. Pass on what the
helper returns with your next question about the part: a Reusable that exists, a map that is not
filled, or a missing file and what writes it. When the design makes no new Reusable, say nothing about
the map.

### 3. Walk the Surfaces when the frontier is empty

A Surface is a place a change can have to reach besides the code that does the work, such as the
README or the user docs. `steering-file docs/skillworks/surfaces.md` lists the team's Surfaces, one `##` section each,
with where it lives, the question to ask and what to capture. A `##` inside a code fence is an
example, not a Surface. A file with no Surface in it means skip this step. So does `steering-file` saying the file is missing.

The design is settled now, so each question can fit it. Walk the Surfaces by four rules:

- Ask about one Surface at a time, with the Surface's own question, and never present the list.
- Skip a Surface the change does not touch, without asking about it.
- Capture each answer as a requirement that travels with the spec: what the Surface has to say once
  the change Lands, shaped by the Surface's "What to capture".
- Point at a Surface's content by its path, and never copy it into the answer.

An answer that reopens the design goes back to step 2 as the next round.

The README Surface is the Surface whose heading is `## The README`, outside a code fence. When the
team has one, ask its question as any other. When the answer is that the change deserves README text
beyond what its "What to capture" allows, capture only what the limit allows, and keep the rest for
the gate: it goes into the spec's Out of Scope as "the README: a focused session". Nothing in the loop
builds that session, so file no issue for it.

### 4. Sum up

Sum up the shape that was settled:

- The problem, as the developer stated it.
- The design that answers it, and the decisions that shaped it.
- Each new Reusable the design makes, with the need it meets.
- Each Surface the change touches, with the requirement its answer captured.
- The words and the ADRs written along the way, each one already pushed.
- What the session ruled out, and why.
- When the change deserves README text the README Surface's limit does not allow, that it goes into
  the spec's Out of Scope as "the README: a focused session", and that nothing builds it.

Then ask the developer to confirm that this is the design.

This is the one gate. Every question before it is about the design, and everything after it runs
unattended, so the summary is what the developer consents to. It carries every decision the spec
will be built from.

### 5. On yes, write the spec

Call the Skill tool with "skillworks:to-spec". Then end with the spec number it publishes and the
next command, `/skillworks:spec-loop <n>` with that number, and name no other skill.

On no, the frontier was not empty. Take what the developer said as the next round and go back to
step 2.

## When a pull lands on settled ground

`skillworks:domain-modeling` reports when a pull brings down a teammate's change to ground this session already
settled.

Carry that report to the developer as questions. For each decision the change reopens, give the
question, the answer this session gave it, and the teammate's wording that puts that answer in
doubt. Ask them as the next round. The developer reads which decisions are open again, rather than
working it out from a diff.
