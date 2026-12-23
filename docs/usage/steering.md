# Steering

Steering is what your repo tells the loop about itself: its rules, its tracker docs, its review files
and its Suite. Setup copies a Seed of each file into your repo, and your team owns the files
from then on. A Plugin update never changes them by itself. A second run of setup brings in a newer
Seed and keeps your edits: [Setup](setup.md#run-setup-again) says how. Edit them by hand whenever your
team changes its mind, and commit the edit like any other change.

This page is the one living list of what a team steers and what is fixed. An ADR records a decision
as it was made. When a list changes, this page changes, and the ADR stays as it was.

Every Steering file lives in `docs/skillworks/`, so you find all of it in one place. The folder
carries the Plugin's name because other tools write their own files to `docs/agents/`. A few files sit
somewhere else, because a tool or a design puts them there. They are at the end of the list.

Each file below says what it does, which part of the loop reads it, and what your team can change in
it. [The loop](the-loop.md) has the steps these parts name, and [the step map](the-loop/step-map.md)
says which step loads each file.

## Steering in the Sidecar

The Steering can sit in the Sidecar instead of the repo. The Sidecar is the folder beside your repo,
named for it with `-skillworks` on the end. A team can share it through a
[Steering repo](the-loop/sidecar-steering.md#share-the-steering-through-a-steering-repo). Its being there turns Sidecar
Steering on: when the Sidecar holds `docs/skillworks/loop.json`, every Steering file is read from the
Sidecar, and none from the repo. No setting turns it on, so no setting can disagree with where the
Steering sits.

[Sidecar Steering](the-loop/sidecar-steering.md) is for work that goes to a team that does not use
Skillworks, so that team's repo holds no Steering at all. It needs PR mode and the files Tracker, and the preflight stops with any
other `target-branch` or `tracker`. `steering-file`, `allow-commands` and `set-co-authored-by` read
and write the Sidecar's copy, from the main checkout and from every worktree. The Sidecar's
`CLAUDE.md` and its imports load into each Session you start, so every skill reads your team's
rules. The paths on this page stay the same, measured from the Sidecar instead of the repo.

`show-steering` shows the repo, the Sidecar and the user Layers side by side, so you can see which one a step gets.
Under Sidecar Steering it also lists the Team plugin's skills and other parts, in a section of their
own, because a Team skill serves every step and no step in particular.

With no `loop.json` in the Sidecar, every Steering file is read from the repo, as below.

A team whose Steering sits in its repo keeps its own skills in the repo's `.claude/skills/`, which
Claude Code already loads. Under Sidecar Steering they go in the
[Team plugin](the-loop/sidecar-steering.md#the-team-plugin) instead.

## Every Steering file always exists

Each step of the loop leans on its Steering file, so every file setup seeds always exists. To want
less of a file, empty it down rather than delete it. Setup writes a missing file again, even one your
team deleted. The loop stops before any ticket runs when a file is missing, and its `ABORT` line names
the file and says to run setup.

## What always loads

Some Steering has to be in every Session from the start. A rule with no `paths:` is that kind. `CLAUDE.md`
loads each one with an `@` import:

```markdown
@docs/skillworks/rules/comments.md
@docs/skillworks/rules/file-placement.md
@docs/skillworks/rules/testing.md
@docs/skillworks/rules/words.md
```

So `comments.md`, `file-placement.md`, `testing.md` and `words.md` load into every Session, and into
every step of the loop. Keep them short, because every Session pays for each line. A rule that only some
files need can be a [Path rule](#path-rules) instead. `determinism.md` ships as a
[Path rule](#path-rules), so it has no import.

The preflight checks that each rule in `docs/skillworks/rules/` with no `paths:` still has its import.
Without that check, one deleted line would turn a rule off without a word. A new rule with no `paths:`
needs a new import line in `CLAUDE.md`, or the preflight stops. The loop runs the same check, so it stops
too, before any ticket runs. The check follows imports as Claude Code does: an import in a file that
`CLAUDE.md` imports counts, and one inside code does not.

## Path rules

A Path rule names the files it is about, and loads when a Session touches one of them. A Session that
never touches one does not pay for the rule's text. It works the same when the Steering sits in the repo
and when it sits in the Sidecar.

To make a rule in `docs/skillworks/rules/` a Path rule:

1. Write `paths:` in the frontmatter, at the very top of the file. It takes a list, or one string with
   commas between the globs:

   ```markdown
   ---
   paths:
     - "src/**/*.cs"
     - "tests/**/*.cs"
   ---

   # The API
   ```

2. Delete the rule's import line from `CLAUDE.md`.

The globs mean what they mean in a Claude Code rule with `paths:`, and they match from the top of the
repo. Put quotes around each glob in a list, because YAML cannot read one that starts with `*` without
them. `show-steering <step> --path <file>` says which Path rules match a file.

Only a rule file directly in `docs/skillworks/rules/` can be a Path rule. One in a folder beneath it is
not read.

### What Claude sees

- **At the start**, one line for each Path rule: its title, its file and its globs. One sentence tells
  Claude to read a rule before it writes a file the rule names. Each subagent gets the same list.
- **On a match**, the rule's text, beside the result of the tool. A match is a read, an edit or a write of
  a file the globs name. It is also a shell command that only reads one such file, with `cat`, `head`,
  `tail`, `Get-Content` or `steering-file`. A Path rule whose own file Claude was shown in full, with any
  of these, counts as given. A `git` command in Bash or PowerShell whose output shows a diff, such as `git diff`,
  `git show` or `git log -p`, is a match for each changed file whose diff header reaches Claude, even
  through a pipe into `head` or `grep`. A file the diff deletes is not a match, and a renamed file
  matches by its new path. A `git` command run alone with `--name-only` or `--name-status` is a match
  for each file it lists. On a `--name-status` list a renamed file matches by its new path, and a
  deleted file is not a match. The same list piped through another command is not a match, and a
  `--stat` list is not a match. The text comes once for the
  Session and once for each subagent, however many files match. After compaction it comes again on the
  next match.

A shell command that changes a file, such as `sed -i`, does not bring a rule.

Claude Code cuts a hook's text above 10,000 characters, so a rule is sent whole or not at all. The Plugin runs
the hook four times on each match, so the rules that match can fill up to four texts. The hook works out how
many texts the rules need, and you set nothing. Claude gets the path of a rule that is too big on its own, or
that finds no room in the four texts, and is told to read that file now. A rule Claude got as a path counts as
given, so it does not come again on the next match.

A list of Path rules too long to send at the start gives the lines that fit. Its last line says how many
rules are missing and which folder holds them.

### When to keep a rule always loaded

Keep a rule with no `paths:` when Claude needs it before it makes a file. A Path rule can load after the
first write, and then Claude has to correct the file. So a rule that says where a file goes, or how to
name it, stays always loaded.

### When a Path rule is wrong

The preflight and the loop warn about a Path rule that is wrong, and carry on. The loop warns before its
first ticket. The preflight's line starts with `warn`, and the loop's with `WARN`. A rule that is too big to
send also brings a line that starts with `WARNING` at the start of each Session, which you and Claude both see.

| The warning says | What it means | What to do |
|---|---|---|
| `has both paths: and an import` | The import loads the rule at the start of every Session, so its `paths:` does nothing. | Delete the import line to make it a Path rule. Delete `paths:` to keep it always loaded. |
| `matches no file that git tracks in the repo` | The globs name no file in the repo, so no file there loads the rule. Under Sidecar Steering too, the files are the repo's and not the Sidecar's. | Change its `paths:`. When the files do not exist yet, the warning goes away once git tracks one. |
| `is too big to send` | The rule has more characters than fit in one hook's text. The warning gives its size and the most that fit. Claude gets its path to read, and not its text. | Split it into smaller rules, each with its own `paths:`. Or make it always load: delete its `paths:` and add the import line the warning gives. |
| `holds more Path rules than fit together` | All the Path rules together need more than the four texts the hook can send. Nothing is lost while a change touches files of only some of them. When it touches files of them all, Claude gets the paths of the rules left over. | Shorten the longest rules, or join rules that say the same. |

A rule whose frontmatter cannot be read counts as a rule with no `paths:`. So does one whose `paths:` is
empty or names every file, such as `**`. With no import it stops the preflight and the loop, so a typing
mistake never turns a rule off without a word. Mend the frontmatter, or add the import line.

## What loads on demand

Every other file in `docs/skillworks/` loads only when a skill reads it. A Session that does not need a
baseline does not carry it. So a long baseline costs only the step that reads it.

## The rules, in `docs/skillworks/rules/`

Each rule is prose with one YAML block at the end. The prose says what the rule asks for. The YAML
block holds its settings.

The settings that name what a rule judges start empty, so nothing is judged until your team fills
them in: `contexts`, `slices`, `concerns`, `test-roots`, `banned-words` and the words rule's
`skip-folders`. The others ship with a default your team can change: `doc-comments`, `clock`,
`max-types-per-folder`, `source-files`, `test-files`, the placement rule's `skip-folders`,
`banned-folder-names`, `name-map` and `test-placement`. `doc-comments` takes `none`, `code` or
`all`, and ships as `none`. `test-placement` takes `mirror` or `free`, and ships as `mirror`. In both `skip-folders` lists, an entry with no `/`, such as `bin`, skips every folder of
that name. An entry with a `/`, such as `src/Data/Migrations`, is a path from the repo root: it
skips that one folder and everything beneath it, and uses `/` on every OS.

| File | What it does | What reads it | What your team can change |
|---|---|---|---|
| `comments.md` | Says which comments earn their place, and where doc comments may go. Its keep and cut table is your team's taste in comments. | Every Session. The `sweep` step judges each comment the change wrote by its table. The `standards` review judges by it too. | The table, the prose, and `doc-comments`: `none` lets no source file carry doc comments, `code` lets code files carry them and not test files, and `all` lets any source file carry them. The check turns down any other value, `true` and `false` among them, and names the value it found. |
| `determinism.md` | Says how code reads time, and how a test keeps the order of events: before it acts while the code runs, it waits on a fact that shows the code is ready. So a test that fails means the code is wrong. | Each Session that touches a file its `paths:` names, because it ships as a [Path rule](#path-rules). `tdd` reads it by name when the work needs it. The `standards` review judges the change by it. No check reads the Order of events section, so only the `standards` review judges it. | The prose, `paths:` (the files that bring the rule, which ship as each source file type in any folder), `clock` (the type your code reads time through), and `contexts` (which parts of the code the rule judges). |
| `file-placement.md` | Says where each file goes: folder shape, file names, where tests sit, and how many types a folder holds. | Every Session. The `architecture` review judges the change by it. | Every setting: the Slices, the folder size, the name map, the test file patterns, the folders to skip, the banned folder names, and `test-placement`: `mirror` makes each test mirror the code file it tests, and `free` lets a test sit in any folder, so no check judges where it sits and `test-roots` does nothing. The check turns down any other value, and names the value it found. |
| `testing.md` | Holds your team's taste in tests: what to mock and what not to, the fake library your tests use, when a stand-in written by hand is right, one logical assertion per test, test names that say what and not how, and how high and how few the seams are. It has no settings. | Every Session, and `tdd` when it writes a test. The `standards` review is its only judge, because no check reads it. | All of its prose. |
| `words.md` | Lists the words that lost against a glossary word, one list per context. No source file uses a word that lost. | Every Session. The `standards` review judges the change by it. | The lists. A word joins a list when your glossary settles it and the code reaches for the loser again. |

A check can read a rule's YAML block and fail the Suite on a breach. The Plugin ships no such check.
It is yours to add, as a check in your Suite.

## The files in `docs/skillworks/`

| File | What it does | What reads it | What your team can change |
|---|---|---|---|
| `issue-tracker.md` | Says how the skills read and write each Tracker. The skills write both Trackers through `tracker-publish`, and the `gh` calls stay for reading `github`. With `files` it names the `.specs/` files and their frontmatter. It holds the ticket shape, and the two conventions the loop leans on: a commit names its ticket, and a ticket is closed with a note of what was done, as a comment on GitHub or as a `## Closing note` in the ticket's file. | `/skillworks:to-spec` and `/skillworks:to-tickets`, the `spec` review, `finish`, the Deepening check, the Simplify check, the drift check and the Name check. | "The ticket shape": the size of a ticket, its title and its sections. That is your team's taste in tickets. Leave the two conventions as they are, because the loop reads them back. |
| `domain.md` | Says where your glossary and your ADRs live, and how a skill reads them. The YAML block at its end holds `adr-folder`: the one folder every new ADR goes to, whatever context it is about, as a path from the repo root. | A skill that explores your code, sent there by the pointer in `CLAUDE.md`. The `architecture` review reads it first, and `/skillworks:to-tickets`, `tdd`, `codebase-design`, the `standards` review, the Deepening check, the drift check and the Name check read it to find your glossary. The Deepening check reads the ADRs in `adr-folder` too. The preflight and the loop's scripts read `adr-folder` through one reader, and stop when it is missing or empty, as [when a step fails](the-loop/stops.md) says. | Where your domain docs live, for example one `CONTEXT.md` or a `CONTEXT-MAP.md` with one glossary per context. `adr-folder`: the Seed sets it to `docs/adr`. The prose may name other folders a reader should read too, but only `adr-folder` decides where a new ADR goes. |
| `adr-format.md` | Holds the shape of an ADR: its template and its optional sections. Every new ADR is written in this shape. The Seed holds the Skillworks shape: a title and a short paragraph, with Status, Considered Options and Consequences only when they add value. | The grill, through `domain-modeling`, when it writes an ADR as a decision settles. The preflight stops while the file is missing. | The template and the optional sections. Change them so new ADRs look like the ADRs you already keep. When to offer an ADR, and how a new one is numbered, stay in the Plugin. |
| `review-standards.md` | What the `standards` review checks. It holds the smell baseline, the code smells the Plugin ships, which the review looks for even when your repo documents nothing. It holds your team's own checks, each a hard breach or a judgement call. It holds a "Do not report" list. | The `standards` review, and no other step. | The smells: add one your team cares about, or cut one it does not. A rule your repo writes down always beats a smell. Your checks: each says what to look for, whether it is a hard breach or a judgement call, and the paths it covers when it covers fewer than all. "Do not report": the paths and the kinds of finding the review skips. |
| `review-architecture.md` | What the `architecture` review checks. It holds the arrangement baseline, the failures of placement and direction and their weighting, which the review looks for even when your repo documents nothing. It holds your team's own checks, each a hard breach or a judgement call. It holds a "Do not report" list. | The `architecture` review, and no other step. | The failures and their weighting. A rule your repo writes down always beats a failure. Your checks: each says what to look for, whether it is a hard breach or a judgement call, and the paths it covers when it covers fewer than all. The review skips a small change inside one module, but never one that a check of yours covers, so a check with no paths makes it review every change. "Do not report": the paths and the kinds of finding the review skips. |
| `review-spec.md` | What the `spec` review checks, beyond whether the change is the one the ticket asked for. It holds no baseline, because that check lives in the review itself. It holds your team's own checks, each a hard breach or a judgement call. It holds a "Do not report" list. | The `spec` review, and no other step. | Your checks: each says what to look for, whether it is a hard breach or a judgement call, and the paths it covers when it covers fewer than all. "Do not report": the paths and the kinds of finding the review skips. The Seed holds no check, so the review checks only the ticket until you add one. |
| `placement-checks.md` | Names the commands that prove placement, each with its folder and anything to run first. It also maps each check back to the rule it runs. | The `architecture` review. It runs these commands and nothing else. | The commands. The Seed names none, so the review can only judge placement by reading until you add them. |
| `suite.json` | The Suite: the checks that decide green for your repo. | The `suite` step, the Suite again after a rebase, the full run, and `skillworks-suite` when you run it yourself. A Session in the loop runs only Trials, and never `skillworks-suite` over the whole Suite. | Every check, its `ready` command, its `ignores`, its `image`, and `runs`. [The Suite](suite.md) has the whole file. The Seed names no check, so the loop stops until you add one. A check can name a Dockerfile you keep in `docs/skillworks/` as its `image`. |
| `loop.json` | The loop's settings. `tracker` names where your specs and tickets live: `github` for GitHub Issues, or `files` for files in `.specs/` in the Sidecar. `target-branch` names the branch the loop Lands on, or says `pr` to review each spec as one pull request. | Setup, which asks for all three and writes them. The preflight and the loop's scripts, through one reader. The skills that read or write a spec or a ticket, to find the Tracker. The grill, `/skillworks:to-spec`, `implement` and the drift check, to find the branch they push to or judge. | `tracker`: `github` or `files`. The Seed sets it to `github`, and setup asks. `target-branch`: a branch name, such as `main` or `master`, or `pr`. The Seed sets it to your remote's default branch. `co-authored-by`: `show` or `hide`. The Seed sets it to `hide`, and setup asks. `session-trailer`: `show` or `hide`. With `hide`, no commit the Plugin makes carries a `Skillworks-Session` trailer. The Seed sets it to `show`, and a `loop.json` without it means `show`. `msbuild-helpers`: `close` or `keep`. With `close`, every build the Suite or a loop Session starts closes its MSBuild helpers when it ends, so their memory comes back. With `keep`, they stay open and builds are faster. The Seed sets it to `close`, and a `loop.json` without it means `close`. `compiler-server`: `close` or `keep`, the same choice for the Compiler server. The Seed sets it to `keep`, and a `loop.json` without it means `keep`. [The Suite](suite.md#build-helpers-memory-or-speed) says when to change each one. [The loop](the-loop/tracker.md) says how to choose each one. |
| `surfaces.md` | Lists your Surfaces: the places a change can have to reach besides the code that does the work, such as the README or the user docs. [The Surfaces file](#the-surfaces-file) has an example. | The grill, which asks about each Surface a change touches. `/skillworks:to-spec`, which writes each answer into the spec's Surfaces section. The `spec` review and the drift check, which find each Surface the spec names and check it is in step. The Name check does not read it: it reads the diff and the glossary alone. | Every Surface. Add your own, and delete one your repo does not have. |
| `deepening-check.md` | What the Deepening check counts as a Strong deepening opportunity, beside the deletion test and the ADRs. It holds your team's own checks, and a "Do not report" list. The YAML block at its end holds `limit`: the most deepening tickets the loop files for one spec. | The Deepening check, and no other step. The preflight stops while the file is missing. | What counts as Strong. Your checks: each says what to look for, whether a candidate it finds may be Strong, and the paths it covers when it covers fewer than all. "Do not report": the paths and the kinds of candidate the check skips. `limit`: the Seed sets it to `3`, and `0` turns the Deepening check off. |
| `simplify-check.md` | What the Simplify check looks for: its baseline of four angles, reuse, simplification, efficiency and altitude. It holds your team's own checks, and a "Do not report" list. The YAML block at its end holds `enabled`: whether the loop runs the Simplify check. | The Simplify check, and no other step. The preflight stops while the file is missing. | The angles: add to one, or cut what your team does not want found. Your checks: each says what to look for, which angle it belongs to, and the paths it covers when it covers fewer than all. "Do not report": the paths and the kinds of finding the check skips. `enabled`: the Seed sets it to `true`, and `false` turns the Simplify check off. |
| `reuse.md` | The index of your [Reuse map](reuse-map.md): your team's own list of its Reusables, the code it wants used again. It says how to read the map, names each area with its file in `docs/skillworks/reuse/`, and lists the parts to leave out. The YAML block at its end holds `filled`: whether the map has been filled. | `/skillworks:update-reuse-map`, which fills it from the code. The grill, through a helper agent, when the design is about to make a new Reusable. The Cut, which writes into each ticket the Reusables it uses. The build, for a need its ticket does not cover. The build also changes it, when the Steering sits in the repo and the ticket makes, moves, renames or removes a Reusable. Under Sidecar Steering the start of a run and the grill's check write the waiting changes that are ready. The `spec` review, when a build left a Reusable out, and to check each change the build owes the map. The preflight stops while the file is missing. | The areas, their files and their rows, and the "Leave out" list. Any text outside a table. `filled`: the Seed sets it to `false`, and `true` says the code has been searched. |

A hard breach is always fixed and never left. That holds for a check in a review file marked hard,
and for a breach of a rule marked hard. A judgement call may be left, with the reason in the
review's report and in the ticket's Closing note.

A check that should also shape the build goes in a rule in `docs/skillworks/rules/`, and not in a review
file. A rule with no `paths:` loads into every Session, and a [Path rule](#path-rules) loads when the build
touches a file it names, so the build reads it too. A review file is read only by its review.

## The Surfaces file

A change often has to reach more than its code. A new setting needs a line in the user docs. A new
command needs a line in the README. The grill asks about these places, so nobody leaves one behind
without deciding it. `docs/skillworks/surfaces.md` names them. The grill asks once the design is settled,
one Surface at a time, and skips a Surface the change does not touch. The spec carries each answer in
its Surfaces section. Each ticket carries the Surfaces its change touches. The `spec` review and the
drift check each check that those Surfaces are in step.

Each `##` section is one Surface, with three parts:

- **Where it lives:** the file or folder that holds it.
- **The question:** the one question the grill asks about it.
- **What to capture:** what the answer has to hold, so the builder can bring the Surface into step.

The Seed holds two Surfaces, the README and the user docs. Delete one your repo does not have. Add a
section for each other place your team keeps in step. A team that keeps a sample app might add:

```markdown
## The sample app

- **Where it lives:** `samples/`
- **The question:** Does a visitor who clones the repo need to see this change used in the sample
  app?
- **What to capture:** Which sample project changes, and what it shows once the change Lands: a new
  example, or a change to one already there.
```

A file with no Surface in it costs nothing: the grill skips the step.

The README Surface is the one Surface the loop treats in a special way, because each ticket that adds
a sentence to a README makes it longer for every newcomer. The loop changes the README only as the
spec's README item says. The item's limit is the Surface's "What to capture", which your team owns.
The Seed's default is a changed line and one new setup or run step. The heading must stay
`## The README`, so that the loop can find it. A repo with no README Surface gets no README rules, and
the loop treats its README as any other file.

## The Steering outside `docs/skillworks/`

These files stay where a tool or a design places them.

| File | What it does | What reads it | What your team can change |
|---|---|---|---|
| `CLAUDE.md` | Loads into every Session. Setup adds an `## Agent skills` block that points at the tracker docs and the domain docs, and imports each rule with no `paths:`. | Claude Code, at the start of every Session. | Anything outside the block. Inside the block, your edits are kept: a rerun of setup merges them with the newer block. Keep one import for each rule with no `paths:`, and none for a [Path rule](#path-rules). |
| `.claude/settings.json` | Holds the Plugin's Marketplace, the allowlist the loop needs to run with nobody watching, the read rule `Read(~/.claude/plugins/**)`, so a skill can read its own files, `"autoMemoryEnabled": false`, and the prompt cache keys `promptCacheTtl` and `subagentPromptCacheTtl`, each `"1h"`, so each ticket reads its prompt from a warm cache. Four keys turn off features Skillworks never uses: `autoCompactEnabled` and `idleCompaction` are `false`, and `disableWorkflows` and `disableClaudeAiConnectors` are `true`. `permissions.deny` lists the tools Skillworks never calls, such as the plan mode tools, so they cost no context. | Claude Code, for every Session in the repo. | The allowlist: add each tool your Suite runs, such as a build or a test runner. A Session with nobody watching cannot ask you, so a missing entry is a Denial. Auto-memory, off by default: set `autoMemoryEnabled` to `true` and memory files on each machine steer the loop, so it runs differently from one machine to the next. The cache keys: a value your team sets is kept. Auto-compaction, idle compaction, workflows and the claude.ai connectors, off by default: to get a feature back, set its key to the other value. The deny list: to get a tool back, delete its deny line. |
| `CONTEXT.md`, or `CONTEXT-MAP.md` and one `CONTEXT.md` per context | Your glossary: the words your repo uses, and the words that lost under _Avoid_. | The grill writes it as words settle. The reviews and the drift check judge names by it. The Name check reads it beside the spec's commits, to find each name whose meaning moved and each concept two tickets named two ways. | All of it. It is your domain. |
| The folder `adr-folder` names, `docs/adr/` by default | Your decisions, one file each, with the options you turned down. | The grill writes an ADR as a decision settles. The `architecture` review reads the ADRs that touch the change. | All of it. Write a new ADR to change a decision, rather than editing an old one. |
| A linter's own rules file, such as `.dependency-cruiser.cjs` | The rules a linter enforces, in the place the linter looks. | The linter, when a Suite check or a placement check runs it. | All of it. A review skips what a linter already enforces. |

## Move the Plugin pin

Your repo's own Marketplace, `.claude-plugin/marketplace.json`, pins the Plugin to one commit of
Skillworks, the `sha` of its one plugin. Every member runs the Plugin at that commit. Under Sidecar
Steering the Marketplace sits in the Sidecar, and otherwise at the repo root.

A pin moves by one line. To move it, change the `sha` in the Marketplace to all 40 characters of the
commit that `git ls-remote https://github.com/MalcolmMcNeely/skillworks main` prints. To step back
from a bad Plugin, give an older commit instead, in full.

Then commit it with git, like every other Steering edit, and push it. Under Sidecar Steering, commit
it in the Sidecar and push it to the Steering repo.

A pull alone does not move a member's installed Plugin, and neither does a new Session. So after
each member pulls the new pin, they run this in their repo's main checkout, with the repo's
Marketplace name in place of `<name>`:

```bash
claude plugin update skillworks@<name> --scope <project or local>
```

The scope is `project`, or `local` under Sidecar Steering. Then they quit and restart Claude Code,
because a running Session keeps the skills it loaded when it started.

Until a member runs the update, `spec-loop` stops on their machine before its first ticket, and so
does `skillworks-preflight`. Each names the commit they have installed and the commit the Marketplace
pins, and prints the update command with their scope filled in.

## What is fixed

Some opinions are how Skillworks works. They are Machinery: the same in every repo, run from the
Plugin, and no team edits them. There is no file for them, so do not look for one.

- The three review axes: Standards, Spec and Architecture. Each review must cite a line or drop the
  finding.
- The test-first method in `tdd`: red before green, vertical slices, tests at seams, and the
  anti-patterns. Your taste in tests is not fixed. It is the testing rule, `testing.md`.
- The deep-module view in `codebase-design`. Where it and your testing rule differ on what to fake or
  mock, your testing rule wins.
- The plain writing in `unslop`, and the output style the Plugin forces on every Session.
- The rules for writing a document an agent reads, in `skillsmith`. Claude loads it when it edits a
  skill, a `CLAUDE.md` or a rule file.
- The trailers on every commit: the Session trailer as `session-trailer` in `docs/skillworks/loop.json`
  says, the `Ticket` trailer in the loop, and the credit line for Claude as `co-authored-by` says.
- The three trailer rules the hook writes into `.git/config`:
  `trailer.Skillworks-Session.ifExists=addIfDifferent`,
  `trailer.Co-Authored-By.ifExists=addIfDifferent` and `trailer.Ticket.ifExists=replace`. The hook
  writes the Plugin's value over one your team set.
- The skills, the scripts they drive and the hooks: the steps of the loop, their order, the Nudge, the
  Keep, the Turn, and the round a red Suite goes.

A fix to any of these reaches every repo with the next Plugin update. Your Steering stays as your team
left it.
