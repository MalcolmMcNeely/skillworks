# Loop

How an agent is steered in this repository, and how a session is watched. Studio is the app, and
Architecture is the shape Studio's code keeps. This context is neither: it is the setup an agent runs
under, and the scripts that drive it.

## Language

**Answer**:
What a person says to one Draft: accept, reject or `?`. Accept writes it into the repo, reject
drops it, and `?` leaves it where it is and puts it to talk on the next run. The skill reads each
Answer and never guesses one.
_Avoid_: Verdict, mark, decision, approval

**Answer sheet**:
The one file the Context backfill writes for a person to mark: every Draft with its evidence quoted,
every Question, and a place for an Answer on each line. It lives in the scratch folder, so a developer
can hand it to the teammate who was there, and nothing on it reaches the repo until it is applied.
_Avoid_: Review file, report, checklist, worksheet

**Baseline**:
The check of the Target branch, as it stands before the spec changes it, that a run makes before the
Cut: the machine is ready for the Suite, and the team's quick command passes. A red Baseline is not
the spec's to mend, so the loop stops and no Session is asked.
_Avoid_: Precheck, target build, health check

**Blind clone**:
A clone of this repo at a pinned commit with its glossaries, its map and its ADRs scrubbed from
every commit, and every commit line and file that named them blanked, so a skill run in it reads the
code and the history and never the answers. It serves the skill version under test from its own
Plugin. The records it lost are the held-out records, and a sheet written in it is scored against
them.
_Avoid_: Fixture, test repo, scrubbed clone, hold-out

**Blocked**:
A step or a check whose Session says, in the first line of its report, that it cannot do its work:
a Denial it cannot get past, or a ticket with nothing left to build. A choice is never the cause,
because a Session makes a choice itself and says what it chose. A check it cannot run is not one
either: it names that check for a person, and carries on. It is the Session's own word, so the
driver reads it and does not judge it. A ticket that waits on another ticket is not Blocked: it has
an open blocker.
_Avoid_: Stuck, walled, refused

**Build helper**:
A program a build starts that stays open after the build ends, so that the next build starts faster.
It belongs to no Session and no Step, so it holds memory after both have ended. There are two kinds,
the MSBuild helper and the Compiler server, and a team says for each kind whether its builds close
or keep it.
_Avoid_: Build server, node, daemon, worker

**Check maker**:
A command the Suite file names that prints checks, which the Suite runs as if the file named them.
It reads the repo as it is at each run, so a new project gets its check with no edit to the file.
_Avoid_: Check source, generator, check list

**Choice**:
What a Session settled by itself where its ticket left more than one way open. A point the ticket or
the spec names is not open, and a part that only touches the point does not open it, so a Choice
never goes against either of them. A question the ticket tells the Session to ask a person is a
Choice too, and it never keeps the ticket open. Only a step that builds makes one: the build, `fix`
and the Cut. A step that judges never does: a review that finds the change differs from the ticket
has a finding, and a check gives a Verdict. It says each one in a line the driver copies to the log,
so a person reads what was chosen and is never asked.
_Avoid_: Decision, pick, judgement call

**Clean**:
A worktree git reports nothing uncommitted in. A Kept job is Clean when its Job branch carries only
the commits the job had already made, and the driver reads the same fact of a finishing worktree
before it lets a step pass. One word, because a job that stopped and a job that finished are asked the same
question.
_Avoid_: Pristine, unmodified

**Closing note**:
What a ticket carries when it closes: what was done, the checks that proved it, and the findings left
as they were and why. It is the richest record of intention the loop keeps, and a Session resolving a
conflict reads it back. On GitHub it is the comment the ticket closes with, and with files it is a
section of the ticket's own file, so one word serves both Trackers.
_Avoid_: Closing comment, close comment, resolution

**Compiler server**:
The Build helper that compiles C#. Every build on the PC shares the one server, so its memory does
not grow with each loop.
_Avoid_: Compiler helper, shared compiler

**Context backfill**:
The Hidden skill that writes a repo's first glossary, context map and ADRs from its code and its
history, for a repo that was built before it had any. A developer types it once, after setup, and
nothing it finds reaches the repo until a person has accepted it.
_Avoid_: Dig, archaeology, recovery, bootstrap, history mining

**Cut**:
The step the driver takes before the first ticket, when a spec has none: a Session that breaks the
spec into tickets. It runs once for a spec and never for a ticket, so it is not one of the steps a
ticket takes.
_Avoid_: Ticket step, tickets step, breakdown

**Deepening check**:
The judge that reads the commits a spec's tickets Landed, once every ticket has Landed and before
the drift check, and looks for modules the work left shallow. Each Strong deepening opportunity it
finds becomes a deepening ticket of its own, up to a limit, and the loop builds each one like any
ticket. It changes no code itself, and it asks nobody which opportunity to take.
_Avoid_: Architecture check, architecture survey, refactor check

**Denial**:
A tool call Claude Code turned down because the session had no permission for it: a write to a
protected path, or a command no allow rule names. A session with no human cannot be asked, so a
Denial is final. Many Denials are worked around. One that stops a step is the case for running the
loop again in bypass mode.
_Avoid_: Refusal, wall, block

**Dev loop**:
The Grill, then the spec loop: the two stages a developer starts, one command each, to take an idea
to work that has landed. A stage of the Dev loop names only the next stage. Every other skill stays
open to a developer who types it, and the Dev loop never asks for one.
_Avoid_: Rail, main flow, happy path

**Departure**:
What Lands not as the ticket or the spec says. A step that builds makes one when two parts that both
name one point disagree and it takes the stricter one. Finishing makes one when it finds a fault it
may not fix, and tells it instead. Each is said in a line of its own, which the driver lists above
every Choice, so a person reads it first. The loop goes on. A review never writes one: a change that
differs from the ticket is a finding.
_Avoid_: Deviation, override

**Draft**:
A word, a context map or an ADR the Context backfill found, with the evidence that holds it,
waiting in the scratch folder for a person's Answer. It is never in the repo: an accepted Draft is
written into the glossary or `docs/adr/` as a record, and the Draft goes.
_Avoid_: Candidate, proposal, suggestion

**Drift check**:
The judge that gives each story, decision and Surface of a spec a Verdict once every ticket has
Landed. A Verdict judges the Target branch as it stands, so work that reached it by any way counts.
What nobody asked for is looked for only in the commits the spec's tickets Landed. It judges
against the spec and not the tickets, because a ticket that drifted still passed its own criteria.
It fixes nothing: the loop builds the Gaps it finds.
_Avoid_: Audit, acceptance check, final review

**Dumb zone**:
The part of a context window past the Smart zone. A model there does not fail loudly. It leaves out
an instruction, a constraint or the middle of what it read, and still sounds sure, so the error is
something missing and is easy to miss. Too many constraints push a model into it sooner.
_Avoid_: Degradation, drift, forgetting

**Edit**:
What a review axis changed in the worktree, as the driver read it and not as the session said it. The
driver takes a reading before the step and another after, and the difference between them is the
Edit. It is a record and never a judgement: an axis that edits is doing its job, so no Edit stops the
loop. What an Edit cannot be is silent.
_Avoid_: Record, change, diff

**Finding**:
One problem a judge reports in the code it reads, in one line: where it is and what is wrong. A
review has findings, and the Simplify check lists its findings in its report. A check of a spec's
items gives Verdicts instead.
_Avoid_: Simplification, issue

**Flake**:
A check that went red on one run of a Suite and passed on a later run of the same Suite, on the same
inputs. Nothing changed between the two, so the red was not the code's. A Flake counts as green, and
it is always reported, with its red output kept, so a check that flakes is never silent.
_Avoid_: Flaky test, intermittent, retry

**Fresh**:
A Session that starts with nothing in its context but what it Loads and what its prompt says. Its
opposite is a resumed Session, which carries on with all it already read and did. A Fresh Session
judges work it has no memory of writing, and starts in the Smart zone.
_Avoid_: Cold, blank, new

**Full run**:
The Suite run the driver makes once a spec run has Landed a ticket, on the newest Target branch, and
trusting no Proof. It proves the whole spec as it ships. By default it runs every check. A team whose
Suite is too large for that can make it run only the Touched checks.
_Avoid_: End run, final run, whole run

**Gap**:
An item of a spec the finished work does not yet deliver: a story or a decision the drift check found
Missing or Partial, or did not judge exactly once, or a Surface it found Out of step. The loop builds
its Gaps itself, in one ticket, once. A Gap still open after that stops the loop.
_Avoid_: Shortfall, hole, miss

**Grill**:
The stage where a developer and Claude argue a design out until nothing is left open, writing the
glossary and the ADRs as each settles, and ending in a published spec. The developer's yes to its
summary is the one gate before the spec loop runs with nobody watching.
_Avoid_: grill-with-docs, interview, design session

**Hand check**:
A check a ticket asks for that no Session can run, so a person runs it after the loop. It needs one
of three things no Session has: a real device, such as a printer or a phone; a real outside account
or service; or a person's eyes on the screen or the page. Nothing else is one. The Suite is never
one, because the driver runs it, and a question to a person is never one, because it is a Choice.
A step that builds names it and how to run it, once, the ticket still Lands, and the loop lists
each one when it ends.
_Avoid_: Manual check, unchecked, owed check

**Held**:
A worktree that had uncommitted work in it when the run stopped. A Keep commits that work to the
Job branch before the worktree goes, so Held says the Job branch carries work that reached no
commit of the job's own. Held is the case a Keep exists for, and Clean is the other one.
_Avoid_: Dirty, unsaved

**Hidden skill**:
A skill Claude never sees, so it never suggests it and cannot start it through the Skill tool. A
developer or the driver types it. The two stages of the Dev loop are hidden, and so are the steps the
driver types, so Claude can never send a developer off the Dev loop.
_Avoid_: Entry point, manual skill

**Journal**:
What the driver keeps of every Session result of a spec: one entry for each, in the order they came.
An entry is added and never written over, so an attempt that a Nudge or a rerun followed can still be
read. The counts of a run are made from it.
_Avoid_: History, archive, result log

**Keep**:
What the loop does to the worktree group a stopped run left behind. Each job's uncommitted work is
committed, its Job branch is renamed out of the way so the job can be opened again, and the worktree
goes. A Keep discards nothing, which is what lets one command restart a stopped run. Closing is its
opposite: a job that passed has its worktree and its Job branch both removed.
_Avoid_: Stash, salvage

**Job branch**:
The branch one job works on in its own worktree, cut from the newest Target branch. It goes with the
worktree when the job passes. A Keep renames it out of the way, and it is still a Job branch after.
_Avoid_: Ticket branch, work branch, feature branch

**Land**:
A finished ticket reaching its Target branch. The driver rebases the Job branch onto the newest
Target branch, proves the work survived and the suite is green, then pushes. A ticket Lands on its
own, the moment it passes, so a stopped run leaves every ticket before it already on the remote.
_Avoid_: Integrate, integration

**Layer**:
One source of the text a step reads: the repo, the Sidecar, or the developer's own user files. A
step gets every Layer at once, and each part of the text comes from exactly one of them. The user Layer is true only on one machine.
_Avoid_: Place, source, level

**Load**:
One instruction file reaching a session. It names the file, where it came from, when it came and why.
A Load is a fact about a session, never a judgement: a file that arrives when it should not have
still Loads. A memory file Claude Code wrote is a Load like any other. Its source is the machine and
not the repository, so two machines can Load different files at the same commit.
_Avoid_: Arrival, injection, attachment

**Machinery**:
What the Plugin runs and no team edits: its skills, the scripts they drive, the hooks and the output
style. It runs from the Plugin, so every repo runs the same code and one update reaches them all.
_Avoid_: Engine, tooling, framework

**MSBuild helper**:
The Build helper that runs a share of a build's projects. One build can leave many open, so their
memory grows with each loop.
_Avoid_: MSBuild node, MSBuild server

**Name check**:
The judge that reads the commits a spec's tickets Landed against the glossary once the Gaps are
built, and lists each name whose meaning moved and each concept that two tickets named two ways. A
name that another spec or a person brought in is not its to judge. The loop makes every rename it
lists, in a ticket of its own, and never asks whether to.
_Avoid_: Rename check, naming review, lint

**Nudge**:
What the driver sends to resume a Session that ended with work still owed: a ticket step, the Cut
or a check. It names what is owed, so the Session carries on with its context rather than starting
again. A Nudge answers a Session that stopped short, never one that could not run. It tells every
Session to answer Blocked only where the work cannot be done. What it says of a choice put to a
person depends on the step: a step that builds makes that Choice itself, a step that judges reports
it as a finding or gives the Verdict, and Finishing closes the ticket with the question and the
build's answer in the Closing note. A Session that still owes work after two of them stops the loop.
_Avoid_: Continuation, retry, prod

**Order of events**:
The order in which a test and the code it runs do things. It has to come out the same on a busy
machine as on a quiet one, so a test that acts while the code runs first waits on a fact that shows
the code is where the act needs it.
_Avoid_: Ordering, interleaving, timing

**Path rule**:
A rule in the Steering that names the files it is about. It Loads when a Session touches one of them,
and not at the start, whether the Steering sits in the repo or in the Sidecar. A Session touches a
file when it reads, edits or writes it, and when a diff it is shown holds a change to it, or a list of
changed files it is shown names it.
_Avoid_: Scoped rule, conditional rule, lazy rule

**Position**:
Where a running loop is now: the spec, the ticket, the step it is on, and how far through the run it
has come. The driver writes over it each time the loop moves on, so it holds the present and nothing
before it. The Journal is what keeps the past.
_Avoid_: Progress, status, state

**PR mode**:
The way a team works when it reviews each spec as one pull request. The developer names the spec's
branch, and Skillworks makes it, or uses it when the developer made it already. The developer opens
the pull request.
_Avoid_: Spec mode

**Prebuild**:
The one command a set of checks shares, which the Suite runs once before them, so the checks need
not build what they test. It runs only when a check that names it has to run, and it proves nothing
alone. A Prebuild that fails is red for every check that names it.
_Avoid_: Build (the loop's first step), shared build, compile step

**Proof**:
A check that passed on one exact set of its inputs, kept by the Suite. A check whose inputs match a
Proof is not run again, so work already proved costs nothing a second time. A Proof knows only what
is in the repository, so a change outside it, such as a new SDK, can leave one stale. The full run
after each loop run that landed a ticket trusts none, and a check red there loses its Proofs. A Proof
belongs to one clone and never leaves it.
_Avoid_: Cache, memo, result, receipt

**Question**:
A line on the Answer sheet for a change the history shows but never explains: the commits say what
moved, and no thread says why. A person writes the reason, and the next run makes it a Draft, or
writes `?` to talk it through. The skill never fills a reason in itself.
_Avoid_: Unknown, mystery, inferred reason

**Rerun**:
The command a check may name that runs again only the tests that went red on the check's last run,
and not the whole check. Its result counts, so it is not a Trial: a check red and then green on its
Rerun is a Flake. The team's command finds the tests that went red, so the loop never reads a test
runner's output.
_Avoid_: Retry, recheck, failed-only run

**Reusable**:
Code the team wants used again and never built a second time, such as a component, a service or a
helper that serves more than one feature.
_Avoid_: Shared part, building block, shared system

**Reuse map**:
The team's own list of its Reusables, one Steering file that points to a file for each area. Each
line names a need and the Reusable that meets it. It is not a full list of the code.
_Avoid_: Reuse list, catalogue, inventory

**Runner**:
The one way the driver reaches another program. It is injected, so a test supplies its own rather
than putting a fake on `PATH`.
_Avoid_: Spawn, shell, executor

**Seed**:
The Plugin's starting version of one Steering file, or of the `## Agent skills` block in `CLAUDE.md`.
Setup writes it into the repo, built from the team's answers where it needs them, and keeps a copy of
the Seed it wrote beside it, so a later run can tell the team's edits from a Seed that moved on.
_Avoid_: Template, default, stub

**Session**:
One run of Claude Code, from the first prompt to the last. It carries an identity that every Load and
every telemetry event of that run shares, which is what lets the two be read together.
_Avoid_: Conversation, chat, transcript

**Sidecar**:
A folder beside the repo, named for it with `-skillworks` on the end, that holds the files Tracker's
specs, tickets and the numbers they take, and with Sidecar Steering the Steering too. Its Steering
can go to a Steering repo, so a team shares it. Its specs and tickets never leave it, so they serve
the one machine it sits on.
_Avoid_: Sibling folder, specs folder, store

**Sidecar Steering**:
The way a team works when its work goes to a team that does not use Skillworks. The Steering sits in
the Sidecar and never in the repo, so each spec's branch holds only the work. It is always PR mode,
with the files Tracker.
_Avoid_: Export, Export branch, Steering branch, clean branch

**Simplify check**:
The judge that reads the commits a spec's tickets Landed, once every ticket has Landed and before
the drift check, and looks for code the work made harder than it has to be: what it does again that
the codebase already has, complexity it does not need, work it wastes, and a patch on a symptom
where a deeper fix belongs. What it finds becomes one simplify ticket, which the loop builds like any
ticket. It changes no code itself, and it judges no code outside those commits.
_Avoid_: Cleanup check, tidy check, quality check

**Smart zone**:
The part of a context window in which a model still keeps every instruction it was given. A session
is planned to finish its work inside it.
_Avoid_: Context budget, token limit, sharp window

**Statement**:
One thing a held-out record says, split out so a judge can answer yes or no to it: what was decided,
one reason, one option turned down, or its status. A record is found when the sheet holds every
Statement of its decision, and recall is counted over Statements by kind, because a decision has no
fixed size and two records can hold what one Draft holds.
_Avoid_: Claim (the Tracker's word for taking a ticket), fact, assertion

**Steering**:
What the loop reads about how to work: rules, tracker docs, review files, the Suite and the Team
plugin. A repo's Steering holds what is true only in that repo. Setup copies a starting version into
the repo, or into the Sidecar, as files, and the team owns them from then on. A skill of the Plugin
reads a fact about one repo from its Steering and never carries it.
_Avoid_: Config, guidance, policy

**Steering repo**:
The private git repo a Sidecar clones and pushes to, so a team under Sidecar Steering shares one copy
of its Steering. It holds the Steering of one repo, and each repo names its own. A Session reads the
copy on disk, as it stood when the Session started.
_Avoid_: Remote Steering, steering remote

**Step**:
One part of a stage of the Dev loop, with Steering of its own to read. The Grill's steps are the
`grill`, `gate` and `write-spec`. The spec loop's steps are the Cut, then each step of one ticket,
from `build` to `finish`, then the four judges at the end: the Deepening check, the Simplify check,
the drift check and the Name check. A judge is a step because it reads Steering of its own, the same
as `build` does. A step is not a stage: the Dev loop has two stages, and each holds steps.
_Avoid_: Phase, part

**Step time**:
When one piece of a run started and when it ended. A piece is a step, or the driver's own work
between steps that reads no Steering: the baseline, a ticket's Land and the Full run. A judge's
re-check counts under that judge's step. The driver keeps one for every piece it runs, in a run restarted
after a stop too, and never writes over one, so the pieces add up to the whole run and can be read back after it ends.
The Position holds only the step now, and the Journal holds only what each Session gave back.
_Avoid_: Timing, span, lap, duration

**Suite**:
The checks a repo names for the loop to run before a ticket Lands. The repo owns the list, so each
team says what green means for its own code. A Suite ends one of two ways that are never confused: it
went red, and the ticket goes round again, or the machine was not ready to run it, and the loop stops.
_Avoid_: Test run, pipeline, CI

**Surface**:
One place a change can have to reach besides the code that does the work, such as the docs, a public
API or a sample app. A team lists its own, and the grill asks about each one a change touches, so no
Surface is left out of step without anyone deciding it.
_Avoid_: Axis, touchpoint, artefact

**Target branch**:
The branch a ticket Lands on. It is `main` for a team that pushes straight to it. In PR mode, it is the
branch the developer named when the design began.
_Avoid_: Runway, trunk, base branch

**Team plugin**:
The plugin a team under Sidecar Steering owns, beside the Plugin. It holds the Team skills of one
repo, and it is part of that repo's Steering, so it sits in the Sidecar and never in the repo.
_Avoid_: Repo plugin, second plugin, client plugin

**Team skill**:
A skill or a slash command in the Team plugin. The team writes it for one repo, and it can carry facts
about that repo, which a skill of the Plugin never does.
_Avoid_: Repo skill, custom skill, local skill

**Touched check**:
A check with an input that changed between the spec's base commit and the newest Target branch,
whoever changed it. A check that ignores no path is always touched.
_Avoid_: Changed check, affected check, impacted check

**Tracker**:
Where a repo keeps its specs and tickets, and their state: GitHub Issues, or files in the Sidecar.
The loop reads what is open, blocked and claimed from it, so a ticket's state has to be something
every loop sees. GitHub Issues also shows it to every teammate, and the Sidecar to one machine only.
_Avoid_: Backlog, board, issue store

**Trial**:
A run of some of a check's tests, where that check runs, so a Session tries its work without the
wait of the whole check. It proves nothing: it keeps no Proof, and the loop never reads it.
_Avoid_: Spot check, narrow run, focused run

**Turn**:
The right to push to one Target branch, held by one loop at a time in one clone. Each Target branch
has a Turn of its own, so loops that Land on different branches never wait for each other. A loop that lost a
push race waits for its Turn and holds it until it Lands, so the loops beside it cannot beat it again. A loop
that has not lost takes its Turn only for the push. A Turn orders the loops of one clone and no
others: a push from anywhere else can still beat it, and the loop tries again.
_Avoid_: Lock, mutex, queue

**Verdict**:
A judge's call on one item, written as one line the driver reads: Done, Partial, Missing or
Contradicts for a story or a decision, In step or Out of step for a Surface, and Done or Not done for
a rename. The judge makes the call and the driver only counts, so an item with no Verdict is a Gap
and never a pass.
_Avoid_: Mark, grade, status

**Visible skill**:
A skill Claude sees, so it can suggest it and start it through the Skill tool. The opposite of a
Hidden skill, and it says nothing about what the skill does: a step of the Dev loop can be visible,
as `to-spec` is, because another skill calls it.
_Avoid_: Engine, tool, model-invocable skill
