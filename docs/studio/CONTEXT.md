# Skillworks

Skillworks builds, ships and measures Claude Code agent skills. It publishes one Claude Code
plugin through a marketplace, and it runs a local app for watching how those skills behave.

## Language

### The plugin

**Plugin**:
The one installable unit Skillworks publishes. It is the product. It holds skills, hooks, output
styles and MCP servers.
_Avoid_: Catalogue, package, bundle, module, library, registry, pack

**Marketplace**:
The file that tells Claude Code where to get the Plugin. Each repo owns one, named for the repo, so
no two repos share a name on one machine. A client repo's Marketplace pins the Plugin to one commit
of Skillworks. Skillworks's own Marketplace is its `plugins/` folder, so it always runs the code on
disk, and Studio reads the skills of every plugin it holds.
_Avoid_: Feed, source, channel

**Skill**:
A folder of instructions Claude reads when a task matches it.

**Engine**:
A skill Claude picks up on its own. Its description competes for space in the skill listing, so
engines are capped in number.
_Avoid_: Model-invocable skill, auto skill

**Entry point**:
A skill a developer types. Its description is kept out of the model's context, so entry points cost
nothing to add.
_Avoid_: Slash command, manual skill

### The app

**Studio**:
The local app for watching, authoring and testing the Plugin. It runs on the developer's own
machine because authoring writes files and evals start `claude`. What it measures it reads from the
Stores and from nothing else. It never mines the transcripts Claude Code keeps in a developer's
Claude folder, because what one machine holds speaks for that machine alone.
_Avoid_: Reader, console, portal

**Health**:
How each **part** of Studio is doing, in one place. A part is working, starting, off or broken. A
switch nobody flipped is off and not broken, because only one of those is a fault and only one of
them is the developer's to fix. Every part that is not working names the action that would change
it.
_Avoid_: Status, diagnostics, readiness

**Lamp**:
What Health shows for one part: a symbol, a word and a colour. The symbol alone says which state the
part is in, so colour is never the only signal.
_Avoid_: Indicator, light, badge

**Home**:
The page Studio opens on. It holds a panel for each of Studio's jobs, Dashboard, Author, Test and
Publish, and one for Sessions, and leads to the ones that are built.
_Avoid_: Landing page, start page, index

**Page**:
One address in Studio: the name it is known by, its symbol, the title its tab carries, and the Page
above it. Home is the only Page with none above it, so every other Page has one to go up to. A Page
nobody built is still named, so Home can show the job and say it is not there yet.
_Avoid_: Screen, place, destination

**Dashboard**:
Studio's first job, and the page that does it: which skills fire, how often, in which Repositories,
and what they cost.
_Avoid_: Watch, summary, overview

**Map**:
The picture the Dashboard draws: one Tile for each Skill, sized by the figure the reader picked. It shows
the largest 25 Skills, so every Tile's area is true. A Skill it leaves out is named beneath it, with
the reason.
_Avoid_: Treemap, chart, grid

**Tile**:
One Skill's place on the Map. Its area is that Skill's share of the figure the Map is sized by, and
never less than a fiftieth of the Map, so no Skill is too small to read or to click.
_Avoid_: Cell, box, block

**Alphabet**:
One set of symbols with one job between them: which thing it is, what state it is in, what caused
it, or which way an order runs. A symbol belongs to one Alphabet, so the same mark never means two
things on one screen.
_Avoid_: Symbol set, icon set, glyph set

**Key**:
One of a row of buttons a reader presses to choose, with one pressed at a time and none pressed
where the reader has not chosen. It carries a word, and a symbol beside it where its Alphabet has
one.
_Avoid_: Toggle, chip, segment

**Palette**:
The whole set of colours Studio draws with, each named for what it is for and not for what colour it
is. Nothing on screen takes a colour from outside it, so contrast is checked once, over every pair
Studio actually puts together.
_Avoid_: Theme, colour scheme, swatch

**Wire**:
The one way the front end asks Studio's API for something and reads the answer back, whether the
answer comes whole or a line at a time. A broken Wire says only that the API was not reached, never
that a store fell short, so it is never read as a Gap.
_Avoid_: HTTP, client, transport

**Clock**:
The one thing Studio asks what the time is. Everything that needs now, a wait or a delay reads it,
so a test can hold time still and move it on purpose rather than race the machine's.
_Avoid_: Time provider, timer, system clock

**Harness**:
What a test stands a part of Studio up on: a host to send requests to, a stand-in for a store, and a
Clock that does not move. Nothing in a Harness ships, so a Harness is built for the test to read and
never for the screen.
_Avoid_: Fixtures, scaffolding, rig

### Measurement

**Telemetry**:
The events Claude Code sends while it is switched on. Everything Studio measures is telemetry.
_Avoid_: Usage data, metrics

**Stores**:
The Events store, the Trace store, and the Collector that fills them both. They are the whole of how
telemetry reaches Studio and the whole of how Studio reads it back, so a figure Studio cannot give
is one the Stores could not give it.
_Avoid_: Backend, data layer, persistence, infrastructure

**Patience**:
How long Studio waits on a store before it gives up and reports a Gap. It is measured on the Clock
and never on the machine's, so a busy machine cannot run it out for Studio. It starts when a read
goes out to the store, so a read that waits its turn inside Studio has not found the store short.
_Avoid_: Timeout, budget, deadline, expiry

**Collector**:
The part that takes everything Claude Code sends and hands it on, events to the Events store and
Spans to the Trace store. Nothing Studio measures arrives any other way. It takes each kind on a
door of its own, so a Collector that takes one and refuses the other leaves a whole kind of answer
missing while both stores still answer well.
_Avoid_: Gateway, pipeline, forwarder, hop

**Events store**:
The organisation's store that Claude Code's telemetry events arrive in, once telemetry is switched
on. With the Trace store it is one of the two places Studio reads what it measures. Studio keeps
nothing of its own.
_Avoid_: Event log, telemetry store, transcript store, database

**Activation**:
One occasion on which a skill fired. It holds only what Claude Code said when the skill fired: the
skill, the time and its Origin, with its Session and its Repository where those are not already
known. A list of one Session's Activations knows both, so it keeps how long the skill ran instead.
_Avoid_: Invocation, call, skill call, firing, run, usage

**Trigger**:
What caused an activation: Claude chose the skill, a developer typed it, another skill called it, or
an agent preloaded it. All four are Activations, but only Claude choosing a skill is evidence that
its description works.

**Provenance**:
Where a Skill came from and what set it off.
_Avoid_: Lineage, delivery, history

**Measure**:
One number a list reports, read from the stores over a span. A Measure arrives on its own and falls
short on its own, so a list can be whole in its rows and still be missing one. A Measure nobody has
read yet is blank, and one that fell short is a dash.
_Avoid_: Metric, statistic

**Figure**:
A number as Studio writes it for a reader: money, a count, a share or a length, each in the form
that reader reads it in. A Measure is the number; a Figure is how it is written, so one Measure is
one Figure on a Tile and another in a table.
_Avoid_: Format, display value, rendering

**Gap**:
Which way an answer from the Events store fell short, when it did: the store was unreachable,
telemetry was never switched on, or the period was genuinely quiet. Each can arrive as nothing at
all, so the Gap is the only thing that tells them apart, and each one means something different for
the developer to do. Words the person switched off are a fourth way: the events arrived and the
Prompts in them were withheld, so the Session is there and still cannot be read. That one is read
from the Session itself, so it holds for a Session recorded on any machine. Whether telemetry is
switched on is read from the machine Studio runs on, so that Gap speaks for this machine only. An
answer the store cut short is a fifth way: it hands back as much as one read takes and never says it
held more, so what arrived is part of the answer and is never read as the whole of it. A period a
store holds nothing for is labelled missing, never shown as none. A store that stops
answering part way keeps the days already read, and the Gap names the days it could not read. The
Events store and the Trace store answer on their own, so a Gap names which of them fell short. A
list's Measures answer on their own too, so a Gap names the Measures it could not read while the
rows stand without them.
_Avoid_: Error, empty, null

**Arriving**:
An answer from a store that has not finished reaching the screen. What has landed is shown at once,
and its Measures can still grow. It is **complete** when its last part lands. An arriving answer has
not fallen short, so it is not a Gap, and a complete answer can still carry one. A Session arrives
in two parts, its events and then its Spans, so its Depth can grow from Thin to Full as a reader
looks at it. A Sessions list arrives in parts as well: its rows first, and then behind them its
Measures and a line of Depths, in whichever order they land.
_Avoid_: Loading, pending, partial, streaming

**Gate**:
The reads a list waits for before it draws a row. They are the ones that decide which rows exist and
what each is called, so a row is whole the moment it appears and never changes under the reader's
hand. A Filter that decides which rows exist puts its read in the gate too. Every other read arrives
behind the rows. A gate read that falls short leaves no rows to stand, so the table is empty
with a Gap; a read behind the gate that falls short costs a Measure and no rows.
_Avoid_: Barrier, blocker, first pass, critical path

**Origin**:
One way a Skill was delivered and set off: its Trigger, the place it was loaded from, and the Plugin
and Marketplace behind it where a plugin delivered it. A Skill name with two Origins is two Skills
sharing a name.

**Repository**:
The git repository a session ran in, named `owner/name` from its `origin` remote. A session with no
`origin` remote has no Repository, and a Filter that asks for one leaves it out.
_Avoid_: Project, folder, workspace

**Turn**:
One request to the model, the tokens it spent and what it cost. It is the unit of spend.
_Avoid_: Message, round trip

**Cost**:
What Claude Code estimates a Turn cost, at the prices it was sent with. Studio never prices a Turn
itself, so a wrong price is corrected where Claude Code takes its prices, not in Studio.
_Avoid_: Price, bill, spend total

**Each**:
The Cost of a skill's Activations divided by how many there were. A skill with no Activations has no
Each and reads **None**. A skill whose spend Claude Code will not name has none either and reads
**Not named**, because the first says the description may be broken and the second says a real cost
is hidden. A dash means there is no answer at all, so it never stands for a missing Each.
_Avoid_: Per activation, per firing

**Attribution**:
The link from a unit of spend back to the skill that caused it. A Turn is attributed to the skill
Claude Code says was in force when the request was made, so the turn that chose a skill belongs to
no skill. A Tool call is attributed to the skill of the last Turn its own agent sent before it. Only a
Span says which agent that was, so in a Session with no Spans a Tool call's skill is **not known**.
Studio never infers a skill Claude Code did not name.

**Unnamed spend**:
The Turns whose skill was in force but that Claude Code will not name, because the skill came from
a plugin outside Anthropic's marketplaces. It is shown as one amount of its own and never shared out
among skills. It is not the same as a Turn that belongs to no skill.
_Avoid_: Third-party, unattributed, unknown

**Model**:
Which model answered, as telemetry spells it. It is what makes two costs comparable.
_Avoid_: Engine, LLM

**Effort**:
How hard the model was asked to think on a Turn. It moves the cost without moving the Model, so it
is reported beside it.
_Avoid_: Reasoning level, thinking budget

**Purpose**:
Why a Turn was sent: for the work of a Prompt, for a Subagent's work, or as a Side request. A reader
meets it as **why it ran**.
_Avoid_: Source, query source, reason

**Side request**:
A Turn Claude Code sends for itself and not for the work a person asked for: a recap, a session
title, a next-prompt suggestion, a compaction, a Subagent's summary, a web page read or a web search.
Its Cost counts like any other Turn's.
_Avoid_: Upkeep, background request, overhead

**Filter**:
The one way every list narrows: a span of days, a Repository and a Skill. The span is
counted in whole UTC days and takes both ends in. With no span, a list covers the **lookback**, the
last seven days, and says so. The Sessions list is the one list no span narrows: it starts at now
and reaches further back each time the reader asks for more. A Skill that never fired belongs in the unnarrowed answer, where its
zero says the description may be broken; a filter that asks what happened in a chosen span or one
Repository leaves it out, because it did not happen there.
_Avoid_: Query, search, scope

**Lookup**:
The box on the Sessions list that takes a Session's id. While the text is part of an id, it keeps
only the rows already read whose id starts with it. A whole id that no row holds is asked of the
stores over the Lookup's **reach**, the last ninety days, so a run from long ago is one paste away.
A run older than the reach is not found, and the Lookup says how far it looked. A whole id finds its
run whatever Repository or Skill the Filter holds, because it names one run. The reader opens a run
by picking its row, so an id that names no run never opens a page. It is not part of the Filter, and
a reload clears it.
_Avoid_: Search, find, jump

**Activation eval**:
A test of whether a skill activates on the prompts it should, and stays quiet on the ones it should
not. Cheap. Applies to every engine.
_Avoid_: Firing eval, trigger test, discovery eval

**Outcome eval**:
A test of whether a skill's output meets its contract once it has fired. Expensive. Applies only
where a skill promises something observable.
_Avoid_: Quality eval, judge eval

**Contract**:
The part of a skill's output that can be asserted without a model judging it.

### Sessions

**Session**:
One run of Claude Code, in one Repository, by one person. No event says a Session ended, so a
Session is **Running** while its last event is recent and never again after that. A Running Session
shows every figure as it stands now, and each can still grow. Nothing reads not known because a
Session has not ended. Its name is the title Claude Code wrote for it, and the first Prompt where it
wrote none.
_Avoid_: Conversation, thread, transcript

**Parent**:
A Session that started other Sessions of its own, each a Child. The list of Sessions shows a Parent
and never its Children, so one piece of work reads as one row. A Session with no Children is not a
Parent, and it shows as it always did.
_Avoid_: Owner, root session, group

**Child**:
A Session another Session started, as its own separate run of Claude Code. It names its Parent, and it
stays out of the list while that Parent is there to stand for it. A Session that names no Parent is never a Child, however it was
started.
_Avoid_: Owned session, spawned session, sub-session

**Latest**:
The instant that sets where a row sits in the Sessions list: the newest Prompt of its whole piece
of work, or, under a Skill filter, its newest Activation of that Skill. The list puts the newest
Latest first, and each read ends on the Latest of its oldest row. Work that shares that Latest is
drawn in the same read, because the next read takes only work older than it.
_Avoid_: Place, last activity, before, cursor

**Load more**:
The button under the Sessions list that reads the next fifty rows, older than the oldest row's
Latest. It is the one place the word load appears on screen, because it names what a reader asks
for. An answer still reaching the screen is Arriving, and never Loading.
_Avoid_: Show more, next page, more rows

**Prompt**:
The words a person typed, and nothing that followed them.
_Avoid_: Message, instruction, query

**Exchange**:
One Prompt and everything that followed it, up to the answer. It is the band on a timeline and the
block in a conversation, and many Turns sit inside one.
_Avoid_: Round trip, interaction, cycle

**Step**:
One thing in a Session that took time: a Turn, a Tool call, a hook run or a Subagent. Every Step has
a start and an end.
_Avoid_: Event, entry, item

**Tool call**:
One use of one tool by one agent.

**Main agent**:
The agent Claude Code runs a Session as. Every Step no Subagent ran belongs to it.
_Avoid_: Main thread, root agent, parent agent

**Subagent**:
An agent the main agent started. It has its own brief, its own Turns and its own Tool calls, and a
reader opens it the way they open a Session. Only the opening words of its brief survive, with the
length of the rest, so a Subagent is named by the description its caller gave it.
_Avoid_: Sub-task, worker, child agent

**Fault**:
A Tool call that failed, or a model error. Nobody chose it, and that is what makes it worth
counting.
_Avoid_: Error, failure, problem

**Friction**:
A Tool call a person refused, or one a hook blocked. Somebody chose it, so it is counted apart from
Faults and never added to them.
_Avoid_: Block, rejection, denial

**Verdict**:
Everything above a Session's timeline: its Headlines, its Findings, its Time breakdown and its Cost
breakdown. It reads the whole run and never the View, because it says how the Session went.
_Avoid_: Summary, overview, report

**Headline**:
One figure in the row that opens the Verdict: a Session's length, Cost, Tool calls, Faults, peak
context or Findings. It turns red when it is worth a person's attention.
_Avoid_: Tile, stat, KPI, card

**Finding**:
Something Studio names in a Session because it crossed a bar worth a person's attention. Every
Finding shows the figure it crossed on, so a reader sees how close the call was. Clicking a Finding
moves the reader to the moment it happened. A Finding that needs the Trace store reads **not known**
in a Session the store holds no Spans for, never zero.
_Avoid_: Insight, issue, alert

**Bar**:
The figure a Session has to pass before Studio names a Finding. Every bar is in one table, so what
counts as worth a person's attention is tuned in one place. A bar that was measured and not crossed
comes back as no Finding at all, and a bar only a Span could measure comes back with no figure.
_Avoid_: Threshold, limit, rule

**Trace**:
One Session as the Trace store holds it: its Spans, and the tree they make. The Trace panel draws
that tree.

**Trace store**:
The organisation's store that Claude Code's Spans arrive in, once traces are switched on. It answers
apart from the Events store, and it falls short apart from it.
_Avoid_: Tempo, span store, tracing backend

**Batch**:
The Spans the Trace store took in together, stamped with when they reached it and never with when
they happened. The store chooses which Batches to read by that stamp, so a period that ends before
the Spans arrived reads none of them, however well their own times fit it.
_Avoid_: Block, chunk, partition

**Span**:
One Step as the Trace store holds it, with the Steps that ran inside it. A Span says what an event
cannot: which Subagent ran a Tool call, how long it waited for a person's permission, and what came
back.

**Depth**:
How much of a Session can be read: **Full** when its Spans and its Prompts are both there, and
**Thin** when they are not. A Prompt whose words were withheld is not there, so a Session recorded
with the words switched off is Thin however whole its Spans. Each half is also reported on its own,
because a figure only a Span can give still stands when the words alone are missing. Each row of
the Sessions list shows it, so a reader sees what they can read instead of opening Sessions to find
out. It is not part of the Filter, because no store can narrow by it before the rows are read.
_Avoid_: Fidelity, completeness, quality

**Time breakdown**:
Where a Session's time went, as eight Parts that hold no moment twice and add up to its length:
your turn, nothing running, model thinking, tools running, waiting for your OK, hooks, only
subagents and side requests. Each Part is also reported with its overlaps, so a reader sees both
what a Part took on its own and what it took in all.
_Avoid_: Split, time analysis, profile

**Cost breakdown**:
Where a Session's Cost went: one share for each Exchange, with what its Subagents spent set apart
inside it, and one for the Turns before the first Prompt. The shares add up to the Session's Cost,
so no Turn is counted twice and none is left out.
_Avoid_: Cost analysis, spend breakdown

**Part**:
One of the eight things a moment of a Session can be spent on. A moment belongs to exactly one
Part, so the busiest Part that was running takes it. Waiting for your OK, hooks and only subagents
each need a Span, and all three read **not known** where no Span landed, never zero.
_Avoid_: Bucket, category, slice

**Spell**:
One bounded piece of a Session's time: a start and a length. What filled it is said beside it, a
Part or a Subagent, and a Spell with nothing beside it is only the piece of time. A View is applied
by clipping each Spell to it, so every figure beneath the timeline narrows without asking a store
again.
_Avoid_: Stint, stretch, interval, segment, block

**View**:
The part of a run a reader dragged over on the timeline. Every panel beneath the timeline reads the
View alone, so its figures answer the question the reader asked and no other. With no View, every
panel reads the whole run. The Verdict above the timeline always reads the whole run, so it holds
still while a reader digs in. A reader meets it as **in view** and never by name, so nobody has to learn a word to read a
figure.
_Avoid_: Brush, stretch, range, selection, window

**Highlight**:
The Steps of one skill or one tool that a reader picked beneath the timeline, lit on it while the rest
dim. A skill's Steps are the Turns attributed to it and the Tool calls they asked for. A Highlight
narrows nothing: every figure still reads the View.
_Avoid_: Filter, focus, selection

**Prompts**:
The list of every Prompt in a Session, in a drawer beside the timeline. It always holds the whole
run, so a reader can move from one Exchange to the next, and it dims the Exchanges outside the View.
A click on a Step opens it at the Exchange the Step sits in.
_Avoid_: Conversation, transcript, chat
