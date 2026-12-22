#
# The spec loop's plan and its steps, read against a throwaway repository.

import ast
import io
import json
import os
import re
import shutil
import socket
import sys
import threading
import uuid
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

import land_ticket
import seed_steering
import spec_loop
import ticket_worktree
from clock.held_clock import HeldClock
from conftest import (CLOSING, ROOT, SAYS_BUILD_HELPERS, SCRIPTS, Ran, RecordingRunner, Repo, check, git,
                      given_the_sidecars_rules_load, given_the_team_plugin, given_the_team_plugin_installed, launch,
                      no_wait, project_suite, write_approval, write_loop, write_steering, write_suite)
from output.streams import speaking_any_character
from runner import Subprocess
from session.start import read_rule
from suite import Suite

SPEC = "158"

ONE_OPEN_TICKET = (("168", "open", "TICKET: The dry run prints the plan"),)
ONE_CLOSED_TICKET = (("161", "closed", "TICKET: Already done"),)

# What each axis says when a case has not given it words of its own.
AXIS_REPORTS = {
    "review-standards": "## Standards. Nothing found.",
    "review-spec": "## Spec. Nothing found.",
    "review-architecture": "## Architecture. Nothing found.",
}


class Driver:
    def __init__(self, repo, runner):
        self.repo = repo
        self.runner = runner
        # Recorded rather than waited out, so the claim can be read without spending its seconds.
        self.waits = []
        self.clock = HeldClock()
        # Swapped mid-run by a case, so a write of the Position can fail on purpose.
        self.replace = os.replace

    def replaced(self, source, target):
        self.replace(source, target)

    def run(self, *args):
        out, err = io.StringIO(), io.StringIO()
        status = spec_loop.main(
            [str(a) for a in args], self.runner, out, err, self.waits.append, self.clock,
            self.replaced)
        return Ran(status, out.getvalue(), err.getvalue())

    def records(self):
        return self.repo.work / ".spec-loop" / SPEC

    def log(self):
        return (self.records() / "loop.log").read_text(encoding="utf-8")


@pytest.fixture
def loop(repo, runner, monkeypatch):
    return driver_in(repo, runner, monkeypatch)


@pytest.fixture
def master(tmp_path, runner, monkeypatch):
    return driver_in(Repo(tmp_path, target="master"), runner, monkeypatch)


SPEC_BRANCH = "spec/target-branch"

COUNTED = ("## Problem Statement\n\nWords.\n\n"
           "## User Stories\n\n1. As a team member, I want a plan.\n2. As a team member, I want a run.\n\n"
           "## Implementation Decisions\n\n1. The driver plans.\n\n"
           "## Surfaces\n\n- **The user docs** (`docs/usage/`): the plan is described.\n")

NAMES_ITS_BRANCH = COUNTED + "\n## Branch\n\n`{}`\n".format(SPEC_BRANCH)

# The Seed's Surfaces hold the README, so the drift check judges it on every spec.
ALL_DONE = {"S1": "Done", "S2": "Done", "D1": "Done", "The user docs": "In step",
            "The README": "In step"}


def drift_report(*extra, unrequested=(), **given):
    judged = dict(ALL_DONE, **{name.replace("_", " "): said for name, said in given.items()})
    said = "## Drift report\n\n### Verdicts\n\n"
    said += "".join("- {}: {}\n".format(name, verdict) for name, verdict in judged.items()
                    if verdict is not None)
    said += "".join("- {}\n".format(line) for line in extra)
    said += "\nThe prose.\n"
    if unrequested:
        said += "\n### Unrequested\n\n" + "".join("- {}\n".format(line) for line in unrequested)
    return said


NAME_CHECK = "/skillworks:spec-name-check"

DEEPENING_CHECK = "/skillworks:spec-deepening-check"

SIMPLIFY_CHECK = "/skillworks:spec-simplify-check"

JUDGES = (DEEPENING_CHECK, SIMPLIFY_CHECK, "/skillworks:spec-drift-check", NAME_CHECK)


def name_report(*renames):
    return "## Name report\n\n### Renames\n\n" + "".join(
        "- {}\n".format(line) for line in renames or ("None",))


NO_RENAMES = name_report()


def deepening_report(*strong):
    return ("## Deepening report\n\n### Strong\n\n"
            + "".join("- {}\n".format(line) for line in strong or ("None",))
            + "\n### Worth exploring\n\nThe cache is shallow.\n")


NO_STRONG = deepening_report()


def simplify_report(*findings):
    return "## Simplify report\n\n### Findings\n\n" + "".join(
        "- {}\n".format(line) for line in findings or ("None",))


NO_FINDINGS = simplify_report()


# The checkout sits on the spec's branch, so what a case commits there reaches it and not main.
@pytest.fixture
def pr_mode(tmp_path, runner, monkeypatch):
    repo = Repo(tmp_path)
    git(repo.work, "checkout", "--quiet", "-b", SPEC_BRANCH)
    git(repo.work, "push", "--quiet", "origin", SPEC_BRANCH)
    repo.target = SPEC_BRANCH
    driven = driver_in(repo, runner, monkeypatch)
    write_loop(repo.work, "pr")
    return driven


def driver_in(repo, runner, monkeypatch):
    # The loop puts its log where it is run, so it is run in the throwaway repository.
    monkeypatch.chdir(repo.work)
    # A session is looked for under this case's own folder, so no real one can answer a check here.
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", (repo.root / "claude").as_posix())
    # A suite run from inside a Session inherits both, so a case names the Parent it means or none.
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv("OTEL_RESOURCE_ATTRIBUTES", raising=False)
    # A loop started from a bypass run inherits its mode, so a case sets the one it means.
    monkeypatch.delenv("SPEC_LOOP_PERMISSION_MODE", raising=False)
    # The Seed's map is not filled, and a run says so, so only a case about the map reads that line.
    write_reuse_map(repo.work)
    # A repo with no source file draws a warning about the Path rule setup ships.
    repo.write_commit(repo.work, "base.py", "base = 1", "Source")
    git(repo.work, "push", "--quiet", "origin", repo.target)
    write_loop(repo.work, repo.target)
    write_steering(repo.work)
    return Driver(repo, runner)


# A reason on stderr and what the loop said on stdout are one report, and a case reads it whole.
def said(ran):
    return ran.out + ran.err


class Tracker:
    # Every answer the loop asks for and no others, so an unplanned call fails rather than guesses.
    def __init__(self, runner, tickets):
        self.runner = runner
        self.tickets = tickets
        self.closed = set()
        self.body = NAMES_ITS_BRANCH
        self.spec_close = Ran(0, "", "")
        # A drift check that found everything done, so only a case about the count reads a stop.
        self.drift_report = drift_report()
        # A Name check that found no rename, so only a case about the names reads a stop.
        self.name_report = NO_RENAMES
        # A Deepening check that found nothing Strong, so only a case about deepening files a ticket.
        self.deepening_report = NO_STRONG
        # A Simplify check that found nothing, so only a case about cleanups files a ticket.
        self.simplify_report = NO_FINDINGS
        # What an earlier run's judges posted, so a case about a rerun sees what it left behind.
        self.posted_before = []
        self.filed = []
        self.notes = []
        runner.stub("gh", does=self.answer)

    def numbers(self, only_open=False):
        return "".join(row[0] + "\n" for row in self.tickets
                       if not only_open or (row[1] == "open" and row[0] not in self.closed))

    def answer(self):
        asked = " ".join(self.runner.calls[-1][1:])
        if asked == "auth status":
            return Ran(0, "", "")
        if asked == "repo view --json nameWithOwner --jq .nameWithOwner":
            return Ran(0, "owner/repo\n", "")
        if asked == "api user --jq .login":
            return Ran(0, "me\n", "")
        if asked.startswith("issue edit"):
            return Ran(0, "", "")
        if asked.startswith("issue reopen "):
            self.closed.discard(asked.split(" ")[2])
            return Ran(0, "", "")
        if asked.startswith("issue create"):
            return self.file(self.runner.calls[-1])
        if asked.endswith("--jq .id"):
            return Ran(0, "9" + asked.split(" ")[1].rsplit("/", 1)[-1] + "\n", "")
        if asked.startswith("api --method POST repos/owner/repo/issues/{}/sub_issues".format(SPEC)):
            return Ran(0, "", "")
        # Every issue the loop filed was linked as it was filed, so none is left without a spec.
        if asked.startswith("api --paginate repos/owner/repo/issues?labels=ready-for-agent"):
            return Ran(0, "", "")
        if "blocked_by" in asked:
            return Ran(0, "0\n", "")
        if "assignees" in asked:
            return Ran(0, "\n", "")
        if "sub_issues" in asked:
            if ".[].number" in asked:
                return Ran(0, self.numbers(), "")
            if 'select(.state=="open")' in asked:
                return Ran(0, self.numbers(only_open=True), "")
            return Ran(0, "".join("\t".join(row) + "\n" for row in self.tickets), "")
        if asked.endswith("--jq .state"):
            number = asked.split(" ")[1].rsplit("/", 1)[-1]
            return Ran(0, "closed\n" if number in self.closed else "open\n", "")
        if asked.endswith("--jq .title"):
            number = asked.split(" ")[1].rsplit("/", 1)[-1]
            titled = [row[2] for row in self.tickets if row[0] == number]
            return Ran(0, (titled[0] if titled else "SPEC: A spec to plan") + "\n", "")
        if asked == "api repos/owner/repo/issues/{} --jq .body".format(SPEC):
            return Ran(0, self.body, "")
        if asked.startswith("issue close {} ".format(SPEC)):
            return self.spec_close
        if asked == "issue view {} --json comments --jq .comments[-1].body".format(SPEC):
            return Ran(0, self.newest_comment(), "")
        if asked == "issue view {} --json comments --jq [.comments[].body]".format(SPEC):
            return Ran(0, json.dumps(self.posted_before + self.posted()), "")
        # The body file is gone once gh returns, so it is read while the call is made.
        if asked.startswith("issue comment {} --body-file ".format(SPEC)):
            self.notes.append(Path(self.runner.calls[-1][-1]).read_text(encoding="utf-8"))
            return Ran(0, "https://github.com/owner/repo/issues/{}#issuecomment-1\n".format(SPEC), "")
        return Ran(1, "", "the tracker has no answer for: " + asked + "\n")

    # Each judge posts its report as it runs, so the newest comment is the last judge's.
    def newest_comment(self):
        posted = self.posted()
        return posted[-1] if posted else self.drift_report

    def posted(self):
        reports = {NAME_CHECK: self.name_report, DEEPENING_CHECK: self.deepening_report,
                   SIMPLIFY_CHECK: self.simplify_report}
        return [reports.get(call[-1].split()[0], self.drift_report) for call in self.runner.calls
                if call[0] == "claude" and call[-1].startswith(JUDGES)]

    # Numbered after the last ticket, and open, so the loop's next read of the spec finds it.
    def file(self, called):
        number = str(max(int(row[0]) for row in self.tickets) + 1)
        self.filed.append((called[called.index("--title") + 1], called[called.index("--body") + 1]))
        self.tickets = self.tickets + ((number, "open", self.filed[-1][0]),)
        return Ran(0, "https://github.com/owner/repo/issues/{}\n".format(number), "")


def given_the_tracker_holds(loop, tickets):
    # Enough of a claude for the preflight to find one, and none of a session.
    loop.runner.stub("claude")
    return Tracker(loop.runner, tickets)


class Sessions:
    # A session that answers the way a real one would, and starts no model.
    def __init__(self, repo, runner):
        self.repo = repo
        self.runner = runner
        self.count = 0
        self.says = {}
        self.refuses = set()
        self.removes = {}
        self.writes = {}
        self.stages = set()
        self.bare = set()
        self.denials = {}
        self.models = {}
        self.garbles = set()
        self.errors = set()
        self.then = {}
        self.nudged = {}
        self.writes_when_nudged = {}
        self.when_nudged = {}
        self.forks = set()
        self.builds = True
        self.record_at_start = []
        self.steps = {}
        self.loaded = {}
        self.folder = repo.root / "claude" / "projects" / "one"
        self.folder.mkdir(parents=True, exist_ok=True)
        runner.stub("claude", does=self.answer)

    def answer(self):
        called = self.runner.calls[-1]
        if not called[-1].startswith("/"):
            return self.answer_nudge(called)
        asked = called[-1]
        command = asked.split()[0]
        args = asked[len(command):]
        args = args[1:] if args.startswith(" ") else args
        step = command[1:].removeprefix("skillworks:")

        if step in self.refuses:
            return Ran(1, "", "the {} session was turned down\n".format(step))
        if step in self.removes:
            Path(self.removes[step]).unlink(missing_ok=True)
        if step in self.writes:
            name, text = self.writes[step]
            (Path(self.runner.where) / name).write_text(text, encoding="utf-8", newline="\n")
        if step in self.stages:
            git(self.runner.where, "add", "-N", ".")

        self.record_at_start.append(sessions_recorded(self.runner.where))

        # A real claude answers with the id it was handed, and makes one up only when handed none.
        self.count += 1
        called = self.runner.calls[-1]
        if "--session-id" in called:
            session = called[called.index("--session-id") + 1]
        elif "--resume" in called and step not in self.forks:
            session = called[called.index("--resume") + 1]
        else:
            session = "session-{}".format(self.count)
        self.steps[session] = step
        self.loaded[session] = asked
        self.record(session, "/" + step if step in self.bare else command, args)

        # The step that builds leaves the worktree changed, which is what its check reads.
        if "--stop-after-tests" in asked and self.builds:
            (Path(self.runner.where) / "built.txt").write_text(
                "built\n", encoding="utf-8", newline="\n")

        # Matched on the command asked, so a case can pick out one of the three implement steps.
        for mark, does in self.then.items():
            if mark in asked:
                does()

        if step in self.garbles:
            return Ran(0, "the session ended before it wrote a result\n", "")

        return self.answered(step, session, self.said_by(step))

    # A resume keeps the Session's history, so the command it first loaded is still in its file.
    def answer_nudge(self, called):
        session = called[called.index("--resume") + 1]
        step = self.steps[session]
        with (self.folder / (session + ".jsonl")).open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps({"type": "user", "message": {"content": called[-1]}}) + "\n")
        if step in self.writes_when_nudged:
            name, text = self.writes_when_nudged[step]
            (Path(self.runner.where) / name).write_text(text, encoding="utf-8", newline="\n")
        for mark, does in self.when_nudged.items():
            if mark in self.loaded[session]:
                does()
        waiting = self.nudged.get(step, [])
        said = waiting.pop(0) if waiting else self.said_by(step)
        return self.answered(step, session, said)

    def said_by(self, step):
        return self.says.get(step, AXIS_REPORTS.get(step, "did the " + step))

    def answered(self, step, session, said):
        answered = {"is_error": step in self.errors, "session_id": session, "result": said}
        if step in self.denials:
            answered["permission_denials"] = self.denials[step]
        if step in self.models:
            answered["modelUsage"] = {model: {"inputTokens": 1} for model in self.models[step]}
        return Ran(0, json.dumps(answered) + "\n", "")

    def record(self, session, command, args):
        entry = {"type": "user", "message": {"content":
                 "<command-name>{}</command-name><command-args>{}</command-args>".format(
                     command, args)}}
        (self.folder / (session + ".jsonl")).write_text(
            json.dumps(entry) + "\n", encoding="utf-8", newline="\n")


# A worktree is cut from the remote, so the Suite file has to reach it first.
def given_a_suite_on_the_target(loop, *checks, runs=None, prebuilds=None):
    write_suite(loop.repo.work, *checks, runs=runs, prebuilds=prebuilds)
    git(loop.repo.work, "add", "-A")
    git(loop.repo.work, "commit", "--quiet", "-m", "A Suite")
    git(loop.repo.work, "push", "--quiet", "origin", loop.repo.target)


def given_a_suite_that_passes(loop, runs=None):
    given_a_suite_on_the_target(loop, project_suite()[0], runs=runs)
    loop.runner.stub("docker")
    loop.runner.stub("dotnet", says="the solution passed")


# The driver runs the suite itself, so a case about the steps needs one it can run.
def given_sessions_that_report(loop, runs=None):
    given_a_suite_that_passes(loop, runs)
    return Sessions(loop.repo, loop.runner)


def given_three_axes_with_something_to_say(sessions):
    sessions.says["review-standards"] = "## Standards. The name box says nothing."
    sessions.says["review-spec"] = "## Spec. The third criterion is unmet."
    sessions.says["review-architecture"] = "## Architecture. The arrow points the wrong way."


def given_an_axis_that_writes(sessions, axis, name, text):
    sessions.writes["review-" + axis] = (name, text)


# What every axis is told to run first, and nothing else.
def given_an_axis_that_only_stages(sessions, axis):
    sessions.stages.add("review-" + axis)


# The step's own check reads the report as well, so only the axis after it can take it away.
def given_a_report_lost_after_the_last_axis(loop, sessions, axis):
    sessions.removes["review-architecture"] = loop.records() / "ticket-168-{}.json".format(axis)


# --- reading what the loop did ----------------------------------------------

def sessions_record(tree):
    folder = git(tree, "rev-parse", "--absolute-git-dir").strip()
    return Path(folder) / ticket_worktree.SESSIONS_RECORD


def sessions_recorded(tree):
    held = sessions_record(tree)
    return held.read_text(encoding="utf-8").split() if held.is_file() else []


def session_calls(runner):
    return [call for call in runner.calls if call[0] == "claude"]


# A Nudge asks in words and a step asks for a command, so the slash tells the two apart.
def step_calls(runner):
    return [call for call in session_calls(runner) if call[-1].startswith("/")]


def call_asking(runner, mark):
    for call in session_calls(runner):
        if call[-1].startswith(mark):
            return call
    return None


def prompt_asking(runner, mark):
    call = call_asking(runner, mark)
    return "" if call is None else call[-1]


# The circuit runs a step a second time, so a case reads them all and picks the one it means.
def prompts_asking(runner, mark):
    return [call[-1] for call in session_calls(runner) if call[-1].startswith(mark)]


# The command is the prompt's first line, and the words every Session is told follow it.
def commands_asking(runner, mark):
    return [prompt.split("\n")[0] for prompt in prompts_asking(runner, mark)]


STAMP = r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2} "


def unstamped(line):
    return re.sub("^" + STAMP, "", line)


def edit_of(loop, axis):
    for line in loop.log().split("\n"):
        words = unstamped(line).split()
        if len(words) > 3 and words[0] == "EDIT" and words[2] == axis:
            return " ".join(words[3:])
    return ""


def call_at(runner, mark):
    for at, call in enumerate(runner.calls):
        if mark in " ".join(call):
            return at
    return -1


def every_call_at(runner, mark):
    return [at for at, call in enumerate(runner.calls) if mark in " ".join(call)]


def implement_flags(runner):
    return [call[-1].split()[2] for call in session_calls(runner)
            if call[-1].startswith("/skillworks:implement 168 ")]


# --- reading the plan -------------------------------------------------------

# The plan indents every line it gives a step, and these two name where a ticket is built.
WHERE_IT_IS_BUILT = ("worktree", "branch")


def indented(ran):
    return [line for line in ran.out.split("\n") if line.startswith("      ") and line.strip()]


# The driver's steps print before the landing's, so a name both lists hold reads as the driver's.
def plan_calls(ran):
    return [line.strip() for line in indented(ran)
            if not line.strip().startswith(("checks: ", "nudges: "))
            and line.split()[0] not in WHERE_IT_IS_BUILT]


# The Nudges sit on the line under a step's checks, and only a step that can be Nudged has one.
def planned_nudges(ran, step):
    lines = indented(ran)
    for at, line in enumerate(lines[:-2]):
        if line.split()[0] == step:
            under = lines[at + 2].strip()
            return under[len("nudges: "):] if under.startswith("nudges: ") else ""
    return ""


# The step names in the order the plan prints them, so a case reads the order and not just the set.
def planned_steps(ran):
    return [line.split()[0] for line in plan_calls(ran)]


def planned_call(ran, step):
    for line in plan_calls(ran):
        if line.split()[0] == step:
            return line
    return ""


# The checks sit on the line under the call they belong to, so a case reads the pair.
def planned_checks(ran, step):
    lines = indented(ran)
    for at, line in enumerate(lines[:-1]):
        if line.split()[0] == step:
            under = lines[at + 1].strip()
            return under[len("checks: "):] if under.startswith("checks: ") else under
    return ""


# --- the dry run ------------------------------------------------------------

def test_the_dry_run_names_the_spec_and_its_tickets_by_issue_number(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET + ONE_CLOSED_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert "DRY   spec #158: " in ran.out
    assert "#168 [open]" in ran.out
    assert "DRY   the next ticket is #168" in ran.out


def test_a_rule_with_no_import_stops_the_dry_run_naming_the_rule_and_the_line_to_add(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    claude = loop.repo.work / "CLAUDE.md"
    imports = claude.read_text(encoding="utf-8").replace("@docs/skillworks/rules/words.md\n", "")
    claude.write_text(imports, encoding="utf-8", newline="\n")

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert ("ABORT docs/skillworks/rules/words.md has no import in CLAUDE.md, so it does not load into a session. "
            "Add this line to CLAUDE.md: @docs/skillworks/rules/words.md") in said(ran)


def given_a_rule(loop, name, paths):
    (loop.repo.work / "docs" / "skillworks" / "rules" / name).write_text(
        "---\npaths: {}\n---\n\n# A rule\n".format(paths), encoding="utf-8", newline="\n")


def rule_warnings(ran):
    return [unstamped(line) for line in ran.out.splitlines() if "WARN  docs/skillworks/rules/" in line]


def test_a_run_whose_rules_are_all_right_warns_of_none(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_rule(loop, "api.md", "base.txt")

    ran = loop.run(SPEC, "--dry-run")

    assert (ran.status, rule_warnings(ran)) == (0, []), said(ran)


def test_a_rule_with_broken_frontmatter_and_no_import_stops_the_dry_run(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_rule(loop, "api.md", '"base.txt')

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert "ABORT docs/skillworks/rules/api.md has no import in CLAUDE.md" in said(ran)


def test_a_run_warns_of_each_wrong_path_rule_before_its_first_ticket_and_goes_on(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    given_a_rule(loop, "api.md", "src/**/*.cs")
    given_a_rule(loop, "words.md", "base.txt")

    ran = loop.run(SPEC)

    assert rule_warnings(ran) == [
        "WARN  docs/skillworks/rules/api.md matches no file that git tracks in the repo, so no file there loads it. "
        "Change its paths:, which now says: src/**/*.cs",
        "WARN  docs/skillworks/rules/words.md has both paths: and an import, so it loads at the start of every "
        "session. Delete either its import line or its paths:.",
    ], said(ran)
    assert ran.out.index("words.md has both") < ran.out.index("#168")


def test_a_run_warns_of_a_path_rule_too_big_to_send_before_its_first_ticket_and_goes_on(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    given_a_rule(loop, "api.md", "base.txt")
    rule = loop.repo.work / "docs" / "skillworks" / "rules" / "api.md"
    rule.write_text(rule.read_text(encoding="utf-8").ljust(12000, "x"), encoding="utf-8", newline="\n")

    ran = loop.run(SPEC)

    warned = rule_warnings(ran)
    assert len(warned) == 1, said(ran)
    assert warned[0].startswith("WARN  docs/skillworks/rules/api.md is too big to send: it has 12000 characters, ")
    assert ran.out.index("too big to send") < ran.out.index("#168")


def test_a_machine_with_no_node_stops_the_run_before_any_ticket(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    runner.refuse("list-loads.mjs", "node: not found")

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert "ABORT node could not read the rules: node: not found" in said(ran)


@pytest.mark.parametrize("name", ["review-standards.md", "deepening-check.md", "simplify-check.md", "reuse.md"])
def test_a_missing_steering_file_stops_the_dry_run_naming_the_file_and_setup(loop, name):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    (loop.repo.work / "docs" / "skillworks" / name).unlink()

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert ("ABORT docs/skillworks/{} is missing, and setup seeds it. "
            "Run /skillworks:skillworks-setup to write it again.").format(name) in said(ran)
    assert "DRY" not in ran.out


def test_a_repo_with_no_adr_shape_file_stops_the_dry_run_as_missing_steering(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    (loop.repo.work / "docs" / "skillworks" / "adr-format.md").unlink()

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert ("ABORT docs/skillworks/adr-format.md is missing, and setup seeds it. "
            "Run /skillworks:skillworks-setup to write it again.") in said(ran)


def test_domain_docs_that_name_no_adr_folder_stop_the_dry_run_naming_setup(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    (loop.repo.work / "docs" / "skillworks" / "domain.md").write_text("# Domain Docs\n", encoding="utf-8",
                                                                   newline="\n")

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert "ABORT docs/skillworks/domain.md has no YAML block at its end, so it names no adr-folder." in said(ran)
    assert "/skillworks:skillworks-setup" in said(ran)
    assert "DRY" not in ran.out


def test_an_old_spec_value_stops_the_dry_run_and_says_to_write_pr(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    write_loop(loop.repo.work, "spec")

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert ('docs/skillworks/loop.json says "target-branch": "spec", and spec mode is now PR mode. To go on, '
            'write "target-branch": "pr" in docs/skillworks/loop.json.') in said(ran)
    assert "DRY" not in ran.out


def test_a_loop_file_in_both_the_repo_and_the_sidecar_stops_the_dry_run_naming_both(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    repo_copy = loop.repo.work / "docs" / "skillworks" / "loop.json"
    sidecar_copy = loop.repo.work.with_name(loop.repo.work.name + "-skillworks") / "docs" / "skillworks" / "loop.json"
    sidecar_copy.parent.mkdir(parents=True)
    sidecar_copy.write_text(repo_copy.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert ("ABORT both the repo and the Sidecar hold docs/skillworks/loop.json, so neither may win: {} and {}. "
            "Remove one of the two.").format(repo_copy.as_posix(), sidecar_copy.as_posix()) in said(ran)
    assert "DRY" not in ran.out


PINNED = "a" * 40

INSTALLED_ELSEWHERE = "b" * 40


def given_a_marketplace_pinning(repo, sha):
    marketplace = repo.work / ".claude-plugin" / "marketplace.json"
    marketplace.parent.mkdir(parents=True, exist_ok=True)
    marketplace.write_text(json.dumps({
        "name": "work-skillworks",
        "plugins": [{"name": "skillworks", "source": {
            "source": "git-subdir", "url": "https://github.com/MalcolmMcNeely/skillworks.git",
            "path": "plugins/skillworks", "sha": sha}}],
    }), encoding="utf-8", newline="\n")


def given_installed(loop, sha):
    loop.runner.reply("claude plugin list --json", json.dumps([{
        "id": "skillworks@work-skillworks", "scope": "project", "projectPath": loop.repo.work.as_posix(),
        "gitCommitSha": sha}]))


def given_settings_turning_on(repo, plugin):
    settings = repo.work / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"enabledPlugins": {plugin: True}}), encoding="utf-8", newline="\n")


def test_a_plugin_installed_at_another_commit_than_the_pin_stops_the_loop_with_the_update_command(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_marketplace_pinning(loop.repo, PINNED)
    given_installed(loop, INSTALLED_ELSEWHERE)

    ran = loop.run(SPEC, "--dry-run")

    assert (ran.status, "Run: claude plugin update skillworks@work-skillworks --scope project" in said(ran),
            "DRY" in ran.out) == (1, True, False), said(ran)


def test_a_plugin_installed_at_the_pinned_commit_lets_the_loop_start(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_marketplace_pinning(loop.repo, PINNED)
    given_installed(loop, PINNED)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)


def test_a_repo_on_the_old_layout_stops_the_loop_naming_setup(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_settings_turning_on(loop.repo, "skillworks@skillworks")

    ran = loop.run(SPEC, "--dry-run")

    assert (ran.status, "Run /skillworks:skillworks-setup again to move it over." in said(ran),
            "DRY" in ran.out) == (1, True, False), said(ran)


def test_a_repo_holding_every_seeded_file_passes_the_steering_check(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert "is missing, and setup seeds it" not in said(ran)


def test_a_seed_added_to_setup_s_list_is_checked_with_no_other_change(loop, monkeypatch):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    monkeypatch.setitem(seed_steering.PLACES, "new-seed.md", "docs/skillworks/new-seed.md")

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert "ABORT docs/skillworks/new-seed.md is missing, and setup seeds it." in said(ran)


def test_the_dry_run_prints_the_worktree_and_the_branch(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    assert loop.repo.tree(SPEC, "ticket-168").as_posix() in said(ran)
    assert "spec-loop/158/ticket-168" in said(ran)


def test_the_dry_run_prints_every_landing_step_with_its_checks(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    # Written out, so a renamed or reordered landing step fails here rather than moving both sides.
    for line in (
        "the worktree, its tree and the trailer on its commit",
        "checks: is-a-worktree tree-clean ticket-named",
        "git fetch origin (up to 5 attempts)",
        "checks: origin-has-target something-to-land",
        "git rebase origin/<target>, when the base has moved",
        "checks: commits-kept files-kept",
        "the build session, when the rebase conflicts",
        "checks: session-named no-refusal none-left-conflicting no-marker-staged "
        "rebase-carried-on",
        "the whole suite, when the base has moved",
        "checks: suite-can-run suite-green",
        "git push origin HEAD:<target>, again after each lost race",
        "checks: pushed\n",
        "gh issue comment naming the commits that reached <target>, when the rebase replaced them",
        "checks: commented\n",
    ):
        assert line in said(ran)


def test_the_dry_run_still_prints_the_sessions_it_would_start(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    for line in (
        "/skillworks:implement 168 --stop-after-tests",
        "/skillworks:implement 168 --fix",
        "/skillworks:comment-sweep",
        "/skillworks:implement 168 --finish",
        "checks: no-error command-loaded ticket-open tree-changed",
        "checks: no-error command-loaded new-commit ticket-trailer tree-clean ticket-closed",
    ):
        assert line in said(ran)


def test_the_dry_run_prints_all_eight_steps_in_order(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    for line in ("/skillworks:review-standards 168", "/skillworks:review-spec 168",
                 "/skillworks:review-architecture 168"):
        assert line in said(ran)
    assert planned_steps(ran)[1:9] == [
        "build", "standards", "spec", "architecture", "fix", "sweep", "suite", "finish"]


def test_the_dry_run_gives_the_suite_step_no_session(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    planned = planned_call(ran, "suite")
    assert "as the Suite file names it" in planned
    assert "claude -p" not in planned
    assert planned_checks(ran, "suite") == "suite-can-run suite-green"


def test_the_dry_run_gives_every_review_step_the_same_checks(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    for axis in ("standards", "spec", "architecture"):
        assert planned_checks(ran, axis) == "no-error command-loaded ticket-open axis-reported"


# Read off the plan rather than written out, so the two move together or this case fails.
def test_the_dry_run_gives_the_fix_step_the_checks_the_sweep_has(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    assert planned_checks(ran, "fix") == planned_checks(ran, "sweep")
    assert planned_checks(ran, "sweep") == "no-error command-loaded ticket-open"


def test_the_dry_run_resumes_the_build_session_for_the_fix_and_the_finish_alone(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    for step in ("build", "standards", "spec", "architecture", "sweep"):
        planned = planned_call(ran, step)
        assert planned != ""
        assert "--resume" not in planned
    for step in ("fix", "finish"):
        assert "--resume <build session>" in planned_call(ran, step)


def test_the_dry_run_gives_a_new_id_to_every_session_it_does_not_resume(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    for step in ("build", "standards", "spec", "architecture", "sweep"):
        assert "--session-id <new id>" in planned_call(ran, step)
    for step in ("fix", "finish"):
        assert "--session-id" not in planned_call(ran, step)


def test_the_dry_run_names_the_steps_that_can_be_nudged_and_no_others(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    for axis in ("standards", "spec", "architecture"):
        assert planned_nudges(ran, axis) == "up to 2, on axis-reported"
    assert planned_nudges(ran, "build") == "up to 2, on tree-changed"
    assert planned_nudges(ran, "finish") == "up to 2, on new-commit ticket-trailer tree-clean ticket-closed"
    for step in ("fix", "sweep", "suite"):
        assert planned_nudges(ran, step) == ""


def test_the_dry_run_names_the_nudges_of_the_cut(loop):
    given_the_tracker_holds(loop, ())

    ran = loop.run(SPEC, "--dry-run")

    assert planned_nudges(ran, "cut") == "up to 2, on tickets-filed"


def test_the_dry_run_names_the_nudges_of_the_checks(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert [planned_nudges(ran, step) for step in
            ("drift-check", "drift-re-check", "name-check", "name-re-check")] == [
        "up to 2, on report-recorded", "up to 2, on new-report-recorded",
        "up to 2, on report-recorded", "up to 2, on new-report-recorded"]


def test_the_dry_run_names_the_gap_round_between_the_drift_check_and_the_full_run(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert planned_steps(ran)[-7:-3] == ["drift-check", "gap-ticket", "drift-re-check", "name-check"]
    assert planned_steps(ran)[-1] == "full-run"
    assert planned_call(ran, "drift-check") == (
        'drift-check  claude -p "/skillworks:spec-drift-check 158 <base>" --session-id <new id>')
    assert "one ticket under the spec when the count finds a Gap" in planned_call(ran, "gap-ticket")
    assert planned_call(ran, "drift-re-check") == (
        'drift-re-check claude -p "/skillworks:spec-drift-check 158 <base> <the Gap items>" '
        '--session-id <new id>, once')
    assert planned_checks(ran, "drift-re-check") == "no Gap left, no Contradicts"
    assert "once and last" in planned_call(ran, "full-run")


def test_the_dry_run_names_the_name_check_after_the_gap_round(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert planned_call(ran, "name-check") == (
        'name-check   claude -p "/skillworks:spec-name-check 158 <base>" --session-id <new id>')
    assert planned_checks(ran, "name-check") == "a Name report recorded, a Renames list"


def test_the_dry_run_names_the_rename_steps_between_the_name_check_and_the_full_run(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert planned_steps(ran)[-4:] == ["name-check", "rename-ticket", "name-re-check", "full-run"]
    assert ("one ticket under the spec when the Name check finds a rename"
            in planned_call(ran, "rename-ticket"))
    assert planned_call(ran, "name-re-check") == (
        'name-re-check claude -p "/skillworks:spec-name-check 158 <base> <the rename ticket>" '
        '--session-id <new id>, once')
    assert planned_checks(ran, "name-re-check") == "a new Name report, a Verdicts list, every rename Done"


def test_a_closed_ticket_is_listed_and_given_no_plan(loop):
    given_the_tracker_holds(loop, (
        ("161", "closed", "TICKET: Already done"),
        ("168", "open", "TICKET: Still to do"),
    ))

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    assert "#161 [closed]" in said(ran)
    assert "ticket-161" not in said(ran)


def test_the_dry_run_starts_no_session_and_reaches_no_remote(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    base = git(loop.repo.origin, "rev-parse", "main").strip()

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    assert not runner.started("claude")
    assert git(loop.repo.origin, "rev-parse", "main").strip() == base
    assert not (loop.repo.work / ".claude" / "worktrees").exists()
    assert git(loop.repo.work, "for-each-ref", "--format=%(refname:short)",
               "refs/heads").strip() == "main"


def test_the_plan_is_written_to_the_log_as_well(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0
    assert "spec-loop/158/ticket-168" in loop.log()


# --- the spec's shape ---------------------------------------------------------

SKIPS_A_STORY = COUNTED.replace("2. As a team member, I want a run.", "3. As a team member, I want a run.")


def test_the_dry_run_says_what_the_spec_holds_to_be_counted(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert ("SHAPE spec #158 holds 2 stories, 1 decision and 1 Surface, so the drift check's "
            "Verdicts can be counted") in ran.out
    assert "SHAPE" in loop.log()


def test_the_dry_run_turns_down_a_spec_in_another_shape_and_names_the_fault(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    tracker.body = SKIPS_A_STORY

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert "ABORT spec #158 is not in the shape the loop counts" in said(ran)
    assert "## User Stories skips 2: it goes from 1 to 3" in said(ran)
    assert "spec-loop/158/ticket-168" not in said(ran)


def test_a_spec_in_another_shape_stops_the_run_before_any_ticket_is_claimed(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    tracker.body = COUNTED.replace("- **The user docs**", "- The user docs")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert ("a Surface item under ## Surfaces opens with no bold name: - The user docs "
            "(`docs/usage/`): the plan is described.") in loop.log()
    assert not runner.built("issue edit")
    assert not runner.started("claude")
    assert "START" not in loop.log()


def test_every_shape_fault_reaches_the_stop_line(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    tracker.body = SKIPS_A_STORY.replace("## Implementation Decisions", "## Decisions")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "## User Stories skips 2: it goes from 1 to 3" in loop.log()
    assert "the spec has no ## Implementation Decisions heading" in loop.log()


# --- the Baseline -------------------------------------------------------------

NOT_READY = "Docker does not answer."

NO_BASELINE = ("WARN  suite.json names no baseline, so the Baseline checks only that the machine "
               "is ready")


def baseline_tree(loop):
    return loop.repo.tree(SPEC, "baseline")


# The project Suite's readiness command is `docker info`, so a daemon that is down is a machine not ready.
def given_a_machine_that_is_not_ready(runner):
    runner.stub("docker", says="the daemon is not running", status=1)


# Ready for the Baseline and gone by the Suite step, as a container that stops during a long run.
def given_a_machine_that_stops_being_ready_after_the_baseline(loop, runner):
    def answer():
        if runner.where == baseline_tree(loop).as_posix():
            return Ran(0, "", "")
        return Ran(1, "the daemon is not running", "")
    runner.stub("docker", does=answer)


def readiness_calls_in(runner, tree):
    return [call for call in runner.made if call.args[0] == "docker" and call.where == tree.as_posix()]


def test_a_machine_that_is_not_ready_stops_the_run_before_the_cut_with_its_check_s_message(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)
    given_a_machine_that_is_not_ready(runner)

    ran = loop.run(SPEC)

    assert (ran.status, NOT_READY in said(ran), session_calls(runner)) == (1, True, [])


def test_a_ready_machine_goes_on_to_the_cut(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert call_asking(runner, CUT_TICKETS) is not None


def test_the_baseline_runs_each_readiness_command_in_a_worktree_of_its_own(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert readiness_calls_in(runner, baseline_tree(loop)) != []


def test_the_baseline_skips_a_readiness_command_whose_unless_path_the_target_branch_holds(loop, runner):
    given_the_tracker_holds(loop, ())
    given_a_suite_on_the_target(loop, check("dotnet", "test", "Skillworks.slnx", ready=["docker", "info"],
                                            message=NOT_READY, unless="docs/skillworks/suite.json"))
    loop.runner.stub("dotnet", says="the solution passed")
    Sessions(loop.repo, runner)
    given_a_machine_that_is_not_ready(runner)

    loop.run(SPEC)

    assert call_asking(runner, CUT_TICKETS) is not None


def test_a_suite_file_with_no_baseline_writes_a_warning_and_the_run_goes_on(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert (NO_BASELINE in loop.log(), call_asking(runner, CUT_TICKETS) is not None) == (True, True)


def test_the_baseline_runs_before_the_first_ticket_of_a_spec_that_already_has_tickets(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    given_a_machine_that_is_not_ready(runner)

    ran = loop.run(SPEC)

    assert (NOT_READY in said(ran), session_calls(runner)) == (True, [])


def test_the_baseline_runs_again_on_a_rerun(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = A_BLOCKED
    loop.run(SPEC)
    sessions_before = len(session_calls(runner))
    given_a_machine_that_is_not_ready(runner)

    ran = loop.run(SPEC)

    assert (NOT_READY in said(ran), len(session_calls(runner))) == (True, sessions_before)


def test_the_baseline_s_worktree_is_removed_after_a_green_baseline(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert (baseline_tree(loop).exists(), loop.repo.has_branch(SPEC, "baseline")) == (False, False)


def test_the_baseline_s_worktree_is_removed_after_a_red_baseline(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)
    given_a_machine_that_is_not_ready(runner)

    loop.run(SPEC)

    assert (baseline_tree(loop).exists(), loop.repo.has_branch(SPEC, "baseline")) == (False, False)


# The Suite step owns the stop for a Suite file it cannot run, so the Baseline does not take it.
def test_a_suite_file_the_baseline_cannot_read_writes_a_warning_and_the_run_goes_on(loop, runner):
    given_the_tracker_holds(loop, ())
    Sessions(loop.repo, runner)

    loop.run(SPEC)

    assert ("so the Baseline checked no readiness command" in loop.log(),
            call_asking(runner, CUT_TICKETS) is not None) == (True, True)


BASELINE_COMMAND = ["dotnet", "build", "Skillworks.slnx"]

BUILD_FAILED = "Build FAILED.\nerror CS0246: The type 'Clock' could not be found\n1 Error(s)\n"

BASELINE_DOCKERFILE = "docs/skillworks/tests.Dockerfile"


def given_a_suite_with_a_baseline(loop, image=None, red=False):
    baseline = {"command": BASELINE_COMMAND}
    if image is not None:
        baseline["image"] = image
        path = loop.repo.work / image
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("FROM scratch\n", encoding="utf-8", newline="\n")
    write_suite(loop.repo.work, project_suite()[0], baseline=baseline)
    git(loop.repo.work, "add", "-A")
    git(loop.repo.work, "commit", "--quiet", "-m", "A Suite with a baseline")
    git(loop.repo.work, "push", "--quiet", "origin", loop.repo.target)
    loop.runner.stub("docker", says="an-id\n")

    def answer():
        if loop.runner.calls[-1][:2] == ["dotnet", "build"]:
            return Ran(1 if red else 0, BUILD_FAILED if red else "Build succeeded.\n", "")
        return Ran(0, "the solution passed", "")
    loop.runner.stub("dotnet", does=answer)


def target_sha(loop):
    return git(loop.repo.work, "rev-parse", "origin/" + loop.repo.target).strip()


def kept_baseline(loop):
    return loop.records() / "baseline.out"


def test_a_red_baseline_stops_the_run_before_the_cut_and_no_session_runs(loop, runner):
    given_the_tracker_holds(loop, ())
    Sessions(loop.repo, runner)
    given_a_suite_with_a_baseline(loop, red=True)

    ran = loop.run(SPEC)

    assert (ran.status, session_calls(runner)) == (1, [])


def test_a_red_baseline_s_stop_line_names_the_branch_the_commit_the_command_and_the_kept_output(
        loop, runner):
    given_the_tracker_holds(loop, ())
    Sessions(loop.repo, runner)
    given_a_suite_with_a_baseline(loop, red=True)

    ran = loop.run(SPEC)

    assert ("ABORT the Target branch {0} at {1} fails its Baseline: dotnet build Skillworks.slnx. "
            "It is not the spec's to mend. Bring a fix onto {0}, then rerun. See {2}").format(
        loop.repo.target, target_sha(loop), kept_baseline(loop).as_posix()) in said(ran)


def test_a_red_baseline_s_whole_output_is_kept(loop, runner):
    given_the_tracker_holds(loop, ())
    Sessions(loop.repo, runner)
    given_a_suite_with_a_baseline(loop, red=True)

    loop.run(SPEC)

    assert BUILD_FAILED in kept_baseline(loop).read_text(encoding="utf-8")


def test_the_baseline_s_worktree_is_removed_after_a_red_baseline_command(loop, runner):
    given_the_tracker_holds(loop, ())
    Sessions(loop.repo, runner)
    given_a_suite_with_a_baseline(loop, red=True)

    loop.run(SPEC)

    assert (baseline_tree(loop).exists(), loop.repo.has_branch(SPEC, "baseline")) == (False, False)


def test_a_green_baseline_goes_on_to_the_cut(loop, runner):
    given_the_tracker_holds(loop, ())
    Sessions(loop.repo, runner)
    given_a_suite_with_a_baseline(loop)

    loop.run(SPEC)

    assert call_asking(runner, CUT_TICKETS) is not None


def test_a_suite_file_that_names_a_baseline_writes_no_warning(loop, runner):
    given_the_tracker_holds(loop, ())
    Sessions(loop.repo, runner)
    given_a_suite_with_a_baseline(loop)

    loop.run(SPEC)

    assert NO_BASELINE not in loop.log()


def test_the_baseline_command_runs_in_the_baseline_s_worktree(loop, runner):
    given_the_tracker_holds(loop, ())
    Sessions(loop.repo, runner)
    given_a_suite_with_a_baseline(loop)

    loop.run(SPEC)

    assert [call.where for call in runner.made if call.args == BASELINE_COMMAND] == [
        baseline_tree(loop).as_posix()]


def test_a_baseline_that_names_an_image_runs_in_that_image(loop, runner):
    given_the_tracker_holds(loop, ())
    Sessions(loop.repo, runner)
    given_a_suite_with_a_baseline(loop, image=BASELINE_DOCKERFILE)

    loop.run(SPEC)

    assert ([call for call in runner.calls if call[:2] == ["docker", "create"]
             and call[-3:] == BASELINE_COMMAND] != [],
            [call for call in runner.calls if call == BASELINE_COMMAND]) == (True, [])


def given_a_baseline_a_stopped_run_left(loop):
    git(loop.repo.work, "worktree", "add", "--quiet", "-b", "spec-loop/{}/baseline".format(SPEC),
        baseline_tree(loop).as_posix(), "origin/" + loop.repo.target)


def test_a_baseline_worktree_a_stopped_run_left_is_removed_and_the_baseline_runs(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)
    given_a_baseline_a_stopped_run_left(loop)

    loop.run(SPEC)

    assert (baseline_tree(loop).exists(), call_asking(runner, CUT_TICKETS) is not None) == (False, True)


def test_a_baseline_worktree_a_stopped_run_left_is_not_kept_as_an_attempt(loop):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)
    given_a_baseline_a_stopped_run_left(loop)

    loop.run(SPEC)

    assert "baseline-kept" not in git(loop.repo.work, "branch", "--list", "spec-loop/*")


def test_the_log_names_the_baseline_as_a_step(loop):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert "STEP  baseline" in loop.log()


def test_a_dry_run_lists_the_baseline_first(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert planned_steps(ran)[0] == "baseline"


def test_a_dry_run_runs_nothing_for_the_baseline(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_suite_that_passes(loop)

    loop.run(SPEC, "--dry-run")

    assert (runner.started("docker"), baseline_tree(loop).exists()) == ([], False)


# --- the Cut ------------------------------------------------------------------

CUT_TICKETS = "/skillworks:to-tickets"


def given_a_cut_that_files(sessions, tracker, tickets):
    def cut():
        tracker.tickets = tickets
    sessions.then[CUT_TICKETS] = cut


def test_a_spec_with_no_tickets_has_them_cut_before_the_first_ticket(loop, runner):
    tracker = given_the_tracker_holds(loop, ())
    sessions = given_sessions_that_report(loop)
    given_a_cut_that_files(sessions, tracker, ONE_OPEN_TICKET)

    loop.run(SPEC)

    assert [call[-1].split()[0:2] for call in step_calls(runner)[:2]] == [
        [CUT_TICKETS, SPEC], ["/skillworks:implement", "168"]]


def test_a_spec_with_tickets_has_none_cut(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert call_asking(runner, CUT_TICKETS) is None


def test_a_spec_still_without_tickets_after_the_cut_stops_the_loop(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "STOP  spec #158 still has no tickets" in loop.log()
    assert call_asking(runner, "/skillworks:implement") is None


CUT_OWED = ("Spec #158 holds no tickets yet. Publish the tickets you showed, one file for each in "
            ".spec-loop/158/tickets/, with tracker-publish tickets 158 <file>...")


def test_a_cut_that_filed_no_ticket_has_a_nudge_line_for_each_nudge(loop):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert [unstamped(line) for line in nudge_lines(loop)] == [
        "NUDGE spec #158 cut          1 of 2, failed tickets-filed",
        "NUDGE spec #158 cut          2 of 2, failed tickets-filed"]


def test_a_cut_that_files_tickets_after_a_nudge_lets_the_run_carry_on(loop, runner):
    tracker = given_the_tracker_holds(loop, ())
    sessions = given_sessions_that_report(loop)
    sessions.when_nudged[CUT_TICKETS] = lambda: setattr(tracker, "tickets", ONE_OPEN_TICKET)

    loop.run(SPEC)

    assert call_asking(runner, "/skillworks:implement 168 --stop-after-tests") is not None


def test_a_cut_that_filed_nothing_after_the_last_nudge_stops_the_loop_with_today_s_stop_line(
        loop):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert stop_lines(loop)[0].startswith(
        "STOP  spec #158 still has no tickets after the Cut, so nothing was built.")


def test_a_cut_nudge_resumes_the_cut_s_own_session_in_the_cut_s_worktree(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    made = [call for call in runner.made if call.args[0] == "claude"]
    cut = next(call for call in made if call.stdin.startswith(CUT_TICKETS))
    nudges = [call for call in made if not call.stdin.startswith("/")]
    assert [(call.args[call.args.index("--resume") + 1], call.where) for call in nudges] == [
        (id_given(cut.args), cut.where)] * 2


def test_a_cut_nudge_names_what_is_missing_and_the_command_that_records_it(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert nudge_calls(runner)[0][-1].split("\n") == [
        CUT_OWED, BACKGROUND_LINE, CHOICE_LINE, ""]


def test_a_blocked_answer_to_a_cut_nudge_stops_the_loop_with_no_second_nudge(loop, runner):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop).nudged["to-tickets"] = [A_BLOCKED]

    loop.run(SPEC)

    assert len(nudge_calls(runner)) == 1


def test_a_cut_that_filed_tickets_at_once_is_never_nudged(loop, runner):
    tracker = given_the_tracker_holds(loop, ())
    given_a_cut_that_files(given_sessions_that_report(loop), tracker, ONE_OPEN_TICKET)

    loop.run(SPEC)

    assert [line for line in nudge_lines(loop) if " cut " in line] == []


def test_a_cut_that_filed_no_tickets_after_denials_gives_the_way_past_them(loop):
    given_the_tracker_holds(loop, ())
    given_a_session_that_was_denied(given_sessions_that_report(loop), "to-tickets", A_DENIED_WRITE)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert 'Denial: Write {"file_path": ".claude/rules/words.md"' in loop.log()
    assert BYPASS in loop.log()


def test_the_slices_the_cut_shows_are_in_the_loop_log(loop):
    tracker = given_the_tracker_holds(loop, ())
    sessions = given_sessions_that_report(loop)
    given_a_cut_that_files(sessions, tracker, ONE_OPEN_TICKET)
    sessions.says["to-tickets"] = "1. **Title**: The dry run prints the plan\n   **Blocked by**: none"

    loop.run(SPEC)

    assert "1. **Title**: The dry run prints the plan\n   **Blocked by**: none" in loop.log()


def test_the_cut_s_log_files_are_named_for_the_cut(loop):
    tracker = given_the_tracker_holds(loop, ())
    sessions = given_sessions_that_report(loop)
    given_a_cut_that_files(sessions, tracker, ONE_OPEN_TICKET)

    loop.run(SPEC)

    assert sorted(path.name for path in loop.records().glob("cut.*")) == ["cut.err", "cut.json"]


def test_a_dry_run_on_a_spec_with_no_tickets_says_a_session_would_cut_them_first(loop):
    given_the_tracker_holds(loop, ())

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert "DRY   spec #158 has no tickets, so a Session would cut them first" in ran.out
    assert '"/skillworks:to-tickets 158' in planned_call(ran, "cut")


def test_a_dry_run_on_a_spec_with_no_tickets_prints_each_ticket_s_steps_with_a_place_for_its_number(loop):
    given_the_tracker_holds(loop, ())

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert planned_steps(ran)[1:10] == [
        "cut", "build", "standards", "spec", "architecture", "fix", "sweep", "suite", "finish"]
    assert "/skillworks:implement <ticket> --stop-after-tests" in planned_call(ran, "build")
    assert "spec-loop/158/ticket-<ticket>" in said(ran)
    assert planned_steps(ran)[-1] == "full-run"


def test_a_dry_run_on_a_spec_with_no_tickets_starts_no_session_and_reaches_no_remote(loop, runner):
    given_the_tracker_holds(loop, ())
    base = git(loop.repo.origin, "rev-parse", "main").strip()

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert not runner.started("claude")
    assert git(loop.repo.origin, "rev-parse", "main").strip() == base
    assert not (loop.repo.work / ".claude" / "worktrees").exists()


def test_a_dry_run_on_a_spec_with_no_tickets_in_another_shape_is_refused_before_any_step(loop):
    tracker = given_the_tracker_holds(loop, ())
    tracker.body = SKIPS_A_STORY

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 1
    assert "ABORT spec #158 is not in the shape the loop counts" in said(ran)
    assert "ticket-<ticket>" not in said(ran)


def test_the_stop_for_a_spec_in_another_shape_says_the_grill_writes_the_counted_shape(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    tracker.body = SKIPS_A_STORY

    ran = loop.run(SPEC, "--dry-run")

    assert "/skillworks:grill writes a spec in the shape the loop counts" in said(ran)


MESSAGE_CALLS = {"stop", "refusal", "say", "write"}


def said_by(call):
    name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
    return name in MESSAGE_CALLS


def messages():
    found = []
    for script in [SCRIPTS / "spec_loop.py", SCRIPTS / "land_ticket.py",
                   *sorted((SCRIPTS / "tracker").glob("*.py"))]:
        for call in ast.walk(ast.parse(script.read_text(encoding="utf-8"))):
            if isinstance(call, ast.Call) and said_by(call):
                found += [(script.name, text.value) for argument in call.args
                          for text in ast.walk(argument)
                          if isinstance(text, ast.Constant) and isinstance(text.value, str)]
    return found


def test_no_driver_or_tracker_message_names_a_step_the_dev_loop_runs_for_you():
    assert [(script, text) for script, text in messages()
            if "to-tickets" in text or "to-spec" in text] == []


def test_the_walk_for_messages_finds_the_stop_for_a_spec_in_another_shape():
    assert any("is not in the shape the loop counts" in text for _, text in messages())


# --- a restart over what a stopped run left behind ---------------------------

# One closed ticket takes the run past the loop body, so the restart is what these cases read.
def leftover(loop):
    return loop.repo.tree(SPEC, "ticket-164")


def given_a_leftover_worktree(loop, job):
    out, err = io.StringIO(), io.StringIO()
    assert ticket_worktree.main(
        ["open", loop.repo.work.as_posix(), SPEC, job], loop.runner, out, err, no_wait) == 0


# Git refuses a ref where a folder of refs sits, so this job's keep fails after the earlier ones.
def refuse_keeping(loop, job):
    git(loop.repo.work, "branch", "spec-loop/{}/{}-kept-1/blocker".format(SPEC, job), "main")


def test_a_restart_over_a_leftover_holding_work_carries_on(loop):
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_the_closed_ticket_landed_after_the_base(loop)
    given_a_leftover_worktree(loop, "ticket-164")
    (leftover(loop) / "loose.txt").write_text("half done\n", encoding="utf-8", newline="\n")

    ran = loop.run(SPEC)

    assert ran.status == 0
    assert "END   spec #158" in said(ran)
    assert "uncommitted work" in said(ran)
    assert not leftover(loop).exists()
    git(loop.repo.work, "cat-file", "-e", "spec-loop/158/ticket-164-kept-1:loose.txt")


def test_a_restart_over_a_leftover_holding_nothing_carries_on(loop):
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_the_closed_ticket_landed_after_the_base(loop)
    given_a_leftover_worktree(loop, "ticket-164")

    ran = loop.run(SPEC)

    assert ran.status == 0
    assert "END   spec #158" in said(ran)
    assert "nothing uncommitted" in said(ran)
    assert not leftover(loop).exists()
    assert loop.repo.has_branch(SPEC, "ticket-164-kept-1")


def test_the_log_names_the_job_and_the_branch_a_leftover_was_kept_on(loop):
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_the_closed_ticket_landed_after_the_base(loop)
    given_a_leftover_worktree(loop, "ticket-164")

    ran = loop.run(SPEC)

    assert ran.status == 0
    assert "ticket-164" in loop.log()
    assert "spec-loop/158/ticket-164-kept-1" in loop.log()


# An open ticket, so a run that failed to stop would start a session and say so.
def test_a_keep_that_fails_part_way_still_names_the_job_it_kept(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_leftover_worktree(loop, "ticket-164")
    given_a_leftover_worktree(loop, "ticket-165")
    refuse_keeping(loop, "ticket-165")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "KEPT  ticket-164" in said(ran)
    assert "spec-loop/158/ticket-164-kept-1" in said(ran)
    assert "Nothing was started" in said(ran)
    assert not runner.started("claude")


def test_the_log_names_a_job_kept_before_a_keep_failed(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_leftover_worktree(loop, "ticket-164")
    given_a_leftover_worktree(loop, "ticket-165")
    refuse_keeping(loop, "ticket-165")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "spec-loop/158/ticket-164-kept-1" in loop.log()


def test_the_log_holds_the_reason_a_keep_failed(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_leftover_worktree(loop, "ticket-164")
    given_a_leftover_worktree(loop, "ticket-165")
    refuse_keeping(loop, "ticket-165")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "would not rename branch spec-loop/158/ticket-165" in loop.log()


def test_a_keep_that_succeeded_says_what_it_left_alone(loop):
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_the_closed_ticket_landed_after_the_base(loop)
    stray = loop.repo.group(SPEC) / "stray"
    stray.mkdir(parents=True)
    (stray / "notes.txt").write_text("notes\n", encoding="utf-8", newline="\n")

    ran = loop.run(SPEC)

    assert ran.status == 0
    assert "{} is no worktree of its own, so it was left where it is".format(
        stray.as_posix()) in loop.log()


def test_a_keep_that_left_nothing_alone_says_nothing(loop):
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_the_closed_ticket_landed_after_the_base(loop)
    given_a_leftover_worktree(loop, "ticket-164")

    ran = loop.run(SPEC)

    assert ran.status == 0
    assert [line for line in said(ran).split("\n")
            if "WARN" in line and "Baseline" not in line] == []
    assert "left where it is" not in said(ran)


# --- the review steps, run for real -----------------------------------------

def ticket_worktree_of(loop):
    return loop.repo.tree(SPEC, "ticket-168")


# The finish step cannot pass its checks here, so the loop stops with all three axes on record.
def test_the_review_steps_and_the_sweep_are_given_sessions_that_resume_nothing(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    for asked in ("/skillworks:review-standards 168", "/skillworks:review-spec 168",
                  "/skillworks:review-architecture 168", "/skillworks:comment-sweep"):
        call = call_asking(runner, asked)
        assert call is not None
        assert "--resume" not in call


def test_the_fix_step_and_the_finishing_step_each_run_under_their_own_flag(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert implement_flags(runner) == ["--stop-after-tests", "--fix", "--finish"]


def test_a_review_step_that_reported_nothing_stops_the_loop(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.says["review-standards"] = "I have finished looking."

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step standards failed check axis-reported" in said(ran)
    assert call_asking(runner, "/skillworks:review-spec") is None


def test_a_review_step_that_reported_no_findings_passes_its_check(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.says["review-standards"] = "## Standards. No findings on this change."

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert call_asking(runner, "/skillworks:review-spec 168") is not None
    assert "step standards failed" not in said(ran)


# A bare name is what loads from the project skills folder, so it is not the Plugin's skill.
def test_a_step_whose_session_loaded_the_bare_name_did_not_load_the_plugin_skill(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.bare.add("review-spec")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step spec failed check command-loaded" in said(ran)
    reasons = (loop.records() / "ticket-168-spec.err").read_text(encoding="utf-8")
    assert '"/skillworks:review-spec 168" did not load as a command' in reasons
    assert call_asking(runner, "/skillworks:implement 168 --fix") is None


def test_a_review_step_that_errored_stops_the_loop_and_keeps_the_worktree(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.refuses.add("review-spec")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step spec exited non-zero" in said(ran)
    assert ticket_worktree_of(loop).as_posix() in said(ran)
    assert ticket_worktree_of(loop).is_dir()
    assert call_asking(runner, "/skillworks:implement 168 --fix") is None
    assert call_asking(runner, "/skillworks:implement 168 --finish") is None


# --- the reports reaching the fix step --------------------------------------

def test_the_fix_step_is_given_what_all_three_axes_found(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_three_axes_with_something_to_say(given_sessions_that_report(loop))

    ran = loop.run(SPEC)

    assert ran.status == 1
    asked = prompt_asking(runner, "/skillworks:implement 168 --fix")
    assert "The name box says nothing." in asked
    assert "The third criterion is unmet." in asked
    assert "The arrow points the wrong way." in asked


def test_the_fix_step_is_told_which_axis_each_report_came_from(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_three_axes_with_something_to_say(given_sessions_that_report(loop))

    ran = loop.run(SPEC)

    assert ran.status == 1
    for axis in ("standards", "spec", "architecture"):
        assert "## The {} axis reported".format(axis) in prompt_asking(
            runner, "/skillworks:implement 168 --fix")


# The reports stop at `fix`, which reconciles, so carrying them on would be the same work twice.
def test_the_finishing_step_is_given_no_axis_report(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_three_axes_with_something_to_say(given_sessions_that_report(loop))

    ran = loop.run(SPEC)

    assert ran.status == 1
    asked = prompt_asking(runner, "/skillworks:implement 168 --finish")
    assert asked != ""
    assert "axis reported" not in asked


def test_the_fix_step_and_the_finishing_step_both_resume_the_build_session(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    built = call_asking(runner, "/skillworks:implement 168 --stop-after-tests")
    build_session = built[built.index("--session-id") + 1]
    for mark in ("/skillworks:implement 168 --fix", "/skillworks:implement 168 --finish"):
        call = call_asking(runner, mark)
        assert call[call.index("--resume") + 1] == build_session


# --- the id each Session is given -------------------------------------------

def new_session_calls(runner):
    return [call for call in session_calls(runner) if "--resume" not in call]


def id_given(call):
    return call[call.index("--session-id") + 1]


# Windows ends a command line at 32,767 characters, and a fix step's prompt holds three reports.
def test_every_session_reads_its_prompt_on_stdin_and_not_from_its_command_line(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    made = [call for call in runner.made if call.args[0] == "claude"]
    assert made and all(call.stdin and call.stdin not in call.args for call in made)


def test_every_new_session_is_given_an_id_of_its_own(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    ids = [id_given(call) for call in new_session_calls(runner)]
    assert len(ids) == 5
    assert len(set(ids)) == len(ids)
    for given in ids:
        assert str(uuid.UUID(given)) == given


def test_each_id_is_in_the_record_before_its_session_starts(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    calls = step_calls(runner)
    assert len(calls) == len(sessions.record_at_start) == 7
    for call, held in zip(calls, sessions.record_at_start):
        if "--resume" not in call:
            assert held[-1] == id_given(call)


def test_a_resumed_step_is_given_no_new_id_and_adds_nothing_to_the_record(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    for mark in ("/skillworks:implement 168 --fix", "/skillworks:implement 168 --finish"):
        assert "--session-id" not in call_asking(runner, mark)
    assert sessions_recorded(ticket_worktree_of(loop)) == [
        id_given(call) for call in new_session_calls(runner)]


def test_the_record_sits_in_the_worktree_git_folder_and_git_never_sees_it(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    tree = ticket_worktree_of(loop)
    assert sessions_record(tree).is_file()
    seen = git(tree, "status", "--porcelain", "--ignored", "--untracked-files=all")
    assert "built.txt" in seen
    assert ticket_worktree.SESSIONS_RECORD not in seen


def test_a_missing_axis_report_stops_the_loop_before_the_fix_step(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    given_a_report_lost_after_the_last_axis(loop, sessions, "standards")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step fix was short of a review axis report" in said(ran)
    assert call_asking(runner, "/skillworks:implement 168 --fix") is None


def test_a_missing_axis_report_names_the_axis_it_came_from(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    given_a_report_lost_after_the_last_axis(loop, sessions, "standards")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "the standards axis left no report" in (
        loop.records() / "ticket-168-fix.err").read_text(encoding="utf-8")


# --- the Edit each axis made ------------------------------------------------

def test_an_axis_that_changed_nothing_has_an_edit_saying_it_changed_nothing(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert edit_of(loop, "standards") == "changed nothing"
    assert call_asking(runner, "/skillworks:review-spec 168") is not None


def test_every_axis_leaves_its_edit_in_the_log(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    for axis in ("standards", "spec", "architecture"):
        assert edit_of(loop, axis) != ""


def test_every_axis_leaves_its_edit_on_disk_under_its_own_name(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    for axis in ("standards", "spec", "architecture"):
        held = loop.records() / "ticket-168-{}.edit".format(axis)
        assert held.read_text(encoding="utf-8").strip() == "changed nothing"


def test_an_axis_that_added_a_file_has_it_named_in_its_edit(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_writes(
        given_sessions_that_report(loop), "standards", "named.txt", "the name box\n")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert edit_of(loop, "standards") == "changed named.txt"


# The build step already left built.txt, so only a reading of the bytes can see this edit.
def test_an_axis_that_edited_a_file_the_build_changed_still_has_an_edit(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_writes(
        given_sessions_that_report(loop), "spec", "built.txt", "built, then mended\n")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert edit_of(loop, "spec") == "changed built.txt"


# Without the driver taking its reading the same way either side, this would read as an edit.
def test_an_axis_that_only_ran_the_command_its_brief_opens_with_changed_nothing(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_only_stages(given_sessions_that_report(loop), "standards")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert edit_of(loop, "standards") == "changed nothing"


def test_the_fix_step_is_told_what_each_axis_changed(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    given_an_axis_that_writes(sessions, "standards", "named.txt", "the name box\n")
    given_an_axis_that_writes(sessions, "architecture", "built.txt", "built, then turned round\n")

    ran = loop.run(SPEC)

    assert ran.status == 1
    asked = prompt_asking(runner, "/skillworks:implement 168 --fix")
    assert "The standards axis changed named.txt." in asked
    assert "The spec axis changed nothing." in asked
    assert "The architecture axis changed built.txt." in asked


def test_an_axis_that_edits_does_not_stop_the_loop(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_writes(
        given_sessions_that_report(loop), "standards", "named.txt", "the name box\n")

    ran = loop.run(SPEC)

    assert "step standards failed" not in said(ran)
    assert call_asking(runner, "/skillworks:review-spec 168") is not None
    assert call_asking(runner, "/skillworks:implement 168 --fix") is not None


# --- the Nudge a review that stopped short is given --------------------------

STOPPED_SHORT = "I will wait for the tests to finish."
BACKGROUND_LINE = ("Any command you left in the background was stopped when your last turn "
                   "ended, so its output is not complete. Run it again in the foreground.")
BLOCKED_SENTENCE = ("Begin your answer with a line that starts with `BLOCKED` only when you cannot "
                    "do the work.")
CHOICE_LINE = (
    "Nobody will answer a question. If you put a choice to a person, make it yourself, within "
    "what this step allows, write a `CHOSE` line, and do what is owed. " + BLOCKED_SENTENCE)
FINDING_LINE = (
    "Nobody will answer a question. If you put a choice to a person, report it as a finding, or, "
    "where your step is a check, give the Verdict, and do what is owed. Write no line that starts "
    "with `CHOSE`, `DEPARTS` or `HAND CHECK`. " + BLOCKED_SENTENCE)
CLOSE_LINE = (
    "Nobody will answer a question. A question the ticket puts to a person never keeps the ticket "
    "open: the build answered it, so close the ticket, with the question and the build's answer "
    "in the Closing note, and do what is owed. " + BLOCKED_SENTENCE)


def given_an_axis_that_stops_short(sessions, axis, *nudged):
    sessions.says["review-" + axis] = STOPPED_SHORT
    sessions.nudged["review-" + axis] = list(nudged)


def nudge_calls(runner):
    return [call for call in session_calls(runner) if not call[-1].startswith("/")]


def nudge_lines(loop):
    return [line for line in loop.log().split("\n") if unstamped(line).split()[0:1] == ["NUDGE"]]


# The finish never commits unless a case says so, so it is Nudged too, and a case names its step.
def failed_in(loop, step):
    return [line.split("failed ", 1)[1] for line in nudge_lines(loop)
            if unstamped(line).split()[2] == step]


def test_a_review_that_reports_on_its_first_nudge_passes_and_the_loop_goes_on(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(
        given_sessions_that_report(loop), "standards", "## Standards. Nothing found.")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step standards failed" not in said(ran)
    assert len(failed_in(loop, "standards")) == 1
    assert call_asking(runner, "/skillworks:review-spec 168") is not None
    assert call_asking(runner, "/skillworks:implement 168 --fix") is not None


def test_a_review_still_short_after_two_nudges_stops_the_loop_and_keeps_the_worktree(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "standards")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step standards failed check axis-reported after 2 Nudges" in said(ran)
    assert len(nudge_calls(runner)) == 2
    assert ticket_worktree_of(loop).as_posix() in said(ran)
    assert ticket_worktree_of(loop).is_dir()
    assert call_asking(runner, "/skillworks:review-spec 168") is None


def test_a_review_that_errored_is_never_nudged(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    given_an_axis_that_stops_short(sessions, "standards")
    sessions.errors.add("review-standards")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step standards failed check no-error" in said(ran)
    assert nudge_calls(runner) == []


def test_a_review_that_loaded_no_command_is_never_nudged(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    given_an_axis_that_stops_short(sessions, "spec")
    sessions.bare.add("review-spec")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step spec failed check command-loaded" in said(ran)
    assert nudge_calls(runner) == []


def test_a_review_that_found_its_ticket_closed_is_never_nudged(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    given_an_axis_that_stops_short(sessions, "standards")
    sessions.then["review-standards"] = lambda: tracker.closed.add("168")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step standards failed check ticket-open" in said(ran)
    assert nudge_calls(runner) == []


def test_a_review_that_exited_non_zero_is_never_nudged(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.refuses.add("review-standards")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step standards exited non-zero" in said(ran)
    assert nudge_calls(runner) == []


def test_a_nudge_resumes_the_reviews_own_session_and_not_the_build_session(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "spec")

    loop.run(SPEC)

    reviewed = id_given(call_asking(runner, "/skillworks:review-spec 168"))
    built = id_given(call_asking(runner, "/skillworks:implement 168 --stop-after-tests"))
    nudges = nudge_calls(runner)
    assert len(nudges) == 2
    for call in nudges:
        assert call[call.index("--resume") + 1] == reviewed
        assert "--session-id" not in call
    assert reviewed != built


def test_a_nudge_runs_as_the_session_it_resumes_ran(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "spec")

    loop.run(SPEC)

    made = [call for call in runner.made if call.args[0] == "claude"]
    first = next(call for call in made if call.stdin.startswith("/skillworks:review-spec"))
    for nudge in (call for call in made if not call.stdin.startswith("/")):
        assert nudge.args[-4:] == first.args[-4:]
        assert nudge.env == first.env
        assert nudge.where == first.where


def test_a_review_nudge_names_what_is_owed_then_the_background_then_the_finding(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "architecture")

    loop.run(SPEC)

    asked = nudge_calls(runner)[0][-1].split("\n")
    assert "## Architecture" in asked[0]
    assert asked[1:] == [BACKGROUND_LINE, FINDING_LINE, ""]


def test_a_review_nudge_asks_for_a_finding_and_never_invites_a_choice(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "spec")

    loop.run(SPEC)

    asked = nudge_calls(runner)[0][-1]
    assert "report it as a finding" in asked and "make it yourself" not in asked


def test_the_log_has_one_nudge_line_for_each_nudge(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "standards")

    loop.run(SPEC)

    lines = nudge_lines(loop)
    assert len(lines) == 2
    for at, line in enumerate(lines, start=1):
        assert "#168 standards" in line
        assert "{} of 2".format(at) in line
        assert "axis-reported" in line


def test_the_fix_step_reads_the_report_the_nudged_review_wrote(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "standards",
                                   "I read the output.", "## Standards. The name box says nothing.")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(failed_in(loop, "standards")) == 2
    asked = prompt_asking(runner, "/skillworks:implement 168 --fix")
    assert "The name box says nothing." in asked
    assert STOPPED_SHORT not in asked
    assert "The name box says nothing." in (
        loop.records() / "ticket-168-standards.json").read_text(encoding="utf-8")


def test_a_review_edit_spans_its_session_and_every_nudge_of_it(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    given_an_axis_that_stops_short(sessions, "standards", "## Standards. Nothing found.")
    given_an_axis_that_writes(sessions, "standards", "named.txt", "the name box\n")
    sessions.writes_when_nudged["review-standards"] = ("nudged.txt", "after the Nudge\n")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert edit_of(loop, "standards") == "changed named.txt, nudged.txt"
    assert len([line for line in loop.log().split("\n") if " EDIT " in line
                and " standards " in line]) == 1


def test_a_nudged_session_adds_nothing_to_the_record_of_sessions(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "spec", "## Spec. Nothing.")

    loop.run(SPEC)

    assert len(failed_in(loop, "spec")) == 1
    assert sessions_recorded(ticket_worktree_of(loop)) == [
        id_given(call) for call in new_session_calls(runner)]


# --- the Nudge a build or a finish that stopped short is given --------------

BUILD = "implement 168 --stop-after-tests"
FINISH = "implement 168 --finish"


def built_on_nudge(runner):
    def build():
        (Path(runner.where) / "built.txt").write_text("built\n", encoding="utf-8", newline="\n")
    return build


def committed(runner, ticket="168"):
    def commit():
        git(runner.where, "add", "-A")
        git(runner.where, "commit", "--quiet", "-m", "Built\n\nTicket: #" + ticket)
    return commit


def closed(tracker, ticket="168"):
    return lambda: tracker.closed.add(ticket)


def all_of(*done):
    def every():
        for does in done:
            does()
    return every


def test_a_build_that_changed_nothing_is_nudged_and_goes_on_when_the_nudge_changes_it(
        loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.builds = False
    sessions.when_nudged[BUILD] = built_on_nudge(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step build failed" not in said(ran)
    assert failed_in(loop, "build") == ["tree-changed"]
    assert call_asking(runner, "/skillworks:review-standards 168") is not None


def test_a_build_that_still_changed_nothing_after_two_nudges_stops_the_loop(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.builds = False

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step build failed check tree-changed after 2 Nudges" in said(ran)
    assert len(nudge_calls(runner)) == 2
    assert call_asking(runner, "/skillworks:review-standards 168") is None


def test_a_finish_that_did_not_close_its_ticket_is_nudged(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = committed(runner)
    sessions.when_nudged[FINISH] = closed(tracker)

    ran = loop.run(SPEC)

    assert "step finish failed" not in said(ran)
    assert failed_in(loop, "finish") == ["ticket-closed"]


def test_a_finish_that_did_not_commit_is_nudged(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = closed(tracker)
    sessions.when_nudged[FINISH] = committed(runner)

    ran = loop.run(SPEC)

    assert "step finish failed" not in said(ran)
    assert failed_in(loop, "finish") == ["new-commit tree-clean"]


# A trailer above a blank line is body text to git, so Land could never trace the commit back.
def committed_with_a_stranded_trailer(runner):
    def commit():
        git(runner.where, "add", "-A")
        git(runner.where, "commit", "--quiet", "-m",
            "Built\n\nTicket: #168\n\nCo-Authored-By: A <a@example.com>")
    return commit


def trailer_mended(runner):
    return lambda: git(runner.where, "commit", "--amend", "--quiet", "-m",
                       "Built\n\nTicket: #168\nCo-Authored-By: A <a@example.com>")


def test_a_finish_whose_commit_git_reads_no_ticket_trailer_in_is_nudged(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed_with_a_stranded_trailer(runner), closed(tracker))
    sessions.when_nudged[FINISH] = trailer_mended(runner)

    ran = loop.run(SPEC)

    assert "step finish failed" not in said(ran)
    assert failed_in(loop, "finish") == ["ticket-trailer"]


def test_a_ticket_trailer_nudge_says_git_reads_only_the_last_paragraph(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed_with_a_stranded_trailer(runner), closed(tracker))

    loop.run(SPEC)

    assert "last paragraph" in nudge_calls(runner)[0][-1].split("\n")[0]


def test_a_finish_that_left_the_tree_unclean_is_nudged(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed(runner), closed(tracker),
                                   lambda: (Path(runner.where) / "stray.txt").write_text(
                                       "left\n", encoding="utf-8", newline="\n"))
    sessions.when_nudged[FINISH] = lambda: (Path(runner.where) / "stray.txt").unlink()

    ran = loop.run(SPEC)

    assert "step finish failed" not in said(ran)
    assert failed_in(loop, "finish") == ["tree-clean"]


def test_a_finish_still_owing_work_after_two_nudges_stops_the_loop(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step finish failed check new-commit after 2 Nudges" in said(ran)
    assert failed_in(loop, "finish") == ["new-commit tree-clean ticket-closed"] * 2
    assert ticket_worktree_of(loop).is_dir()


def test_a_build_nudge_names_what_it_owes_then_the_background_then_the_choice(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).builds = False

    loop.run(SPEC)

    asked = nudge_calls(runner)[0][-1].split("\n")
    assert "changed nothing" in asked[0]
    assert asked[1:] == [BACKGROUND_LINE, CHOICE_LINE, ""]


def test_a_build_nudge_still_tells_it_to_make_the_choice_and_write_a_chose_line(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).builds = False

    loop.run(SPEC)

    asked = nudge_calls(runner)[0][-1]
    assert "make it yourself" in asked and "write a `CHOSE` line" in asked


def test_a_finish_nudge_tells_it_to_close_the_ticket_with_the_question_and_answer_in_the_note(
        loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    asked = nudge_calls(runner)[0][-1]
    assert ("close the ticket, with the question and the build's answer in the Closing note"
            in asked)


def test_a_finish_nudge_names_each_failed_check_on_a_line_of_its_own(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    asked = nudge_calls(runner)[0][-1].split("\n")
    assert "not committed" in asked[0]
    assert "uncommitted changes" in asked[1]
    assert "#168 is still open" in asked[2]
    assert asked[3:] == [BACKGROUND_LINE, CLOSE_LINE, ""]


def test_a_finish_nudge_resumes_the_finish_sessions_own_id_and_not_the_build_session(
        loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.forks.add("implement")

    loop.run(SPEC)

    built = id_given(call_asking(runner, "/skillworks:" + BUILD))
    finished = json.loads((loop.records() / "ticket-168-finish.json").read_text(
        encoding="utf-8"))["session_id"]
    nudges = nudge_calls(runner)
    assert len(nudges) == 2
    assert finished != built
    for call in nudges:
        assert call[call.index("--resume") + 1] == finished


# --- the suite the driver runs itself ---------------------------------------

SOLUTION = "dotnet test Skillworks.slnx"


def suite_output(loop):
    return (loop.records() / "ticket-168-suite.out").read_text(encoding="utf-8")


def test_the_driver_runs_the_suite_and_asks_no_session_to(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert runner.built(SOLUTION)
    assert len(step_calls(runner)) == 7


def test_the_suite_runs_in_the_ticket_worktree(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert [call.where for call in runner.made if call.args[0] == "dotnet"] == [
        ticket_worktree_of(loop).as_posix()]


def test_the_suite_runs_after_the_sweep_and_a_green_one_runs_the_finishing_step(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert call_at(runner, "/skillworks:comment-sweep") < call_at(runner, SOLUTION)
    assert call_at(runner, SOLUTION) < call_at(runner, "/skillworks:implement 168 --finish")


def test_the_suite_keeps_what_it_said_with_the_other_step_records(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "the solution passed" in suite_output(loop)


def test_a_red_suite_stops_the_loop_before_the_finishing_step(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    runner.stub("dotnet", says="a test failed", status=1)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step suite failed check suite-green" in said(ran)
    assert call_asking(runner, "/skillworks:implement 168 --finish") is None


def test_a_red_suite_keeps_what_it_said_and_the_worktree_it_said_it_in(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    loop.runner.stub("dotnet", says="a test failed", status=1)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "a test failed" in suite_output(loop)
    assert ticket_worktree_of(loop).as_posix() in said(ran)
    assert ticket_worktree_of(loop).is_dir()


def test_a_machine_short_of_what_the_suite_needs_stops_the_loop_naming_it(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    given_a_machine_that_stops_being_ready_after_the_baseline(loop, runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "ABORT #168 failed check suite-can-run" in said(ran)
    assert "the daemon is not running" in said(ran)


# No session can start Docker, so handing this to one would spend a step on a failure it cannot mend.
def test_a_machine_short_of_what_the_suite_needs_starts_no_session_to_mend_it(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    given_a_machine_that_stops_being_ready_after_the_baseline(loop, runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(session_calls(runner)) == 6
    assert not runner.started("dotnet")


def test_the_loop_says_which_step_the_suite_is(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "STEP  #168 suite" in loop.log()


# --- a red suite run a second time ------------------------------------------

# The Suite file says how often red runs, so a repo with no flakes pays for no second run.
def test_with_no_setting_a_red_suite_is_believed_on_its_first_run(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "suite run 2" not in loop.log()
    assert "a Span test failed" in prompts_asking(runner, "/skillworks:implement 168 --fix")[1]


# The second run falls through to the passing stub, so one case holds a flake and nothing else.
def given_a_suite_red_on_its_first_run_alone(runner):
    runner.refuse(SOLUTION, "a Span test failed", times=1)


def given_a_suite_red_on_every_run(runner):
    runner.stub("dotnet", says="a test failed", status=1)


def test_a_red_suite_is_run_a_second_time_before_it_is_believed(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(runner.started("dotnet")) == 2


def test_a_green_first_run_is_never_run_again(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(runner.started("dotnet")) == 1


def test_a_second_run_that_passes_carries_the_loop_on_to_the_finishing_step(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert call_asking(runner, "/skillworks:implement 168 --finish") is not None
    assert "failed check suite-green" not in said(ran)


def test_the_log_names_which_of_the_two_runs_each_one_is(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "suite run 1 went red" in loop.log()
    assert "suite run 2 went red" in loop.log()


def test_the_log_names_the_one_run_a_green_suite_took(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "suite run 1 passed" in loop.log()
    assert "suite run 2" not in loop.log()


def test_a_second_run_that_passes_says_the_first_was_a_flake(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "suite run 2 passed, so the red before it was a flake" in loop.log()


def test_both_runs_are_kept_where_the_other_step_records_are(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "a Span test failed" in suite_output(loop)
    assert "the solution passed" in suite_output(loop)


# A second run cannot start Docker either, so nothing is spent proving that twice.
def test_a_machine_short_of_what_the_suite_needs_is_never_run_again(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_machine_that_stops_being_ready_after_the_baseline(loop, runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(readiness_calls_in(runner, ticket_worktree_of(loop))) == 1


# --- a Flake is named and its red output kept --------------------------------

FLAKE_STAMP = r"[0-9]{8}T[0-9]{12}Z(-[0-9]+)?"


def flake_files(loop, step):
    return sorted(loop.records().glob("flake-ticket-168-{}-*.out".format(step)))


def flake_lines(loop):
    return [line for line in loop.log().split("\n") if unstamped(line).startswith("FLAKE ")]


def given_two_checks_that_each_flake(loop):
    given_a_suite_on_the_target(loop, check("dotnet", "test", "Skillworks.slnx"),
                                check("npm", "test"), runs=2)
    loop.runner.stub("dotnet", says="the solution passed")
    loop.runner.stub("npm", says="the front end passed")
    loop.runner.refuse(SOLUTION, "a Span test failed", times=1)
    loop.runner.refuse("npm test", "a front end test failed", times=1)
    return Sessions(loop.repo, loop.runner)


def test_a_check_that_flakes_in_the_suite_step_gets_a_flake_line_naming_it(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    [line] = flake_lines(loop)
    assert "FLAKE #168 suite        dotnet test Skillworks.slnx went red and then passed" in line


def test_the_red_output_of_a_flake_is_kept_in_a_file_named_for_the_step_and_a_stamp(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    [kept] = flake_files(loop, "suite")
    assert re.fullmatch("flake-ticket-168-suite-" + FLAKE_STAMP + r"\.out", kept.name)
    assert "a Span test failed" in kept.read_text(encoding="utf-8")
    assert kept.as_posix() in flake_lines(loop)[0]


def test_a_second_flake_does_not_write_over_the_first(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_two_checks_that_each_flake(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    kept = flake_files(loop, "suite")
    assert len(kept) == 2
    held = [each.read_text(encoding="utf-8") for each in kept]
    assert any("a Span test failed" in each for each in held)
    assert any("a front end test failed" in each for each in held)
    assert len(flake_lines(loop)) == 2


def test_a_flaked_suite_step_goes_on_to_finish_and_starts_no_fix_session(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert implement_flags(runner) == ["--stop-after-tests", "--fix", "--finish"]
    assert "goes round once" not in loop.log()


def test_the_finishing_step_is_handed_each_flake_and_its_kept_file(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_two_checks_that_each_flake(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    prompt = finish_prompt(runner)
    assert "Closing note" in prompt
    kept = flake_files(loop, "suite")
    assert len(kept) == 2
    for each in kept:
        assert each.as_posix() in prompt
    assert "dotnet test Skillworks.slnx" in prompt
    assert "npm test" in prompt


def test_a_suite_step_with_no_flake_hands_the_finishing_step_no_flake(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "Flake" not in finish_prompt(runner)
    assert flake_lines(loop) == []


# The base moves while the ticket finishes, so the landing rebases and runs the Suite again.
def given_a_run_that_lands_on_a_moved_base_and_flakes(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    sessions.then[FINISH] = all_of(
        committed(loop.runner), closed(tracker), lambda: loop.repo.advance_origin("later"),
        lambda: loop.runner.refuse(SOLUTION, "a landing test failed", times=1))


def test_a_flake_in_the_landing_gets_a_flake_line_and_a_kept_file(loop):
    given_a_run_that_lands_on_a_moved_base_and_flakes(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    [line] = flake_lines(loop)
    assert "FLAKE #168 land         dotnet test Skillworks.slnx went red and then passed" in line
    [kept] = flake_files(loop, "land")
    assert re.fullmatch("flake-ticket-168-land-" + FLAKE_STAMP + r"\.out", kept.name)
    assert "a landing test failed" in kept.read_text(encoding="utf-8")
    assert kept.as_posix() in line


def test_a_landing_red_with_a_character_the_code_page_lacks_ends_with_its_fail_line(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    sessions.then[FINISH] = all_of(
        committed(runner), closed(tracker), lambda: loop.repo.advance_origin("later"),
        lambda: runner.refuse(SOLUTION, "❯ a landing test failed"))
    # A pipe on Windows takes code page 1252, and a command's start is what makes it speak any character.
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    speaking_any_character(out)

    spec_loop.main([SPEC], runner, out, io.StringIO(), loop.waits.append, loop.clock, loop.replaced)
    out.flush()

    assert "FAIL  #168 did not reach main." in out.buffer.getvalue().decode("utf-8")
    assert tracker.closed == set()


def test_a_ticket_that_passes_with_a_flake_lands_and_its_worktree_is_removed(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    sessions.then[FINISH] = all_of(committed(runner), closed(tracker))
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert len(flake_files(loop, "suite")) == 1
    assert "DONE  #168" in loop.log()
    assert not ticket_worktree_of(loop).exists()


# --- a red suite goes round once --------------------------------------------

# Red on both runs is the ticket's own, and a third run is the one the circuit leads back to.
def given_a_suite_red_until_the_loop_goes_round(runner):
    runner.refuse(SOLUTION, "the runs before the circuit failed", times=2)


def test_red_on_both_runs_goes_to_fix_then_sweep_then_suite(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    given_a_fix_that_changes_the_work(loop, sessions)
    given_a_suite_red_until_the_loop_goes_round(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    went_round = every_call_at(runner, "/skillworks:implement 168 --fix")[1]
    swept = every_call_at(runner, "/skillworks:comment-sweep")[1]
    # The prompt of the fix names the check too, so only a start of the program is a run of it.
    ran_at = [at for at, call in enumerate(runner.calls) if call[0] == "dotnet"]
    assert went_round < swept < ran_at[2]


def test_the_failure_output_reaches_the_fix_prompt(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "a test failed" in prompts_asking(runner, "/skillworks:implement 168 --fix")[1]


def fix_prompt_after_red(runner):
    return prompts_asking(runner, "/skillworks:implement 168 --fix")[1]


def given_a_red_check_beside_a_green_one(loop):
    given_a_suite_on_the_target(loop, check("dotnet", "test", "Skillworks.slnx"), check("npm", "test"))
    loop.runner.stub("dotnet", says="a test failed\n", status=1)
    loop.runner.stub("npm", says="the front end passed\n")
    return Sessions(loop.repo, loop.runner)


def test_the_fix_after_a_red_suite_is_handed_the_red_check_and_not_the_green_one(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_red_check_beside_a_green_one(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    prompt = fix_prompt_after_red(runner)
    assert "### dotnet test Skillworks.slnx\n\na test failed\n" in prompt
    assert ("npm test" in prompt, "the front end passed" in prompt) == (False, False)


MISSING = re.compile(r"\n\[(\d+) characters are missing here\]\n")


def given_by(prompt, name):
    given, another, _ = prompt.split("### " + name + "\n\n")[1].partition("\n\n### ")
    return given if another else given.removesuffix("\n")


# Counted lines, so any part of the output says where in the whole it came from.
def lines_to(length):
    return "".join("{:09d}\n".format(at) for at in range(length // 10))


def test_a_long_red_check_is_cut_to_its_limit_and_keeps_its_start_and_its_end(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    whole = lines_to(50000)
    runner.stub("dotnet", says=whole, status=1)

    ran = loop.run(SPEC)

    assert ran.status == 1
    said_to_fix = given_by(fix_prompt_after_red(runner), SOLUTION)
    start, missing, end = MISSING.split(said_to_fix)
    assert len(said_to_fix) <= 20000
    assert whole.startswith(start) and whole.endswith(end)
    assert (4900 < len(start) < 5100, 14800 < len(end) < 15000) == (True, True)
    assert int(missing) == 50000 - len(start) - len(end)


def test_a_red_check_at_its_limit_reaches_the_fix_unchanged(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    whole = lines_to(20000)
    runner.stub("dotnet", says=whole, status=1)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert given_by(fix_prompt_after_red(runner), SOLUTION) == whole


def given_checks_that_say(loop, *lengths, status, runs=None):
    programs = ["part-{}".format(at) for at in range(len(lengths))]
    given_a_suite_on_the_target(loop, *(check(program) for program in programs), runs=runs)
    for program, length in zip(programs, lengths):
        loop.runner.stub(program, says=lines_to(length), status=status)
    return Sessions(loop.repo, loop.runner)


def given_red_checks(loop, *lengths):
    return given_checks_that_say(loop, *lengths, status=1)


def test_red_checks_past_the_total_are_each_named_and_get_an_equal_share_of_it(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_red_checks(loop, *[30000] * 8)

    ran = loop.run(SPEC)

    assert ran.status == 1
    prompt = fix_prompt_after_red(runner)
    lengths = [len(given_by(prompt, "part-{}".format(at))) for at in range(8)]
    assert len(set(lengths)) == 1
    assert (12400 < lengths[0] <= 12500, sum(lengths) <= 100000) == (True, True)


def test_red_checks_at_the_total_keep_the_limit_of_one_check(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_red_checks(loop, *[20000] * 4, 10000, 10000)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "characters are missing here" not in fix_prompt_after_red(runner)


def given_a_prebuild_that_goes_red_for_two_checks(loop):
    given_a_suite_on_the_target(loop, check("prove", "one", prebuild="compile"),
                                check("prove", "two", prebuild="compile"),
                                prebuilds={"compile": {"command": ["compile", "all"]}})
    loop.runner.stub("prove")
    loop.runner.stub("compile", says="error CS1002\n", status=1)
    return Sessions(loop.repo, loop.runner)


def test_the_fix_is_handed_the_name_of_each_check_behind_a_red_prebuild(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_prebuild_that_goes_red_for_two_checks(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    prompt = fix_prompt_after_red(runner)
    assert all("error CS1002" in given_by(prompt, name) for name in ("prove one", "prove two"))


def file_named_in(prompt):
    return Path(re.search(r"The whole output is in (.+\.out)\.", prompt).group(1))


def file_named_to_the_fix(runner):
    return file_named_in(fix_prompt_after_red(runner))


def test_the_fix_is_handed_the_full_path_of_the_file_that_holds_the_whole_output(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    whole = lines_to(150000)
    runner.stub("dotnet", says=whole, status=1)

    ran = loop.run(SPEC)

    assert ran.status == 1
    named = file_named_to_the_fix(runner)
    assert named.is_absolute()
    assert whole in named.read_text(encoding="utf-8")


def test_a_rerun_of_the_loop_names_the_file_with_the_rerun_s_own_output(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    runner.stub("dotnet", says="the first run of the loop failed\n", status=1)
    loop.run(SPEC)
    runner.made.clear()
    runner.stub("dotnet", says="the rerun failed\n", status=1)

    ran = loop.run(SPEC)

    assert ran.status == 1
    held = file_named_to_the_fix(runner).read_text(encoding="utf-8")
    assert ("the rerun failed" in held, "the first run of the loop failed" in held) == (True, False)


def test_a_suite_past_every_limit_cuts_no_review_report_and_no_line_the_build_wrote(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_red_checks(loop, *[30000] * 8)
    report = "## Spec. Found this.\n" + lines_to(30000)
    chose = "CHOSE " + "a long reason " * 3000
    sessions.says.update({"review-spec": report, "implement": chose})

    ran = loop.run(SPEC)

    assert ran.status == 1
    prompt = fix_prompt_after_red(runner)
    assert (report in prompt, chose in prompt) == (True, True)


def rules_given(call):
    given = call[call.index("--allowedTools") + 1:]
    return given[:next(at for at, word in enumerate(given) if word.startswith("--"))]


def may_read_the_log_folder(loop, call):
    return read_rule(loop.records()) in rules_given(call)


def test_the_fix_and_the_finish_alone_may_read_the_run_s_log_folder(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    commands = {call[-1].split("\n")[0] for call in step_calls(runner) if may_read_the_log_folder(loop, call)}
    assert commands == {"/skillworks:implement 168 --fix", "/skillworks:implement 168 --finish"}


def test_a_nudge_of_the_finish_may_read_the_run_s_log_folder(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = committed(runner)
    sessions.when_nudged[FINISH] = closed(tracker)

    loop.run(SPEC)

    [nudge] = nudge_calls(runner)
    assert may_read_the_log_folder(loop, nudge)


def test_the_fix_step_before_the_suite_is_told_of_no_failure(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "a test failed" not in prompts_asking(runner, "/skillworks:implement 168 --fix")[0]


def test_the_fix_after_a_red_suite_is_told_the_driver_runs_the_whole_suite_after_it(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "The driver runs the whole Suite after this Session" in prompts_asking(
        runner, "/skillworks:implement 168 --fix")[1]


def test_the_fix_after_a_red_suite_runs_only_the_failed_tests_as_a_trial(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert ("Run only the tests that failed, as a Trial, and do not run `skillworks-suite` over "
            "the whole Suite.") in prompts_asking(runner, "/skillworks:implement 168 --fix")[1]


def test_the_fix_after_a_red_suite_is_not_told_to_check_its_work_against_the_whole_suite(
        loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "When you check your work against the Suite" not in prompts_asking(
        runner, "/skillworks:implement 168 --fix")[1]


def test_the_first_fix_with_review_reports_only_keeps_the_brief_it_had(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    first = prompts_asking(runner, "/skillworks:implement 168 --fix")[0]
    assert ran.status == 1
    assert ("Run only the tests near your work" in first
            and "The driver runs the whole Suite after this Session" not in first)


def test_the_retry_runs_under_the_fix_flag_and_no_other(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    given_a_fix_that_changes_the_work(loop, sessions)
    given_a_suite_red_until_the_loop_goes_round(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert implement_flags(runner) == [
        "--stop-after-tests", "--fix", "--fix", "--finish"]


def test_a_suite_green_after_the_circuit_carries_the_loop_on(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    given_a_fix_that_changes_the_work(loop, sessions)
    given_a_suite_red_until_the_loop_goes_round(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert call_asking(runner, "/skillworks:implement 168 --finish") is not None
    assert "failed check suite-green" not in said(ran)


def test_a_second_circuit_never_happens(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    given_a_fix_that_changes_the_work(loop, sessions)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(prompts_asking(runner, "/skillworks:implement 168 --fix")) == 2
    assert len(prompts_asking(runner, "/skillworks:comment-sweep")) == 2
    assert len(runner.started("dotnet")) == 4


def test_red_after_the_circuit_stops_the_loop_before_the_finishing_step(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step suite failed check suite-green" in said(ran)
    assert call_asking(runner, "/skillworks:implement 168 --finish") is None


def test_a_stop_after_the_circuit_leaves_the_worktree_and_names_it_in_the_log(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert ticket_worktree_of(loop).is_dir()
    assert ticket_worktree_of(loop).as_posix() in loop.log()


def test_the_log_says_the_loop_went_round_and_where_it_went(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "goes round once: fix, then sweep, then suite" in loop.log()


def test_the_record_keeps_what_the_suite_said_on_both_sides_of_the_circuit(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    given_a_fix_that_changes_the_work(loop, sessions)
    given_a_suite_red_until_the_loop_goes_round(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert suite_output(loop).count("the runs before the circuit failed") == 2
    assert "the solution passed" in suite_output(loop)


# --- a red kept for the ticket's next Suite step ----------------------------

def given_a_fix_that_changes_the_work(loop, sessions):
    fixes = []

    def change():
        fixes.append(None)
        (Path(loop.runner.where) / "fixed.txt").write_text(
            "fix {}\n".format(len(fixes)), encoding="utf-8", newline="\n")
    sessions.then["--fix"] = change


def test_a_fix_that_changes_nothing_gives_a_suite_step_that_runs_no_check(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step suite failed check suite-green" in said(ran)
    assert len(runner.started("dotnet")) == 2


def test_a_suite_step_that_ran_no_check_reports_the_earlier_red_output(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert suite_output(loop).count("a test failed") == 3


def test_a_check_red_again_with_no_run_names_the_earlier_red_on_the_same_inputs(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert ("dotnet test Skillworks.slnx did not run, because it went red on the same inputs at "
            "this ticket's Suite step before") in suite_output(loop)


def test_a_fix_that_changes_a_red_check_s_inputs_runs_it_again(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    given_a_fix_that_changes_the_work(loop, sessions)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(runner.started("dotnet")) == 4


def test_a_kept_red_is_gone_when_the_loop_is_run_again(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_every_run(runner)
    loop.run(SPEC)
    before = len(runner.started("dotnet"))

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(runner.started("dotnet")) > before


# The second ticket takes away what the first one's fix wrote, so it has the inputs that went red.
def test_a_new_ticket_runs_a_check_that_was_red_on_the_ticket_before(loop, runner):
    tracker = given_the_tracker_holds(loop, TWO_OPEN_TICKETS)
    sessions = given_sessions_that_report(loop)
    runner.refuse(SOLUTION, "the first ticket failed", times=1)
    sessions.then["implement 168 --fix"] = lambda: (Path(runner.where) / "fixed.txt").write_text(
        "fixed\n", encoding="utf-8", newline="\n") if runner.started("dotnet") else None
    sessions.then[FINISH] = all_of(committed(runner), closed(tracker))
    sessions.then["implement 169 --stop-after-tests"] = all_of(
        lambda: (Path(runner.where) / "fixed.txt").unlink(),
        lambda: runner.refuse(SOLUTION, "the second ticket failed", times=1))

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "the second ticket failed" in (loop.records() / "ticket-169-suite.out").read_text(
        encoding="utf-8")


# --- the passing suite reaching the finishing step ---------------------------

def finish_prompt(runner):
    return prompt_asking(runner, "/skillworks:implement 168 --finish")


def test_the_finishing_step_is_handed_the_output_of_the_suite_that_passed(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "the solution passed" in finish_prompt(runner)


# npm passed on main and ignores the one file the build writes, so a Proof holds it in the worktree.
def test_the_finishing_step_is_handed_the_line_of_each_check_a_proof_held(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_suite_on_the_target(loop, check("dotnet", "test", "Skillworks.slnx"),
                                check("npm", "test", ignores=["built.txt"]))
    earlier = RecordingRunner()
    earlier.stub("dotnet")
    earlier.stub("npm")
    assert Suite(earlier, loop.repo.work).run().passed
    runner.stub("dotnet", says="the solution passed\n")
    runner.stub("npm")
    Sessions(loop.repo, runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "the solution passed" in finish_prompt(runner)
    assert re.search(r"npm test did not run, because Proof [0-9a-f]{12}, made .+, holds its inputs",
                     finish_prompt(runner))
    assert not runner.started("npm")


# The build starts the real command, so the Proof is the one an agent's own run leaves behind.
def test_a_proof_kept_by_skillworks_suite_in_the_build_skips_that_check_in_the_suite_step(
        loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_suite_on_the_target(loop, check("git", "--version"))
    sessions = Sessions(loop.repo, runner)
    agent_ran = []
    sessions.then["--stop-after-tests"] = lambda: agent_ran.append(
        launch("skillworks-suite", where=runner.where))

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert agent_ran[0].status == 0, said(agent_ran[0])
    assert ["git", "--version"] not in runner.calls
    assert re.search(r"git --version did not run, because Proof [0-9a-f]{12}, made .+, holds its "
                     r"inputs", suite_output(loop))


TRIALS_ONLY = "as a Trial, and do not run `skillworks-suite` over the whole Suite."


def test_every_step_session_is_told_to_run_only_trials(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(step_calls(runner)) == 7
    assert all(TRIALS_ONLY in call[-1] for call in step_calls(runner))


def test_no_step_session_is_asked_to_check_its_work_against_the_whole_suite(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert not any("When you check your work against the Suite" in call[-1]
                   for call in step_calls(runner))


def test_the_cut_is_told_to_run_only_trials(loop, runner):
    cut_and_built(loop)

    assert TRIALS_ONLY in prompt_asking(runner, CUT_TICKETS)


def test_the_drift_check_and_the_name_check_are_told_to_run_only_trials(loop, runner):
    drifted(loop, drift_report())

    prompts = prompts_asking(runner, "/skillworks:spec-drift-check") + prompts_asking(runner, NAME_CHECK)
    assert len(prompts) == 2
    assert all(TRIALS_ONLY in prompt for prompt in prompts)


# One step owns the gate, so a Session cannot report a result the driver never saw.
def test_the_finishing_step_is_told_the_driver_ran_the_suite_and_to_run_none(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "The driver ran the whole suite" in finish_prompt(runner)
    assert "run no tests" in finish_prompt(runner)


def test_the_suite_runs_before_the_finishing_step(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert call_at(runner, SOLUTION) < call_at(runner, "/skillworks:implement 168 --finish")


# A flake spends a run, and the run that proved the work is the one the Closing note names.
def test_the_finishing_step_is_handed_the_run_that_passed_and_not_the_one_that_failed(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "the solution passed" in finish_prompt(runner)
    assert "a Span test failed" not in finish_prompt(runner)


def test_the_finishing_step_is_handed_the_name_of_a_check_that_said_nothing(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_checks_that_say(loop, 0, 100, status=0)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert (given_by(finish_prompt(runner), "part-0"), given_by(finish_prompt(runner), "part-1")) == (
        "", lines_to(100))


def test_a_long_green_check_is_cut_to_its_limit_and_says_how_much_is_missing(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_checks_that_say(loop, 50000, status=0)

    ran = loop.run(SPEC)

    assert ran.status == 1
    handed = given_by(finish_prompt(runner), "part-0")
    start, missing, end = MISSING.split(handed)
    assert len(handed) <= 20000
    assert lines_to(50000).startswith(start) and lines_to(50000).endswith(end)
    assert int(missing) == 50000 - len(start) - len(end)


def test_a_green_check_at_its_limit_reaches_the_finishing_step_unchanged(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_checks_that_say(loop, 20000, status=0)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert given_by(finish_prompt(runner), "part-0") == lines_to(20000)


def test_green_checks_past_the_total_are_each_named_and_stay_inside_it(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_checks_that_say(loop, *[30000] * 8, status=0)

    ran = loop.run(SPEC)

    assert ran.status == 1
    lengths = [len(given_by(finish_prompt(runner), "part-{}".format(at))) for at in range(8)]
    assert (min(lengths) > 12400, sum(lengths) <= 100000) == (True, True)


def test_the_finishing_step_is_handed_the_full_path_of_the_file_that_holds_the_whole_output(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_checks_that_say(loop, 150000, status=0)

    ran = loop.run(SPEC)

    assert ran.status == 1
    named = file_named_in(finish_prompt(runner))
    assert named.is_absolute()
    assert lines_to(150000) in named.read_text(encoding="utf-8")


# Every check flakes, because one that passed the first time would leave only its Proof's short line.
def given_a_suite_past_every_limit_whose_checks_all_flake(loop):
    sessions = given_checks_that_say(loop, *[30000] * 8, status=0, runs=2)
    for at in range(8):
        loop.runner.refuse("part-{}".format(at), "a test failed", times=1)
    return sessions


def test_a_suite_past_every_limit_hands_the_finishing_step_every_flake_whole(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_suite_past_every_limit_whose_checks_all_flake(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    kept = {file.as_posix() for file in flake_files(loop, "suite")}
    _, flakes = finish_prompt(runner).split("\n## Flakes\n")
    handed = dict(re.findall(r"^- (part-\d): (.+)$", flakes, re.MULTILINE))
    assert MISSING.search(finish_prompt(runner))
    assert (sorted(handed), set(handed.values())) == (["part-{}".format(at) for at in range(8)], kept)


def test_a_suite_past_every_limit_leaves_the_list_at_the_end_of_the_log_whole(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_a_suite_past_every_limit_whose_checks_all_flake(loop)
    wrote = [opening + " " + "a long reason " * 3000 + "ends here."
             for opening in ("DEPARTS", "CHOSE", "HAND CHECK")]
    given_a_spec_axis_that_says(sessions, *wrote)

    ran = loop.run(SPEC)

    assert ran.status == 1
    header = "LIST  this run wrote 1 Departure, made 1 Choice and named 1 Hand check"
    assert lines_under(loop, header) == ["      #168 spec         " + line for line in wrote]


def test_a_suite_past_every_limit_leaves_every_flake_named_in_the_log_and_the_note(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_suite_past_every_limit_whose_checks_all_flake(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    [note] = tracker.notes
    kept = [file.as_posix() for file in flake_files(loop, "suite")]
    assert len(kept) == 8
    assert all(file in note and file in "\n".join(flake_lines(loop)) for file in kept)


# --- the Denials a stop names -----------------------------------------------

BYPASS = "spec-loop 158 --bypass"

A_DENIED_WRITE = {"tool_name": "Write", "tool_use_id": "toolu_1",
                   "tool_input": {"file_path": ".claude/rules/words.md", "content": "x" * 500}}
A_DENIED_COMMAND = {"tool_name": "Bash", "tool_use_id": "toolu_2",
                     "tool_input": {"command": "rm -rf .claude/worktrees"}}


def given_a_session_that_was_denied(sessions, step, *denials):
    sessions.denials[step] = list(denials)


# The finishing Session never commits here, so every case stops at the finishing step.
def given_a_finish_that_was_denied(sessions, *denials):
    given_a_session_that_was_denied(sessions, "implement", *denials)


def test_a_stop_after_denials_gives_the_way_past_them(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_finish_that_was_denied(given_sessions_that_report(loop), A_DENIED_WRITE)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step finish failed check new-commit" in said(ran)
    assert "Denial" in said(ran)
    assert BYPASS in said(ran)
    assert "SPEC_LOOP_PERMISSION_MODE" not in said(ran)
    assert ticket_worktree_of(loop).as_posix() in said(ran)


def test_a_stop_names_each_denial_by_its_tool_and_the_start_of_its_input(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_finish_that_was_denied(given_sessions_that_report(loop),
                                   A_DENIED_WRITE, A_DENIED_COMMAND)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert 'Write {"file_path": ".claude/rules/words.md"' in said(ran)
    assert 'Bash {"command": "rm -rf .claude/worktrees"}' in said(ran)
    assert "x" * 500 not in said(ran)


def test_the_denials_and_the_way_past_them_reach_the_log_as_well(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_finish_that_was_denied(given_sessions_that_report(loop), A_DENIED_WRITE)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert 'Write {"file_path": ".claude/rules/words.md"' in loop.log()
    assert BYPASS in loop.log()


def test_a_stop_with_no_denials_gives_no_way_past_them(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step finish failed check new-commit" in said(ran)
    assert BYPASS not in said(ran) + loop.log()
    assert "Denial:" not in said(ran) + loop.log()


def test_a_stop_with_an_empty_list_of_denials_gives_no_way_past_them(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_finish_that_was_denied(given_sessions_that_report(loop))

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert BYPASS not in said(ran) + loop.log()


def test_a_stop_with_an_empty_result_gives_no_way_past_denials(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).refuses.add("review-spec")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step spec exited non-zero" in said(ran)
    assert BYPASS not in said(ran) + loop.log()


def test_a_stop_with_a_result_that_is_not_json_gives_no_way_past_denials(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).garbles.add("review-standards")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step standards failed check no-error" in said(ran)
    assert BYPASS not in said(ran) + loop.log()


def test_a_stop_of_the_step_the_driver_runs_itself_gives_no_way_past_denials(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_finish_that_was_denied(given_sessions_that_report(loop), A_DENIED_WRITE)
    given_a_suite_red_on_every_run(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "step suite failed check suite-green" in said(ran)
    assert BYPASS not in said(ran) + loop.log()


# --- the count of Denials each Session result leaves --------------------------

def deny_lines(loop, step):
    lines = [unstamped(line) for line in loop.log().split("\n")]
    return [line for line in lines if line.split()[0:1] == ["DENY"] and line.split()[2] == step]


def lines_under(loop, line):
    lines = loop.log().split("\n")
    at = [unstamped(each) for each in lines].index(line)
    under = []
    for each in lines[at + 1:]:
        if not each or re.match(STAMP, each):
            break
        under.append(each)
    return under


def a_denied_command(n):
    return {"tool_name": "Bash", "tool_use_id": "toolu_{}".format(n),
            "tool_input": {"command": "echo {}".format(n)}}


def test_a_step_that_passed_leaves_its_count_of_denials_and_each_denial_in_the_log(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_session_that_was_denied(given_sessions_that_report(loop), "review-standards",
                                    A_DENIED_COMMAND)

    loop.run(SPEC)

    assert ('DENY  #168 standards    1 Denial\n'
            '      Denial: Bash {"command": "rm -rf .claude/worktrees"}\n') in loop.log()


def test_a_result_with_no_denials_still_leaves_its_count_of_0(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert deny_lines(loop, "spec") == ["DENY  #168 spec         0 Denials"]


def test_a_result_with_more_than_three_denials_lists_the_first_three(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_session_that_was_denied(given_sessions_that_report(loop), "review-standards",
                                    *[a_denied_command(n) for n in range(1, 5)])

    loop.run(SPEC)

    assert lines_under(loop, "DENY  #168 standards    4 Denials, and the first 3 follow") == [
        '      Denial: Bash {"command": "echo 1"}',
        '      Denial: Bash {"command": "echo 2"}',
        '      Denial: Bash {"command": "echo 3"}']


def test_the_conflict_session_of_the_landing_leaves_its_count_of_denials(loop):
    given_a_run_that_reaches_a_landing_conflict(loop)

    loop.run(SPEC)

    assert deny_lines(loop, "resolve") == ["DENY  #168 resolve      0 Denials"]


def test_a_nudged_step_leaves_a_count_of_denials_for_each_result(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(
        given_sessions_that_report(loop), "standards", "## Standards. Nothing found.")

    loop.run(SPEC)

    assert len(deny_lines(loop, "standards")) == 2


def test_the_suite_step_leaves_no_count_of_denials(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert deny_lines(loop, "suite") == []


def test_the_cut_leaves_its_count_of_denials(loop):
    tracker = given_the_tracker_holds(loop, ())
    given_a_cut_that_files(given_sessions_that_report(loop), tracker, ONE_OPEN_TICKET)

    loop.run(SPEC)

    assert "DENY  spec #158 cut          0 Denials\n" in loop.log()


def test_the_drift_check_leaves_its_count_of_denials(loop):
    drifted(loop, drift_report(), A_DENIED_WRITE)

    assert "DENY  spec #158 drift-check  1 Denial\n      Denial: Write" in loop.log()


def test_the_name_check_leaves_its_count_of_denials(loop):
    named_back(loop, NO_RENAMES)

    assert "DENY  spec #158 name-check   0 Denials\n" in loop.log()


# --- the Choices and Hand checks a Session names ------------------------------

# Written out from the spec, so the words a Session reads cannot drift with the driver's.
BLOCKED_ONLY_WHEN = (
    "Begin your report with a line that starts with `BLOCKED` only when you cannot do the work: a "
    "tool call was denied and no allowed way exists, or the ticket has nothing left to build.")

TOLD_TO_BUILD = (
    "Nobody will answer a question in this loop. A Choice is only for what the ticket and the spec "
    "leave open. A point either of them names is not open, and a part that only touches the point "
    "does not open it. Where they leave more than one way open, pick one that your step allows and "
    "carry on, and write one line that starts with `CHOSE`, with what you chose and why. Where two "
    "parts that both name one point disagree, take the stricter one and carry on, and write one "
    "line that starts with `DEPARTS`, naming both parts and why. A question the ticket tells you to "
    "ask a person is a Choice: answer it, and write a `CHOSE` line. Where a check needs a real "
    "device such as a printer or a phone, a real outside account or service, or a person's eyes on "
    "the screen or the page, carry on, and write one line that starts with `HAND CHECK`, with the "
    "check and how a person runs it. No Session has those three things, and nothing else is a Hand "
    "check. The Suite is never one, because the driver runs it. A question to a person is never "
    "one, because it is a Choice. " + BLOCKED_ONLY_WHEN)

TOLD_TO_JUDGE = (
    "Nobody will answer a question in this loop. Where the change differs from the ticket or the "
    "spec, a review reports a finding and a check gives a Verdict. Write no line that starts with "
    "`CHOSE`, `DEPARTS` or `HAND CHECK`. " + BLOCKED_ONLY_WHEN)

TOLD_TO_FINISH = (
    "Nobody will answer a question in this loop. A question the ticket puts to a person never "
    "keeps the ticket open: the build answered it, so close the ticket, and put the question and "
    "the build's answer in the Closing note. Where you find a fault you may not fix, carry on, and "
    "write one line that starts with `DEPARTS`, with the fault and why you may not fix it. Write no "
    "line that starts with `CHOSE` or `HAND CHECK`. " + BLOCKED_ONLY_WHEN)

FIX_HANDED = (
    "The build wrote each line below for this ticket, and the list at the end of the run already "
    "holds it. Write a line that starts with `CHOSE`, `DEPARTS` or `HAND CHECK` only for a Choice, "
    "a Departure or a Hand check that is not below.")

SPEC_HANDED = (
    "The build wrote each `DEPARTS` line below for this ticket. Judge each one as your axis file "
    "says under Judging a Departure.")

LEFT_OUT_HANDED = (
    "The build wrote each `CHOSE` line below for this ticket. Judge each one as your axis file says "
    "where it walks the Reusables.")

DRIFT_HANDED = (
    "A build of this spec wrote each `DEPARTS` line below, in this run or an earlier one. Judge each "
    "one as the skill says under Judging a Departure.")

A_CHOICE = "CHOSE the short name, because the glossary holds it."
A_HAND_CHECK = "HAND CHECK open the page in a browser and read its heading."
A_DEPARTURE = ("DEPARTS the ticket turns down a quantity below 1 and decision 5 leaves out a 0, so I "
               "took the ticket's, the stricter.")


def last_stamped(loop):
    return unstamped([line for line in loop.log().split("\n") if re.match(STAMP, line)][-1])


def given_a_spec_axis_that_says(sessions, *lines):
    sessions.says["review-spec"] = "\n".join(("## Spec. Nothing found.",) + lines)


def cut_and_built(loop):
    tracker = given_the_tracker_holds(loop, ())
    given_a_cut_that_files(given_sessions_that_report(loop), tracker, ONE_OPEN_TICKET)
    loop.run(SPEC)


def test_the_build_fix_and_the_cut_are_told_the_words_for_a_step_that_builds(loop, runner):
    cut_and_built(loop)

    prompts = [prompt_asking(runner, "/skillworks:implement 168 --stop-after-tests"),
               prompt_asking(runner, "/skillworks:implement 168 --fix"),
               prompt_asking(runner, CUT_TICKETS)]
    assert all(TOLD_TO_BUILD in prompt for prompt in prompts)


def test_the_cut_is_told_to_skip_the_approval_questions_after_the_words_for_a_step_that_builds(
        loop, runner):
    cut_and_built(loop)

    assert prompt_asking(runner, CUT_TICKETS).endswith(
        TOLD_TO_BUILD + "\n\nSkip the approval questions. End with the breakdown you showed, as your last "
        "message, so the loop log holds it.")


def test_each_review_and_the_sweep_are_told_only_the_words_for_a_step_that_judges(loop, runner):
    cut_and_built(loop)

    prompts = (prompts_asking(runner, "/skillworks:review-")
               + prompts_asking(runner, "/skillworks:comment-sweep"))
    assert len(prompts) == 4
    assert all(prompt.endswith(TOLD_TO_JUDGE) and "Choice" not in prompt for prompt in prompts)


def test_the_drift_check_and_the_name_check_are_told_only_the_words_for_a_step_that_judges(
        loop, runner):
    drifted(loop, drift_report())

    prompts = prompts_asking(runner, "/skillworks:spec-drift-check") + prompts_asking(runner, NAME_CHECK)
    assert len(prompts) == 2
    assert all(prompt.endswith(TOLD_TO_JUDGE) and "Choice" not in prompt for prompt in prompts)


def test_finishing_is_told_a_question_never_keeps_the_ticket_open_and_a_fault_is_a_departure(
        loop, runner):
    cut_and_built(loop)

    finished = prompt_asking(runner, "/skillworks:implement 168 --finish")
    assert TOLD_TO_FINISH in finished and TOLD_TO_BUILD not in finished and TOLD_TO_JUDGE not in finished


def test_the_dry_run_prints_each_set_of_words_beside_the_steps_that_get_it(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ("  each Session above is told, after its command\n"
            "    build, fix, cut:\n    " + TOLD_TO_BUILD + "\n"
            "    standards, spec, architecture, sweep, deepening-check, simplify-check, drift-check, drift-re-check, "
            "name-check, name-re-check:\n"
            "    " + TOLD_TO_JUDGE + "\n"
            "    finish:\n    " + TOLD_TO_FINISH + "\n") in ran.out


def test_a_choice_a_session_made_reaches_the_log_with_its_ticket_and_its_step(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_spec_axis_that_says(given_sessions_that_report(loop), A_CHOICE)

    loop.run(SPEC)

    assert "CHOSE #168 spec         " + A_CHOICE + "\n" in loop.log()


def test_a_hand_check_a_session_named_reaches_the_log_with_its_ticket_and_its_step(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_spec_axis_that_says(given_sessions_that_report(loop), A_HAND_CHECK)

    loop.run(SPEC)

    assert "HAND  #168 spec         " + A_HAND_CHECK + "\n" in loop.log()


def test_a_choice_a_check_session_made_reaches_the_log_with_the_check(loop):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.says["spec-name-check"] = "Recorded.\n" + A_CHOICE
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.name_report = NO_RENAMES

    loop.run(SPEC)

    assert "CHOSE spec #158 name-check   " + A_CHOICE + "\n" in loop.log()


def test_a_choice_that_does_not_open_its_line_is_not_read(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_spec_axis_that_says(given_sessions_that_report(loop), "I " + A_CHOICE)

    loop.run(SPEC)

    assert not any(unstamped(line).startswith("CHOSE") for line in loop.log().split("\n"))


def test_a_departure_a_session_wrote_reaches_the_log_with_its_ticket_and_its_step(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_spec_axis_that_says(given_sessions_that_report(loop), A_DEPARTURE)

    loop.run(SPEC)

    assert "DEPRT #168 spec         " + A_DEPARTURE + "\n" in loop.log()


def test_a_departure_that_does_not_open_its_line_is_not_read(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_spec_axis_that_says(given_sessions_that_report(loop), "I " + A_DEPARTURE)

    loop.run(SPEC)

    assert not any(unstamped(line).startswith("DEPRT") for line in loop.log().split("\n"))


def test_a_stop_ends_the_log_with_every_departure_first_then_the_choices_then_the_hand_checks(
        loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    given_a_spec_axis_that_says(sessions, A_CHOICE, A_HAND_CHECK, A_DEPARTURE)
    sessions.says["review-architecture"] = "## Architecture. Nothing found.\n" + A_CHOICE

    ran = loop.run(SPEC)

    assert ran.status == 1
    header = "LIST  this run wrote 1 Departure, made 2 Choices and named 1 Hand check"
    assert last_stamped(loop) == header
    assert lines_under(loop, header) == [
        "      #168 spec         " + A_DEPARTURE,
        "      #168 spec         " + A_CHOICE,
        "      #168 architecture " + A_CHOICE,
        "      #168 spec         " + A_HAND_CHECK]


def test_a_clean_finish_ends_the_log_with_every_choice_and_hand_check_of_the_run(loop):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.says["spec-drift-check"] = "Recorded.\n" + A_HAND_CHECK
    sessions.says["spec-name-check"] = "Recorded.\n" + A_CHOICE
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.drift_report = drift_report()

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    header = "LIST  this run wrote 0 Departures, made 1 Choice and named 1 Hand check"
    assert last_stamped(loop) == header
    assert lines_under(loop, header) == [
        "      spec #158 name-check   " + A_CHOICE,
        "      spec #158 drift-check  " + A_HAND_CHECK]


def test_the_fix_is_handed_the_lines_the_build_wrote_and_told_to_write_only_a_new_one(
        loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = "\n".join(
        ("Built.", A_CHOICE, A_DEPARTURE, A_HAND_CHECK))

    loop.run(SPEC)

    assert prompt_asking(runner, "/skillworks:implement 168 --fix").endswith(
        "\n\n## The build wrote these lines\n\n" + FIX_HANDED + "\n\n"
        + "\n".join((A_CHOICE, A_DEPARTURE, A_HAND_CHECK)) + "\n")


def test_the_fix_is_handed_no_line_the_build_of_another_ticket_wrote(loop, runner):
    tracker = given_the_tracker_holds(loop, TWO_OPEN_TICKETS)
    sessions = given_sessions_that_report(loop)
    sessions.says["implement"] = "Built.\n" + A_CHOICE
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))

    def build_169():
        (Path(loop.runner.where) / "built-169.txt").write_text("built\n", encoding="utf-8")
        sessions.says["implement"] = "Built."
    sessions.then["implement 169 --stop-after-tests"] = build_169

    loop.run(SPEC)

    fixed = prompt_asking(runner, "/skillworks:implement 169 --fix")
    assert fixed != "" and A_CHOICE not in fixed


def test_the_spec_review_is_handed_the_departures_the_build_wrote(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = "\n".join(
        ("Built.", A_CHOICE, A_DEPARTURE, A_HAND_CHECK))

    loop.run(SPEC)

    assert prompt_asking(runner, "/skillworks:review-spec 168").endswith(
        "\n\n## The build wrote these Departures\n\n" + SPEC_HANDED + "\n\n" + A_DEPARTURE + "\n")


A_REUSABLE_LEFT_OUT = ("CHOSE to leave out the Reusable `LocalDate`, because it shows a day and the ticket "
                       "needs a time span.")


def test_the_spec_review_is_handed_the_reason_for_each_reusable_the_build_left_out_and_no_other_choice(
        loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = "\n".join(
        ("Built.", A_CHOICE, A_REUSABLE_LEFT_OUT, A_HAND_CHECK))

    loop.run(SPEC)

    review = prompt_asking(runner, "/skillworks:review-spec 168")
    assert review.endswith(
        "\n\n## The Reusables the build left out\n\n" + LEFT_OUT_HANDED + "\n\n" + A_REUSABLE_LEFT_OUT + "\n")
    assert A_CHOICE not in review


def test_the_standards_and_architecture_reviews_are_handed_no_departure(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = "Built.\n" + A_DEPARTURE

    loop.run(SPEC)

    reviews = [prompt_asking(runner, "/skillworks:review-" + axis + " 168")
               for axis in ("standards", "architecture")]
    assert all(review != "" and A_DEPARTURE not in review for review in reviews)


ANOTHER_DEPARTURE = ("DEPARTS the ticket keeps the old column and decision 2 drops it, so I took "
                     "decision 2's, the stricter.")


def handed_departures(*departures):
    return "\n\n## The builds wrote these Departures\n\n{}\n\n{}\n".format(
        DRIFT_HANDED, "\n".join(departures))


def test_the_drift_check_is_handed_the_departures_every_build_of_the_spec_wrote_and_no_other_steps_lines(
        loop, runner):
    tracker = given_the_tracker_holds(loop, TWO_OPEN_TICKETS)
    sessions = given_sessions_that_report(loop)
    sessions.says["implement"] = "Built.\n" + A_DEPARTURE
    given_a_spec_axis_that_says(sessions, "DEPARTS the spec review would have taken the looser.")
    given_a_filed_ticket_that_lands(loop, tracker, sessions, "169")
    sessions.then[FINISH] = all_of(
        committed(loop.runner), closed(tracker),
        lambda: sessions.says.update({"implement": "Built.\n" + ANOTHER_DEPARTURE}))

    loop.run(SPEC)

    assert prompts_asking(runner, "/skillworks:spec-drift-check")[0].endswith(
        handed_departures(A_DEPARTURE, ANOTHER_DEPARTURE))


def test_a_departure_a_build_wrote_in_an_earlier_run_on_the_spec_reaches_the_drift_check(
        loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.says["implement"] = "Built.\n" + A_DEPARTURE
    sessions.says["review-spec"] = A_BLOCKED
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    loop.run(SPEC)
    sessions.says["implement"] = "Built."
    del sessions.says["review-spec"]

    loop.run(SPEC)

    assert prompts_asking(runner, "/skillworks:spec-drift-check")[0].endswith(
        handed_departures(A_DEPARTURE))


def test_the_reading_a_run_page_says_the_list_shows_each_line_once():
    page = " ".join((ROOT / READING_A_RUN_PAGE).read_text(encoding="utf-8").split())

    assert "The list shows each Choice, Departure and Hand check once" in page


def test_a_run_with_no_departure_no_choice_and_no_hand_check_writes_no_list(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "LIST" not in loop.log()


# --- the Blocked stop ---------------------------------------------------------

A_BLOCKED = "BLOCKED .claude/settings.json: the write was refused as a sensitive file."


def stop_lines(loop):
    return [unstamped(line) for line in loop.log().split("\n")
            if unstamped(line).startswith("STOP ")]


def test_a_blocked_build_stops_the_loop_at_the_build_with_no_nudge(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = "\n" + A_BLOCKED + "\nThe rest."

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert stop_lines(loop) == ["STOP  #168 step build is Blocked: " + A_BLOCKED]
    assert nudge_lines(loop) == []
    assert len(step_calls(runner)) == 1


def test_a_blocked_answer_to_a_nudge_stops_the_loop_with_no_second_nudge(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "standards", A_BLOCKED)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(nudge_calls(runner)) == 1
    assert stop_lines(loop) == ["STOP  #168 step standards is Blocked: " + A_BLOCKED]


def test_a_blocked_stop_names_each_denial_and_the_way_past_them(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.says["review-spec"] = A_BLOCKED
    given_a_session_that_was_denied(sessions, "review-spec", A_DENIED_WRITE, A_DENIED_COMMAND)

    loop.run(SPEC)

    assert lines_under(loop, "STOP  #168 step spec is Blocked: " + A_BLOCKED)[1:] == [
        '      Denial: Write {"file_path": ".claude/rules/words.md", "content": "' + "x" * 28 + "...",
        '      Denial: Bash {"command": "rm -rf .claude/worktrees"}',
        "      If one of these Denials stopped the loop, rerun with " + BYPASS]


def test_a_result_that_holds_blocked_below_its_first_line_is_not_blocked(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_spec_axis_that_says(given_sessions_that_report(loop), A_BLOCKED)

    loop.run(SPEC)

    assert call_asking(runner, "/skillworks:implement 168 --fix") is not None


def test_a_blocked_session_that_errored_still_fails_its_check(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.says["review-spec"] = A_BLOCKED
    sessions.errors.add("review-spec")

    ran = loop.run(SPEC)

    assert "FAIL  #168 step spec failed check no-error" in said(ran)


def test_a_blocked_finish_that_closed_its_ticket_reopens_it(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker),
                                   lambda: sessions.says.update(implement=A_BLOCKED))

    loop.run(SPEC)

    assert "#168 is open again, so a rerun starts from it" in loop.log()


def test_a_blocked_drift_check_stops_the_loop_before_the_name_check(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_sessions_that_report(loop).says["spec-drift-check"] = A_BLOCKED
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.drift_report = drift_report()

    loop.run(SPEC)

    assert prompts_asking(runner, NAME_CHECK) == []
    assert stop_lines(loop)[0] == "STOP  spec #158 drift-check is Blocked: " + A_BLOCKED


# --- an error the driver did not expect --------------------------------------

UNEXPECTED = "the runner broke"

UNEXPECTED_FAIL = ("FAIL  the driver met an error it did not expect, RuntimeError: " + UNEXPECTED
                   + ". The traceback is above in ")


def raising(error):
    def throw():
        raise error
    return throw


def given_an_error_after_finish_closed_the_ticket(loop, error=None):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.says["review-spec"] = "## Spec. Nothing found.\nCHOSE the shorter name"
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker),
                                   raising(error or RuntimeError(UNEXPECTED)))
    return tracker


def test_an_error_the_driver_did_not_expect_after_finish_opens_the_ticket_again(loop):
    tracker = given_an_error_after_finish_closed_the_ticket(loop)

    loop.run(SPEC)

    assert "168" not in tracker.closed


def test_an_error_the_driver_did_not_expect_ends_the_log_on_a_fail_line_and_the_list(loop):
    given_an_error_after_finish_closed_the_ticket(loop)

    loop.run(SPEC)

    *_, fail, listed, choice = [unstamped(line) for line in loop.log().rstrip("\n").split("\n")]
    assert (fail.startswith(UNEXPECTED_FAIL), fail.endswith("loop.log. Rerun with: spec-loop 158"),
            listed, choice) == (
        True, True, "LIST  this run wrote 0 Departures, made 1 Choice and named 0 Hand checks",
        "      #168 spec         CHOSE the shorter name")


def test_an_error_the_driver_did_not_expect_exits_with_status_1(loop):
    given_an_error_after_finish_closed_the_ticket(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1


def test_an_error_the_driver_did_not_expect_puts_its_traceback_in_the_log_and_on_stderr(loop):
    given_an_error_after_finish_closed_the_ticket(loop)

    ran = loop.run(SPEC)

    traceback_end = "RuntimeError: " + UNEXPECTED + "\n"
    assert [("Traceback (most recent call last):" in held and traceback_end in held)
            for held in (loop.log(), ran.err)] == [True, True]


def test_an_error_the_driver_did_not_expect_starts_no_full_run(loop):
    tracker = given_the_tracker_holds(loop, TWO_OPEN_TICKETS)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    # The first build's file has landed by then, so the second build writes one of its own.
    sessions.then["implement 169 --stop-after-tests"] = lambda: (
        Path(loop.runner.where) / "built-169.txt").write_text("built\n", encoding="utf-8")
    sessions.then["implement 169 --finish"] = all_of(
        committed(loop.runner, "169"), closed(tracker, "169"), raising(RuntimeError(UNEXPECTED)))

    loop.run(SPEC)

    assert full_run_calls(loop, "dotnet") == []


def test_ctrl_c_after_finish_opens_the_ticket_again(loop):
    tracker = given_an_error_after_finish_closed_the_ticket(loop, KeyboardInterrupt())

    with pytest.raises(KeyboardInterrupt):
        loop.run(SPEC)

    assert "168" not in tracker.closed


def test_a_reopen_that_fails_leaves_the_first_error_in_view(loop):
    tracker = given_an_error_after_finish_closed_the_ticket(loop)

    def answer():
        if loop.runner.calls[-1][1:3] == ["issue", "reopen"]:
            raise OSError("gh went away")
        return tracker.answer()
    loop.runner.stub("gh", does=answer)

    ran = loop.run(SPEC)

    assert UNEXPECTED_FAIL in said(ran)


# --- the Parent each Session names -------------------------------------------

PARENT = "skillworks.parent.session.id=parent-session"


def changes_given_to_sessions(runner):
    return [call.env or {} for call in runner.made if call.args[0] == "claude"]


def test_every_step_session_names_the_session_that_started_the_driver(loop, runner, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "parent-session")
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    asked = [call[-1].split()[0] for call in step_calls(runner)]
    assert asked == ["/skillworks:" + name for name in (
        "implement", "review-standards", "review-spec", "review-architecture",
        "implement", "comment-sweep", "implement")]
    for changes in changes_given_to_sessions(runner):
        assert changes.get("OTEL_RESOURCE_ATTRIBUTES") == PARENT


def test_the_drift_session_names_the_session_that_started_the_driver(loop, runner, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "parent-session")
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)

    loop.run(SPEC)

    assert call_asking(runner, "/skillworks:spec-drift-check") is not None
    assert changes_given_to_sessions(runner)[-1].get("OTEL_RESOURCE_ATTRIBUTES") == PARENT


# --- the Ticket trailer each Session is handed -------------------------------

# The Plugin's hook reads this name, so it is written out here and not imported from the driver.
TICKET_VARIABLE = "SKILLWORKS_TICKET"


def trailers_handed(runner, mark):
    return [(call.env or {}).get(TICKET_VARIABLE, "unset") for call in runner.made
            if call.args[0] == "claude" and call.stdin.startswith(mark)]


def trailers_handed_for(runner, ticket):
    return [(call.env or {}).get(TICKET_VARIABLE) for call in runner.made
            if call.args[0] == "claude" and call.stdin.split()[1:2] == [ticket]]


# The one a developer's shell set is taken away and not left, so a Session names no ticket by accident.
def handed_no_trailer(runner, mark):
    handed = trailers_handed(runner, mark)
    return bool(handed) and all(trailer is None for trailer in handed)


def test_every_step_session_is_handed_its_ticket_trailer(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    handed = trailers_handed(runner, "/")
    assert len(handed) == 7
    assert set(handed) == {"#168"}


def test_every_nudge_is_handed_the_trailer_of_the_ticket_it_works_on(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(given_sessions_that_report(loop), "spec")

    loop.run(SPEC)

    nudged = [(call.env or {}).get(TICKET_VARIABLE) for call in runner.made
              if call.args[0] == "claude" and not call.stdin.startswith("/")]
    assert nudged
    assert set(nudged) == {"#168"}


# The Plugin's SessionStart hook reads this name, and pulls no Steering in a Session that carries it.
LOOP_SESSION_VARIABLE = "SKILLWORKS_LOOP_SESSION"


def test_every_session_of_a_run_is_handed_the_mark_that_stops_its_steering_pull(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    marks = [(call.env or {}).get(LOOP_SESSION_VARIABLE) for call in runner.made if call.args[0] == "claude"]
    assert marks and set(marks) == {"1"}


def test_the_cut_is_handed_no_ticket_trailer(loop, runner, monkeypatch):
    monkeypatch.setenv(TICKET_VARIABLE, "#1")
    tracker = given_the_tracker_holds(loop, ())
    given_a_cut_that_files(given_sessions_that_report(loop), tracker, ONE_OPEN_TICKET)

    loop.run(SPEC)

    assert handed_no_trailer(runner, CUT_TICKETS)


def test_the_drift_check_is_handed_no_ticket_trailer(loop, runner, monkeypatch):
    monkeypatch.setenv(TICKET_VARIABLE, "#1")
    ran = drifted_in_a_round(loop, drift_report(S2="Missing"), verdicts_alone(S2="Done"))

    assert ran.status == 0, said(ran)
    assert handed_no_trailer(runner, "/skillworks:spec-drift-check")


def test_the_gap_ticket_s_sessions_are_handed_its_trailer(loop, runner):
    ran = drifted_in_a_round(loop, drift_report(S2="Missing"), verdicts_alone(S2="Done"))

    assert ran.status == 0, said(ran)
    assert set(trailers_handed_for(runner, GAP_TICKET)) == {"#" + GAP_TICKET}


# --- the Build helpers of the builds a Session starts --------------------------

def given_build_helpers(top, answer):
    path = Path(top) / "docs" / "skillworks" / "loop.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    held["build-helpers"] = answer
    path.write_text(json.dumps(held), encoding="utf-8", newline="\n")


def given_a_run_that_starts_every_kind_of_session(loop):
    tracker = given_the_tracker_holds(loop, ())
    sessions = given_sessions_that_report(loop)
    given_a_cut_that_files(sessions, tracker, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(sessions, "spec", "## Spec. Nothing found.")
    sessions.then[FINISH] = all_of(
        committed(loop.runner), closed(tracker),
        lambda: loop.repo.push_from_elsewhere("built.txt", "theirs", "Somebody else's built"))

    def resolve():
        (Path(loop.runner.where) / "built.txt").write_text("both\n", encoding="utf-8", newline="\n")
        git(loop.runner.where, "add", "built.txt")
    sessions.then[RESOLVE] = resolve


# A name handed as None is kept, because that takes the developer's own value away.
def build_helpers_handed(runner):
    return [(call.stdin.split()[0] if call.stdin.startswith("/") else "a Nudge",
             {name: value for name, value in (call.env or {}).items() if name in CLOSING})
            for call in runner.made if call.args[0] == "claude" and call.args[1:2] != ["plugin"]]


EVERY_KIND_OF_SESSION = {
    CUT_TICKETS, "/skillworks:implement", "/skillworks:review-standards", "/skillworks:review-spec",
    "a Nudge", "/skillworks:review-architecture", "/skillworks:comment-sweep",
    "/skillworks:resolve-conflict", *JUDGES}


@pytest.mark.parametrize("answer, handed", [("close", CLOSING), ("keep", {})])
def test_every_session_of_a_run_is_handed_what_the_team_s_build_helpers_answer_asks_for(
        loop, runner, answer, handed):
    given_build_helpers(loop.repo.work, answer)
    given_a_run_that_starts_every_kind_of_session(loop)

    ran = loop.run(SPEC)

    given = {(kind, frozenset(changes.items())) for kind, changes in build_helpers_handed(runner)}
    assert given == {(kind, frozenset(handed.items())) for kind in EVERY_KIND_OF_SESSION}, said(ran)


def every_session_was_handed(runner, changes):
    handed = build_helpers_handed(runner)
    return bool(handed) and all(each == changes for _, each in handed)


@pytest.mark.parametrize("answer", [None, "open", True], ids=["no key", "unknown word", "not a word"])
def test_an_answer_that_is_not_keep_closes_the_build_helpers_of_every_session(loop, runner, answer):
    if answer is not None:
        given_build_helpers(loop.repo.work, answer)
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert every_session_was_handed(runner, CLOSING)


# The real Runner settles what a program is given, so a program it starts reads what a build would.
@pytest.mark.parametrize("answer, read", [("close", "1 false\n"), ("keep", "0 true\n")])
def test_the_team_s_close_wins_over_the_developer_s_own_value_in_a_session_and_its_keep_leaves_it(
        loop, runner, monkeypatch, answer, read):
    monkeypatch.setenv("MSBUILDDISABLENODEREUSE", "0")
    monkeypatch.setenv("UseSharedCompilation", "true")
    given_build_helpers(loop.repo.work, answer)
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert {Subprocess().run([sys.executable, "-c", SAYS_BUILD_HELPERS], env=changes).out
            for changes in changes_given_to_sessions(runner)} == {read}


def test_under_sidecar_steering_the_sidecar_s_build_helpers_answer_reaches_every_session(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)
    given_build_helpers(SteeringRepo(loop).sidecar, "keep")

    loop.run(SPEC)

    assert every_session_was_handed(runner, {})


def test_closing_the_build_helpers_changes_nothing_else_in_a_session_s_environment(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert changes_given_to_sessions(runner)[0] == {
        "CLAUDECODE": None, "BASH_DEFAULT_TIMEOUT_MS": FORTY_FIVE_MINUTES_MS,
        "BASH_MAX_TIMEOUT_MS": FORTY_FIVE_MINUTES_MS, TICKET_VARIABLE: "#168",
        LOOP_SESSION_VARIABLE: "1", **CLOSING}


# --- the spec's commits --------------------------------------------------------

# A run resumed after its one ticket Landed, so the checks find a commit of the spec to read.
def given_the_closed_ticket_landed_after_the_base(loop):
    held = loop.records() / "base.sha"
    held.parent.mkdir(parents=True, exist_ok=True)
    held.write_text(git(loop.repo.work, "rev-parse", "origin/" + loop.repo.target),
                    encoding="utf-8", newline="\n")
    loop.repo.push_from_elsewhere("landed.txt", "landed",
                                  "Already done\n\nTicket: #" + ONE_CLOSED_TICKET[0][0])


def given_a_hand_commit_while_168_is_reviewed(loop, sessions):
    sessions.then["review-standards 168"] = lambda: loop.repo.push_from_elsewhere(
        "hand.txt", "hand", "A hand fix with no trailer")


def test_the_log_says_how_many_commits_the_drift_check_reads_and_leaves_out(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    given_a_filed_ticket_that_lands(loop, tracker, sessions, "168")
    given_a_hand_commit_while_168_is_reviewed(loop, sessions)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    log = loop.log()
    line = ("SCOPE the drift check reads 1 commit of spec #{}, and leaves out 1 other commit after "
            "the base commit\n").format(SPEC)
    assert line in log
    assert log.index(line) < log.index("drift-check all tickets closed")


def test_the_re_check_and_the_name_check_each_say_they_read_the_gap_ticket_s_commit_too(loop):
    ran = drifted_in_a_round(loop, drift_report(S2="Missing"), verdicts_alone(S2="Done"))

    assert ran.status == 0, said(ran)
    log = loop.log()
    scope = ("SCOPE the {} reads {} of spec #" + SPEC + ", and leaves out 0 other commits after the "
             "base commit\n")
    assert log.index(scope.format("drift re-check", "2 commits")) < log.index(
        "drift-re-check the Gap ticket is closed")
    assert log.index(scope.format("Name check", "2 commits")) < log.index("name-check checking")


def test_a_spec_with_no_commit_after_the_base_stops_before_any_check_and_stays_open(loop, runner):
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert ("STOP  spec #{} has no commit after the base commit {} whose Ticket: trailer names one "
            "of its tickets").format(SPEC, base_of(loop)) in loop.log()
    assert [call for call in session_calls(runner) if call[-1].startswith(JUDGES)] == []
    assert "END" not in loop.log()


def test_a_closed_ticket_with_no_commit_after_the_base_is_named_with_a_reopen_and_a_rerun(loop):
    given_the_tracker_holds(loop, (("161", "closed", "TICKET: Already done"),
                                   ("162", "closed", "TICKET: Closed with no Landing")))
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ("STOP  spec #{} has no commit after the base commit {} whose Ticket: trailer names one "
            "of its tickets. #161 and #162 are closed with no Landed commit. Reopen each one, "
            "then rerun with: spec-loop {}").format(SPEC, base_of(loop), SPEC) in loop.log(), said(ran)


def test_the_drift_report_the_session_posted_on_the_spec_is_read_back(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.drift_report = drift_report()

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert (loop.records() / "drift-check.md").read_text(encoding="utf-8") == (
        drift_report().removeprefix("## Drift report\n\n"))
    assert "drift-check the report is recorded on spec #{}".format(SPEC) in ran.out


# --- the count ---------------------------------------------------------------

def drifted(loop, report, *denials):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_a_session_that_was_denied(given_sessions_that_report(loop), "spec-drift-check", *denials)
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.drift_report = report
    return loop.run(SPEC)


def test_every_verdict_done_or_in_step_ends_the_run_and_says_what_was_counted(loop):
    ran = drifted(loop, drift_report())

    assert ran.status == 0, said(ran)
    assert "COUNT the spec holds 5 items, and the drift report gives 5 Verdicts" in loop.log()
    assert "STOP" not in loop.log()
    assert "END   spec #{}".format(SPEC) in loop.log()


def test_a_verdict_for_an_item_the_spec_does_not_hold_is_warned_of_and_stops_nothing(loop):
    ran = drifted(loop, drift_report("S9: Missing. Nothing."))

    assert ran.status == 0, said(ran)
    assert ("WARN  the drift report judges S9, which spec #{} does not hold, so its Verdict is "
            "not counted").format(SPEC) in loop.log()
    assert "END   spec #{}".format(SPEC) in loop.log()


def test_a_report_with_no_verdicts_list_stops_the_loop(loop):
    ran = drifted(loop, "## Drift report\n\nNothing drifted.\n")

    assert ran.status == 1
    assert ("STOP  the drift report on spec #{} holds no ### Verdicts list, so nothing was "
            "counted").format(SPEC) in loop.log()
    assert "COUNT" not in loop.log()
    assert "END" not in loop.log()


def test_a_spec_whose_last_comment_is_no_drift_report_stops_the_loop(loop):
    ran = drifted(loop, "Looks good to me.\n")

    assert ran.status == 1
    assert ("STOP  the drift check recorded no report on spec #{}, so nothing was counted"
            .format(SPEC)) in loop.log()
    assert not (loop.records() / "drift-check.md").exists()
    assert "END" not in loop.log()


def test_a_drift_check_that_recorded_no_report_after_denials_gives_the_way_past_them(loop):
    ran = drifted(loop, "Looks good to me.\n", A_DENIED_WRITE)

    assert ran.status == 1
    assert 'Denial: Write {"file_path": ".claude/rules/words.md"' in loop.log()
    assert BYPASS in loop.log()


def test_a_drift_check_that_recorded_no_report_with_no_denials_gives_no_way_past_them(loop):
    ran = drifted(loop, "Looks good to me.\n")

    assert ran.status == 1
    assert BYPASS not in said(ran) + loop.log()


def test_a_contradicts_stops_the_loop_naming_it_and_every_gap_beside_it(loop):
    ran = drifted(loop, drift_report(D1="Contradicts. It closes the spec.", S2="Missing",
                                     S1=None))

    assert ran.status == 1
    log = loop.log()
    assert "STOP  the drift report finds the code contradicts spec #{}".format(SPEC) in log
    assert "      Contradicts: D1: It closes the spec.\n" in log
    assert "      Gap: S1 has no Verdict\n" in log
    assert "      Gap: S2 is Missing\n" in log


def test_a_contradicts_stops_the_loop_before_any_gap_is_built(loop, runner):
    ran = drifted(loop, drift_report(D1="Contradicts. It closes the spec.", S2="Missing"))

    assert ran.status == 1
    assert not runner.built("issue create")
    assert len(prompts_asking(runner, "/skillworks:spec-drift-check")) == 1
    assert "GAP" not in loop.log()


def test_each_unrequested_item_gets_a_note_and_stops_nothing(loop):
    ran = drifted(loop, drift_report(unrequested=("A helper that trims logs.", "A retry.")))

    assert ran.status == 0, said(ran)
    assert "NOTE  Unrequested: A helper that trims logs.\n" in loop.log()
    assert "NOTE  Unrequested: A retry.\n" in loop.log()


def test_unrequested_items_are_noted_even_when_a_gap_stops_the_loop(loop):
    ran = drifted_in_a_round(loop, drift_report(S1="Missing", unrequested=("A retry.",)),
                             verdicts_alone(S1="Missing"))

    assert ran.status == 1
    assert "NOTE  Unrequested: A retry.\n" in loop.log()
    assert loop.log().index("NOTE") < loop.log().index("STOP")


# --- the Gap round -------------------------------------------------------------

# Numbered after the one closed ticket, the way the Tracker numbers what it is handed next.
GAP_TICKET = "162"


def verdicts_alone(**given):
    return "## Drift report\n\n### Verdicts\n\n" + "".join(
        "- {}: {}\n".format(name.replace("_", " "), said) for name, said in given.items())


# Each drift check records the next report, so the re-check reads its own and not the first.
def given_drift_reports(sessions, tracker, *reports):
    waiting = list(reports)

    def record():
        tracker.drift_report = waiting.pop(0)
    sessions.then["spec-drift-check"] = record


# A file of its own, since a ticket landed before it already holds what every build writes.
def given_a_filed_ticket_that_lands(loop, tracker, sessions, ticket):
    def build():
        (Path(loop.runner.where) / "filed-{}.txt".format(ticket)).write_text(
            "built\n", encoding="utf-8", newline="\n")
    sessions.then["implement {} --stop-after-tests".format(ticket)] = build
    sessions.then["implement {} --finish".format(ticket)] = all_of(
        committed(loop.runner, ticket), closed(tracker, ticket))


def drifted_in_a_round(loop, first, second, *denials):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_a_session_that_was_denied(sessions, "spec-drift-check", *denials)
    given_the_closed_ticket_landed_after_the_base(loop)
    given_a_filed_ticket_that_lands(loop, tracker, sessions, GAP_TICKET)
    given_drift_reports(sessions, tracker, first, second)
    return loop.run(SPEC)


def base_of(loop):
    return (loop.records() / "base.sha").read_text(encoding="utf-8").strip()


def test_a_missing_a_partial_and_an_item_not_judged_are_filed_as_one_gap_ticket(loop, runner):
    ran = drifted_in_a_round(
        loop, drift_report(S2="Missing. No code stops.", D1="Partial. Half of it.",
                           The_user_docs=None),
        verdicts_alone(S2="Done", D1="Done", The_user_docs="In step"))

    assert ran.status == 0, said(ran)
    log = loop.log()
    assert "COUNT the spec holds 5 items, and the drift report gives 4 Verdicts" in log
    assert "GAP   S2 is Missing: No code stops.\n" in log
    assert "GAP   D1 is Partial: Half of it.\n" in log
    assert "GAP   The user docs has no Verdict\n" in log
    assert ("FILED #{} under spec #{} builds 3 Gaps, so the loop goes round once".format(
        GAP_TICKET, SPEC)) in log
    assert len(runner.built("issue create")) == 1
    assert "ready-for-agent" in runner.built("issue create")[0]


def test_the_gap_ticket_quotes_each_items_spec_text_its_verdict_and_the_reason(loop):
    drifted_in_a_round(
        loop, drift_report(S2="Missing. No code stops.", The_user_docs=None),
        verdicts_alone(S2="Done", The_user_docs="In step"))

    created = loop.runner.built("issue create")[0]
    title = created[created.index("--title") + 1]
    body = created[created.index("--body") + 1]
    assert title == "TICKET: Build the Gaps the drift check found"
    assert "### S2\n\n> As a team member, I want a run.\n\nVerdict: Missing. No code stops.\n" in body
    assert ("### The user docs\n\n> **The user docs** (`docs/usage/`): the plan is described.\n\n"
            "The drift check did not judge this exactly once. Check it, and build it if it is not "
            "there.\n") in body
    assert "- [ ] S2: As a team member, I want a run.\n" in body


def test_a_readme_the_spec_broke_is_filed_as_a_gap_ticket_that_names_the_readme(loop):
    ran = drifted_in_a_round(
        loop, drift_report(The_README="Out of step. It still runs `old-name`."),
        verdicts_alone(The_README="In step"))

    assert ran.status == 0, said(ran)
    assert "GAP   The README is Out of step: It still runs `old-name`.\n" in loop.log()
    created = loop.runner.built("issue create")[0]
    assert ("### The README\n\n> **The README** (`README.md`): "
            in created[created.index("--body") + 1])


def test_a_team_with_no_readme_surface_has_a_readme_verdict_warned_of_and_not_counted(loop):
    surfaces = loop.repo.work / "docs" / "skillworks" / "surfaces.md"
    surfaces.write_text(surfaces.read_text(encoding="utf-8").replace("## The README", "## The Readme"),
                        encoding="utf-8", newline="\n")

    ran = drifted(loop, drift_report(The_README="Out of step. It is stale."))

    assert ran.status == 0, said(ran)
    assert ("WARN  the drift report judges The README, which spec #{} does not hold, so its "
            "Verdict is not counted").format(SPEC) in loop.log()


def test_an_item_judged_twice_reaches_the_gap_ticket_as_a_check_before_a_build(loop):
    ran = drifted_in_a_round(loop, drift_report("S1: Missing. It is not there."),
                             verdicts_alone(S1="Done"))

    assert ran.status == 0, said(ran)
    assert "GAP   S1 has 2 Verdicts: Done, Missing\n" in loop.log()
    created = loop.runner.built("issue create")[0]
    assert ("### S1\n\n> As a team member, I want a plan.\n\nThe drift check did not judge this "
            "exactly once.") in created[created.index("--body") + 1]


def test_the_gap_ticket_is_built_through_every_step_and_lands(loop, runner):
    ran = drifted_in_a_round(loop, drift_report(S2="Missing"), verdicts_alone(S2="Done"))

    assert ran.status == 0, said(ran)
    asked = [call[-1].split()[0] for call in step_calls(runner)
             if call[-1].split()[1:2] == [GAP_TICKET]]
    assert asked == ["/skillworks:" + name for name in (
        "implement", "review-standards", "review-spec", "review-architecture", "implement",
        "implement")]
    assert "DONE  #{}".format(GAP_TICKET) in loop.log()


def test_the_re_check_judges_the_gap_items_alone_and_a_closed_round_ends_the_run(loop, runner):
    ran = drifted_in_a_round(
        loop, drift_report(S2="Missing. No code stops.", The_user_docs="Out of step. Short."),
        verdicts_alone(S2="Done", The_user_docs="In step"))

    assert ran.status == 0, said(ran)
    assert commands_asking(runner, "/skillworks:spec-drift-check") == [
        "/skillworks:spec-drift-check {} {}".format(SPEC, base_of(loop)),
        "/skillworks:spec-drift-check {} {} S2, The user docs".format(SPEC, base_of(loop))]
    log = loop.log()
    assert "COUNT the re-check was asked about 2 items, and the drift report gives 2 Verdicts" in log
    assert (loop.records() / "drift-re-check.md").is_file()
    assert "STOP" not in log
    assert "END   spec #{}".format(SPEC) in log


def test_a_gap_left_after_the_round_stops_the_loop_naming_each_one(loop, runner):
    ran = drifted_in_a_round(
        loop, drift_report(S2="Missing. No code stops.", D1="Partial. Half of it."),
        verdicts_alone(S2="Missing. Still no code.", D1="Done"))

    assert ran.status == 1
    log = loop.log()
    assert ("STOP  the drift check still finds 1 Gap on spec #{} after the Gap ticket was built, "
            "and the loop goes round once. A person decides.").format(SPEC) in log
    assert "      Gap: S2 is Missing: Still no code.\n" in log
    assert "      Gap: D1" not in log
    assert len(runner.built("issue create")) == 1
    assert len(prompts_asking(runner, "/skillworks:spec-drift-check")) == 2
    assert "END" not in log


def test_a_re_check_that_recorded_no_new_report_stops_the_loop_saying_so(loop):
    report = drift_report(S2="Missing")
    ran = drifted_in_a_round(loop, report, report)

    assert ran.status == 1
    log = loop.log()
    assert ("STOP  the drift re-check recorded no new report on spec #{}, so the Gap items were not "
            "judged again").format(SPEC) in log
    assert "still finds" not in log
    assert "END" not in log


def test_a_re_check_that_recorded_no_new_report_after_denials_gives_the_way_past_them(loop):
    report = drift_report(S2="Missing")
    ran = drifted_in_a_round(loop, report, report, A_DENIED_WRITE)

    assert ran.status == 1
    assert 'Denial: Write {"file_path": ".claude/rules/words.md"' in loop.log()
    assert BYPASS in loop.log()


def test_an_item_the_re_check_skips_is_a_gap_left_after_the_round(loop):
    ran = drifted_in_a_round(loop, drift_report(S2="Missing", D1="Missing"),
                             verdicts_alone(S2="Done"))

    assert ran.status == 1
    assert "      Gap: D1 has no Verdict\n" in loop.log()


def test_a_verdict_the_re_check_was_not_asked_for_is_warned_of_and_stops_nothing(loop):
    ran = drifted_in_a_round(loop, drift_report(S2="Missing"), verdicts_alone(S2="Done", S1="Done"))

    assert ran.status == 0, said(ran)
    assert ("WARN  the drift report judges S1, which the re-check was not asked about, so its "
            "Verdict is not counted") in loop.log()


def test_a_contradicts_in_the_re_check_stops_the_loop(loop):
    ran = drifted_in_a_round(loop, drift_report(S2="Missing"),
                             verdicts_alone(S2="Contradicts. It closes the spec."))

    assert ran.status == 1
    assert "      Contradicts: S2: It closes the spec.\n" in loop.log()
    assert "END" not in loop.log()


# --- the Name check ------------------------------------------------------------

def named_back(loop, report, *denials):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_a_session_that_was_denied(given_sessions_that_report(loop), "spec-name-check", *denials)
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.name_report = report
    return loop.run(SPEC)


def test_a_name_check_that_finds_no_rename_goes_on_to_a_clean_finish(loop, runner):
    ran = named_back(loop, NO_RENAMES)

    assert ran.status == 0, said(ran)
    assert commands_asking(runner, NAME_CHECK) == [
        "{} {} {}".format(NAME_CHECK, SPEC, base_of(loop))]
    log = loop.log()
    assert "name-check the report is recorded on spec #{}".format(SPEC) in log
    assert "name-check no rename is owed on spec #{}".format(SPEC) in log
    assert (loop.records() / "name-check.md").read_text(encoding="utf-8") == "### Renames\n\n- None\n"
    assert log.index("COUNT") < log.index("name-check no rename") < log.index("END   spec #{}".format(SPEC))


def test_the_name_check_runs_after_the_gap_round(loop, runner):
    ran = drifted_in_a_round(loop, drift_report(S2="Missing"), verdicts_alone(S2="Done"))

    assert ran.status == 0, said(ran)
    judged = [call[-1].split()[0] for call in session_calls(runner) if call[-1].startswith(JUDGES)]
    assert judged == [DEEPENING_CHECK, SIMPLIFY_CHECK, "/skillworks:spec-drift-check",
                      "/skillworks:spec-drift-check", NAME_CHECK]


def test_the_name_check_names_the_session_that_started_the_driver(loop, runner, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "parent-session")
    named_back(loop, NO_RENAMES)

    assert session_calls(runner)[-1][-1].startswith(NAME_CHECK)
    assert changes_given_to_sessions(runner)[-1].get("OTEL_RESOURCE_ATTRIBUTES") == PARENT


def test_the_name_check_is_handed_no_ticket_trailer(loop, runner, monkeypatch):
    monkeypatch.setenv(TICKET_VARIABLE, "#1")
    named_back(loop, NO_RENAMES)

    assert handed_no_trailer(runner, NAME_CHECK)


def test_a_name_check_that_recorded_no_report_stops_the_loop(loop):
    ran = named_back(loop, "Looks good to me.\n")

    assert ran.status == 1
    assert ("STOP  the Name check recorded no report on spec #{}, so no name was read and the "
            "spec stays open.").format(SPEC) in loop.log()
    assert not (loop.records() / "name-check.md").exists()
    assert "END" not in loop.log()


def test_a_name_check_that_recorded_no_report_after_denials_gives_the_way_past_them(loop):
    ran = named_back(loop, "Looks good to me.\n", A_DENIED_COMMAND)

    assert ran.status == 1
    assert 'Denial: Bash {"command": "rm -rf .claude/worktrees"}' in loop.log()
    assert BYPASS in loop.log()


def test_a_name_report_with_no_renames_list_stops_the_loop(loop):
    ran = named_back(loop, "## Name report\n\nEvery name is true.\n")

    assert ran.status == 1
    assert ("STOP  the Name report on spec #{} holds no ### Renames list, so no rename was "
            "read").format(SPEC) in loop.log()
    assert "END" not in loop.log()


def test_a_drift_stop_runs_no_name_check(loop, runner):
    ran = drifted(loop, drift_report(D1="Contradicts. It closes the spec."))

    assert ran.status == 1
    assert prompts_asking(runner, NAME_CHECK) == []


def test_no_rename_files_no_rename_ticket_and_runs_no_name_re_check(loop, runner):
    ran = named_back(loop, NO_RENAMES)

    assert ran.status == 0, said(ran)
    assert not runner.built("issue create")
    assert len(prompts_asking(runner, NAME_CHECK)) == 1
    assert "FILED" not in loop.log()


# --- the rename ticket ---------------------------------------------------------

# Numbered after the one closed ticket, and there is no Gap ticket before it.
RENAME_TICKET = "162"

RENAMED = ("`Batch`: it now holds a whole spec.",
           "Gap and Hole: two tickets named one concept two ways, and no glossary word.")


def rename_verdicts(**given):
    return "## Name report\n\n### Verdicts\n\n" + "".join(
        "- {}: {}\n".format(name.replace("_", " "), said) for name, said in given.items())


# Each Name check records the next report, so the Name re-check reads its own and not the first.
def given_name_reports(sessions, tracker, *reports):
    waiting = list(reports)

    def record():
        tracker.name_report = waiting.pop(0)
    sessions.then["spec-name-check"] = record


def renamed_in_a_round(loop, second, first=name_report(*RENAMED), *denials):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_a_session_that_was_denied(sessions, "spec-name-check", *denials)
    given_the_closed_ticket_landed_after_the_base(loop)
    given_a_filed_ticket_that_lands(loop, tracker, sessions, RENAME_TICKET)
    given_name_reports(sessions, tracker, first, second)
    return loop.run(SPEC)


def test_each_rename_is_logged_and_filed_as_one_rename_ticket(loop, runner):
    ran = renamed_in_a_round(loop, rename_verdicts(Batch="Done", Gap_and_Hole="Done"))

    assert ran.status == 0, said(ran)
    log = loop.log()
    assert "NAME  `Batch`: it now holds a whole spec.\n" in log
    assert ("FILED #{} under spec #{} makes 2 renames, so the loop builds it and checks each "
            "one").format(RENAME_TICKET, SPEC) in log
    created = runner.built("issue create")
    assert len(created) == 1
    title = created[0][created[0].index("--title") + 1]
    body = created[0][created[0].index("--body") + 1]
    assert title == "TICKET: Make the renames the Name check found"
    assert "### Batch\n\n> `Batch`: it now holds a whole spec.\n" in body
    assert "### Gap and Hole\n\n> Gap and Hole: two tickets" in body
    assert "ready-for-agent" in created[0]


def test_a_concept_with_no_glossary_word_gets_a_note(loop):
    renamed_in_a_round(loop, rename_verdicts(Batch="Done", Gap_and_Hole="Done"))

    log = loop.log()
    assert ("NOTE  Gap and Hole has no glossary word, so the rename takes the name the code and the "
            "spec use most. A person settles the word.\n") in log
    assert "NOTE  Batch" not in log


def test_the_rename_ticket_is_built_through_every_step_after_the_gap_round(loop, runner):
    ran = renamed_in_a_round(loop, rename_verdicts(Batch="Done", Gap_and_Hole="Done"))

    assert ran.status == 0, said(ran)
    asked = [call[-1].split()[0] for call in step_calls(runner)
             if call[-1].split()[1:2] == [RENAME_TICKET]]
    assert asked == ["/skillworks:" + name for name in (
        "implement", "review-standards", "review-spec", "review-architecture", "implement",
        "implement")]
    log = loop.log()
    assert log.index("COUNT") < log.index("FILED") < log.index("DONE  #" + RENAME_TICKET)


def test_the_rename_ticket_s_sessions_are_handed_its_trailer(loop, runner):
    ran = renamed_in_a_round(loop, rename_verdicts(Batch="Done", Gap_and_Hole="Done"))

    assert ran.status == 0, said(ran)
    assert set(trailers_handed_for(runner, RENAME_TICKET)) == {"#" + RENAME_TICKET}


def test_a_rename_made_is_checked_on_the_rename_ticket_alone_and_ends_the_run(loop, runner):
    ran = renamed_in_a_round(loop, rename_verdicts(Batch="Done", Gap_and_Hole="Done"))

    assert ran.status == 0, said(ran)
    assert commands_asking(runner, NAME_CHECK) == [
        "{} {} {}".format(NAME_CHECK, SPEC, base_of(loop)),
        "{} {} {} {}".format(NAME_CHECK, SPEC, base_of(loop), RENAME_TICKET)]
    log = loop.log()
    assert "COUNT the rename ticket owes 2 renames, and the Name re-check gives 2 Verdicts" in log
    assert "name-re-check every rename is made on spec #{}".format(SPEC) in log
    assert (loop.records() / "name-re-check.md").is_file()
    assert "STOP" not in log
    assert log.index("name-re-check every rename") < log.index("END   spec #{}".format(SPEC))


def test_a_rename_not_made_stops_the_loop_naming_it(loop, runner):
    ran = renamed_in_a_round(loop, rename_verdicts(Batch="Done",
                                                   Gap_and_Hole="Not done. Hole is in two files."))

    assert ran.status == 1
    log = loop.log()
    assert ("STOP  the Name re-check finds 1 rename not made on spec #{} after the rename ticket "
            "was built. A person decides.").format(SPEC) in log
    assert "      Not made: Gap and Hole is Not done: Hole is in two files.\n" in log
    assert "Not made: Batch" not in log
    assert len(runner.built("issue create")) == 1
    assert "END" not in log


def test_a_rename_the_check_skips_or_judges_twice_is_not_made(loop):
    ran = renamed_in_a_round(loop, rename_verdicts(Batch="Done") + "- Batch: Done\n")

    assert ran.status == 1
    log = loop.log()
    assert "      Not made: Batch has 2 Verdicts: Done, Done\n" in log
    assert "      Not made: Gap and Hole has no Verdict\n" in log


def test_a_verdict_for_a_rename_the_ticket_does_not_owe_is_warned_of_and_stops_nothing(loop):
    ran = renamed_in_a_round(loop, rename_verdicts(Batch="Done", Gap_and_Hole="Done",
                                                   Stint="Not done. Typo."))

    assert ran.status == 0, said(ran)
    assert ("WARN  the Name re-check judges Stint, which the rename ticket does not owe, so its "
            "Verdict is not counted") in loop.log()


def test_a_name_re_check_that_recorded_no_new_report_stops_the_loop(loop):
    report = name_report(*RENAMED)
    ran = renamed_in_a_round(loop, report, report)

    assert ran.status == 1
    assert ("STOP  the Name re-check recorded no new report on spec #{}, so no rename was "
            "checked").format(SPEC) in loop.log()
    assert "END" not in loop.log()


def test_a_name_re_check_that_recorded_no_new_report_after_denials_gives_the_way_past_them(loop):
    report = name_report(*RENAMED)
    ran = renamed_in_a_round(loop, report, report, A_DENIED_COMMAND)

    assert ran.status == 1
    assert 'Denial: Bash {"command": "rm -rf .claude/worktrees"}' in loop.log()
    assert BYPASS in loop.log()


def test_a_name_re_check_with_no_verdicts_list_stops_the_loop(loop):
    ran = renamed_in_a_round(loop, "## Name report\n\nEvery rename is made.\n")

    assert ran.status == 1
    assert ("STOP  the Name re-check on spec #{} holds no ### Verdicts list, so no rename was "
            "counted").format(SPEC) in loop.log()
    assert "END" not in loop.log()


# --- the Nudge a check that recorded nothing is given ------------------------

DRIFT_OWED = ("Spec #158 holds no drift report yet. Record the report you wrote with "
              "tracker-publish drift-check 158 .spec-loop/158/drift-report.md")
NAMES_OWED = ("Spec #158 holds no Name report yet. Record the report you wrote with "
              "tracker-publish name-check 158 .spec-loop/158/name-report.md")


def unstamped_nudges(loop):
    return [unstamped(line) for line in nudge_lines(loop)]


def stopped_after_the_last_nudge(loop):
    lines = [unstamped(line) for line in loop.log().split("\n")]
    nudged = [at for at, line in enumerate(lines) if line.startswith("NUDGE")]
    stopped = [at for at, line in enumerate(lines) if line.startswith("STOP")]
    return len(nudged) == 2 and len(stopped) == 1 and nudged[-1] < stopped[0]


def test_a_drift_check_that_recorded_no_report_has_a_nudge_line_for_each_nudge(loop):
    drifted(loop, "Looks good to me.\n")

    assert unstamped_nudges(loop) == [
        "NUDGE spec #158 drift-check  1 of 2, failed report-recorded",
        "NUDGE spec #158 drift-check  2 of 2, failed report-recorded"]


def test_a_drift_check_that_recorded_no_report_still_stops_the_loop_after_the_last_nudge(loop):
    drifted(loop, "Looks good to me.\n")

    assert stopped_after_the_last_nudge(loop)


def test_a_drift_check_nudge_names_what_is_missing_and_the_command_that_records_it(loop, runner):
    drifted(loop, "Looks good to me.\n")

    assert nudge_calls(runner)[0][-1].split("\n") == [
        DRIFT_OWED, BACKGROUND_LINE, FINDING_LINE, ""]


def test_a_drift_check_nudge_asks_for_the_verdict_and_never_invites_a_choice(loop, runner):
    drifted(loop, "Looks good to me.\n")

    asked = nudge_calls(runner)[0][-1]
    assert "give the Verdict" in asked and "make it yourself" not in asked


def test_a_drift_check_nudge_resumes_the_check_s_own_session_in_its_worktree(loop, runner):
    drifted(loop, "Looks good to me.\n")

    made = [call for call in runner.made if call.args[0] == "claude"]
    check = next(call for call in made if call.stdin.startswith("/skillworks:spec-drift-check"))
    nudges = [call for call in made if not call.stdin.startswith("/")]
    assert [(call.args[call.args.index("--resume") + 1], call.where) for call in nudges] == [
        (id_given(check.args), check.where)] * 2


def test_a_drift_check_that_records_its_report_after_a_nudge_lets_the_run_carry_on(loop):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.drift_report = "Looks good to me.\n"
    sessions.when_nudged["spec-drift-check"] = lambda: setattr(tracker, "drift_report", drift_report())

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)


def test_a_drift_re_check_that_recorded_no_new_report_is_nudged(loop):
    report = drift_report(S2="Missing")
    drifted_in_a_round(loop, report, report)

    assert unstamped_nudges(loop) == [
        "NUDGE spec #158 drift-re-check 1 of 2, failed new-report-recorded",
        "NUDGE spec #158 drift-re-check 2 of 2, failed new-report-recorded"]


def test_a_drift_re_check_that_records_a_new_report_after_a_nudge_lets_the_run_carry_on(loop):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    given_a_filed_ticket_that_lands(loop, tracker, sessions, GAP_TICKET)
    report = drift_report(S2="Missing")
    given_drift_reports(sessions, tracker, report, report)
    sessions.when_nudged["spec-drift-check"] = lambda: setattr(
        tracker, "drift_report", verdicts_alone(S2="Done"))

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)


def test_a_name_check_that_recorded_no_report_has_a_nudge_line_for_each_nudge(loop):
    named_back(loop, "Looks good to me.\n")

    assert unstamped_nudges(loop) == [
        "NUDGE spec #158 name-check   1 of 2, failed report-recorded",
        "NUDGE spec #158 name-check   2 of 2, failed report-recorded"]


def test_a_name_check_that_recorded_no_report_still_stops_the_loop_after_the_last_nudge(loop):
    named_back(loop, "Looks good to me.\n")

    assert stopped_after_the_last_nudge(loop)


def test_a_name_check_nudge_names_what_is_missing_and_the_command_that_records_it(loop, runner):
    named_back(loop, "Looks good to me.\n")

    assert nudge_calls(runner)[0][-1].split("\n") == [
        NAMES_OWED, BACKGROUND_LINE, FINDING_LINE, ""]


def test_a_name_check_nudge_asks_for_the_verdict_and_never_invites_a_choice(loop, runner):
    named_back(loop, "Looks good to me.\n")

    asked = nudge_calls(runner)[0][-1]
    assert "give the Verdict" in asked and "make it yourself" not in asked


def test_a_name_check_that_records_its_report_after_a_nudge_lets_the_run_carry_on(loop):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.name_report = "Looks good to me.\n"
    sessions.when_nudged["spec-name-check"] = lambda: setattr(tracker, "name_report", NO_RENAMES)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)


def test_a_name_re_check_that_recorded_no_new_report_is_nudged(loop):
    report = name_report(*RENAMED)
    renamed_in_a_round(loop, report, report)

    assert unstamped_nudges(loop) == [
        "NUDGE spec #158 name-re-check 1 of 2, failed new-report-recorded",
        "NUDGE spec #158 name-re-check 2 of 2, failed new-report-recorded"]


def test_a_name_re_check_that_records_a_new_report_after_a_nudge_lets_the_run_carry_on(loop):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    given_a_filed_ticket_that_lands(loop, tracker, sessions, RENAME_TICKET)
    report = name_report(*RENAMED)
    given_name_reports(sessions, tracker, report, report)
    sessions.when_nudged["spec-name-check"] = lambda: setattr(
        tracker, "name_report", rename_verdicts(Batch="Done", Gap_and_Hole="Done"))

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)


def test_a_drift_report_with_no_verdicts_list_earns_no_nudge(loop):
    drifted(loop, "## Drift report\n\nNothing drifted.\n")

    assert nudge_lines(loop) == []


def test_a_name_report_with_no_renames_list_earns_no_nudge(loop):
    named_back(loop, "## Name report\n\nNothing to rename.\n")

    assert nudge_lines(loop) == []


def test_a_check_that_left_its_tree_changed_earns_no_nudge(loop):
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    sessions.writes["spec-drift-check"] = ("stray.txt", "left behind\n")

    loop.run(SPEC)

    assert nudge_lines(loop) == []


def test_a_check_that_exited_non_zero_earns_no_nudge(loop):
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    sessions.refuses.add("spec-drift-check")

    loop.run(SPEC)

    assert nudge_lines(loop) == []


def test_attributes_already_set_are_kept_and_the_parent_is_added(loop, runner, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "parent-session")
    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "team=studio,host.kind=laptop")
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    changes = changes_given_to_sessions(runner)
    assert changes
    for change in changes:
        assert change.get("OTEL_RESOURCE_ATTRIBUTES") == "team=studio,host.kind=laptop," + PARENT


def test_a_driver_started_by_hand_names_no_parent(loop, runner, monkeypatch):
    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "team=studio")
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    changes = changes_given_to_sessions(runner)
    assert changes
    for change in changes:
        assert "OTEL_RESOURCE_ATTRIBUTES" not in change


# --- the Deepening check ------------------------------------------------------

FOLDED = ("`The order intake module`: three shallow modules each parse one part of an order. Fold "
          "them into one module whose interface takes the whole order.")
PRICED = "The pricing adapter: one implementation behind a seam. Make it a plain module."
LEDGER = "The ledger writer: it leaks its rows. Hide them behind its interface."

# Numbered after the one closed ticket, in the order the Strong list names them.
FIRST_DEEPENING = "162"
SECOND_DEEPENING = "163"

DEEPENING_OWED = ("Spec #158 holds no Deepening report yet. Record the report you wrote with "
                  "tracker-publish deepening-check 158 .spec-loop/158/deepening-report.md")


def given_a_deepening_limit(loop, limit):
    held = loop.repo.work / "docs" / "skillworks" / "deepening-check.md"
    held.write_text(held.read_text(encoding="utf-8").replace("limit: 3", "limit: " + limit),
                    encoding="utf-8", newline="\n")


def deepened(loop, report, *landing, limit=None):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    for ticket in landing:
        given_a_filed_ticket_that_lands(loop, tracker, sessions, ticket)
    if limit is not None:
        given_a_deepening_limit(loop, limit)
    tracker.deepening_report = report
    return sessions, loop.run(SPEC)


def filed_titles(runner):
    return [made[made.index("--title") + 1] for made in runner.built("issue create")]


def test_the_deepening_check_runs_after_the_last_ticket_lands_and_before_the_drift_check(
        loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then["implement 168 --finish"] = all_of(committed(runner), closed(tracker))

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    judged = [call[-1].split()[0] for call in session_calls(runner) if call[-1].startswith(JUDGES)]
    assert judged == [DEEPENING_CHECK, SIMPLIFY_CHECK, "/skillworks:spec-drift-check", NAME_CHECK]
    log = loop.log()
    assert log.index("DONE  #168") < log.index("deepening-check looking") < log.index(
        "drift-check all tickets closed")


def test_the_deepening_check_is_fresh_in_a_worktree_of_its_own_and_runs_only_trials(loop, runner):
    deepened(loop, NO_STRONG)

    made = [call for call in runner.made if call.args[0] == "claude"]
    check = next(call for call in made if call.stdin.startswith(DEEPENING_CHECK))
    assert check.stdin.split("\n")[0] == "{} {} {}".format(DEEPENING_CHECK, SPEC, base_of(loop))
    assert "--session-id" in check.args and "--resume" not in check.args
    assert all(call.where != check.where for call in made if call is not check)
    assert spec_loop.SUITE_IN_TRIALS in check.stdin
    assert spec_loop.TOLD_TO_JUDGE in check.stdin


def test_the_deepening_check_s_log_names_its_scope_its_start_and_its_report(loop):
    _, ran = deepened(loop, NO_STRONG)

    assert ran.status == 0, said(ran)
    log = loop.log()
    assert "SCOPE the Deepening check reads 1 commit of spec #158" in log
    assert "deepening-check looking for modules spec #158 left shallow." in log
    assert "deepening-check the report is recorded on spec #158. Read it at" in log
    assert "deepening-check no deepening is owed on spec #158" in log
    assert (loop.records() / "deepening-check.md").read_text(encoding="utf-8") == (
        NO_STRONG.removeprefix("## Deepening report\n\n"))


def test_a_strong_list_that_says_none_files_nothing_and_the_loop_goes_straight_on(loop, runner):
    _, ran = deepened(loop, NO_STRONG)

    assert ran.status == 0, said(ran)
    assert not runner.built("issue create")
    assert "END   spec #158" in loop.log()


def test_a_deepening_check_that_records_no_report_is_nudged_twice_then_stops_the_loop(loop, runner):
    _, ran = deepened(loop, "Looks good to me.\n")

    assert ran.status == 1
    assert unstamped_nudges(loop) == [
        "NUDGE spec #158 deepening-check 1 of 2, failed report-recorded",
        "NUDGE spec #158 deepening-check 2 of 2, failed report-recorded"]
    assert stopped_after_the_last_nudge(loop)
    assert ("STOP  the Deepening check recorded no report on spec #158, so no deepening was "
            "read and the spec stays open.") in loop.log()
    assert prompts_asking(runner, "/skillworks:spec-drift-check") == []


def test_a_deepening_check_nudge_names_what_is_missing_and_the_command_that_records_it(loop, runner):
    deepened(loop, "Looks good to me.\n")

    assert nudge_calls(runner)[0][-1].split("\n") == [
        DEEPENING_OWED, BACKGROUND_LINE, FINDING_LINE, ""]


def test_a_deepening_report_with_no_strong_list_stops_the_loop_with_no_nudge(loop, runner):
    _, ran = deepened(loop, "## Deepening report\n\nEvery module is deep.\n")

    assert ran.status == 1
    assert nudge_lines(loop) == []
    assert ("STOP  the Deepening report on spec #158 holds no ### Strong list, so no deepening "
            "was read and the spec stays open.") in loop.log()
    assert prompts_asking(runner, "/skillworks:spec-drift-check") == []


def test_a_blocked_deepening_check_stops_the_loop_at_once(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.deepening_report = "Looks good to me.\n"
    sessions.says["spec-deepening-check"] = "BLOCKED docs/skillworks/deepening-check.md is missing."

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert nudge_lines(loop) == []
    assert ("STOP  spec #158 deepening-check is Blocked: BLOCKED docs/skillworks/deepening-check.md is "
            "missing.") in loop.log()
    assert prompts_asking(runner, "/skillworks:spec-drift-check") == []


def test_each_strong_line_is_filed_as_a_deepening_ticket_of_its_own(loop, runner):
    _, ran = deepened(loop, deepening_report(FOLDED, PRICED), FIRST_DEEPENING, SECOND_DEEPENING)

    assert ran.status == 0, said(ran)
    assert filed_titles(runner) == ["TICKET: Deepen The order intake module",
                                    "TICKET: Deepen The pricing adapter"]
    first = runner.built("issue create")[0]
    assert "- [ ] " + FOLDED + "\n" in first[first.index("--body") + 1]
    assert "ready-for-agent" in first


def test_each_strong_line_and_the_ticket_filed_for_it_are_logged(loop):
    _, ran = deepened(loop, deepening_report(FOLDED, PRICED), FIRST_DEEPENING, SECOND_DEEPENING)

    assert ran.status == 0, said(ran)
    log = loop.log()
    assert "STRONG " + FOLDED + "\n" in log
    assert ("FILED #162 under spec #158 deepens The order intake module, so the loop builds it "
            "through every step") in log
    assert ("FILED #163 under spec #158 deepens The pricing adapter, so the loop builds it "
            "through every step") in log


def test_each_deepening_ticket_is_built_through_every_step_and_lands_before_the_drift_check(
        loop, runner):
    _, ran = deepened(loop, deepening_report(FOLDED), FIRST_DEEPENING)

    assert ran.status == 0, said(ran)
    asked = [call[-1].split()[0] for call in step_calls(runner)
             if call[-1].split()[1:2] == [FIRST_DEEPENING]]
    assert asked == ["/skillworks:" + name for name in (
        "implement", "review-standards", "review-spec", "review-architecture", "implement",
        "implement")]
    log = loop.log()
    assert log.index("FILED") < log.index("DONE  #" + FIRST_DEEPENING) < log.index(
        "drift-check all tickets closed")


def test_a_strong_list_longer_than_the_limit_is_warned_of_and_files_only_its_first_lines(
        loop, runner):
    _, ran = deepened(loop, deepening_report(FOLDED, PRICED, LEDGER), FIRST_DEEPENING,
                      limit="1")

    assert ran.status == 0, said(ran)
    assert filed_titles(runner) == ["TICKET: Deepen The order intake module"]
    assert ("WARN  the Deepening report on spec #158 lists 3 Strong lines and the limit is 1, so "
            "only the first is filed") in loop.log()


def test_a_deepening_check_file_with_no_limit_stops_the_loop_before_the_check_runs(loop, runner):
    _, ran = deepened(loop, NO_STRONG, limit="many")

    assert ran.status == 1
    assert ("STOP  docs/skillworks/deepening-check.md names no whole limit in the YAML block at "
            "its end, so the Deepening check did not run. Run /skillworks:skillworks-setup to "
            "write it again.") in loop.log()
    assert prompts_asking(runner, DEEPENING_CHECK) == []


def test_a_deepening_ticket_that_fails_stops_the_loop_before_the_drift_check(loop, runner):
    _, ran = deepened(loop, deepening_report(FOLDED))

    assert ran.status == 1
    assert "FAIL  #{} step finish".format(FIRST_DEEPENING) in loop.log()
    assert prompts_asking(runner, "/skillworks:spec-drift-check") == []


def test_the_list_at_the_end_names_each_deepening_ticket_the_run_built(loop):
    _, ran = deepened(loop, deepening_report(FOLDED, PRICED), FIRST_DEEPENING, SECOND_DEEPENING)

    assert ran.status == 0, said(ran)
    assert ("LIST  this run built 2 deepening tickets\n"
            "      #162 TICKET: Deepen The order intake module\n"
            "      #163 TICKET: Deepen The pricing adapter\n") in loop.log()


def test_the_dry_run_names_the_deepening_check_before_the_drift_check(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    steps = planned_steps(ran)
    assert steps.index("deepening-check") < steps.index("drift-check")
    assert steps[steps.index("deepening-check") + 1] == "deepening-ticket"
    assert planned_call(ran, "deepening-check") == (
        'deepening-check claude -p "/skillworks:spec-deepening-check 158 <base>" --session-id <new id>')
    assert planned_checks(ran, "deepening-check") == "a Deepening report recorded, a Strong list"
    assert planned_nudges(ran, "deepening-check") == "up to 2, on report-recorded"
    assert ("one ticket under the spec for each line of the Strong list, up to the limit, each "
            "built through every step above") in planned_call(ran, "deepening-ticket")


# --- the Simplify check -------------------------------------------------------

PARSED = ("`src/orders/intake.py`, `parse_lines`, reuse: it splits each line by hand. Call the CSV "
          "reader.")
TAXED = "`src/orders/totals.py`, efficiency: the tax rate is read for every line. Read it once."

# Numbered after the one closed ticket, since a Deepening check that found nothing filed none.
SIMPLIFY_TICKET = "162"

SIMPLIFY_OWED = ("Spec #158 holds no Simplify report yet. Record the report you wrote with "
                 "tracker-publish simplify-check 158 .spec-loop/158/simplify-report.md")


def simplified(loop, report, *landing, deepening=NO_STRONG):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    for ticket in landing:
        given_a_filed_ticket_that_lands(loop, tracker, sessions, ticket)
    tracker.deepening_report = deepening
    tracker.simplify_report = report
    return sessions, loop.run(SPEC)


def test_the_simplify_check_runs_after_the_deepening_tickets_land_and_before_the_drift_check(
        loop, runner):
    _, ran = simplified(loop, NO_FINDINGS, FIRST_DEEPENING, deepening=deepening_report(FOLDED))

    assert ran.status == 0, said(ran)
    judged = [call[-1].split()[0] for call in session_calls(runner) if call[-1].startswith(JUDGES)]
    assert judged == [DEEPENING_CHECK, SIMPLIFY_CHECK, "/skillworks:spec-drift-check", NAME_CHECK]
    log = loop.log()
    assert log.index("DONE  #" + FIRST_DEEPENING) < log.index("simplify-check looking") < log.index(
        "drift-check all tickets closed")


def test_the_simplify_check_is_fresh_in_a_worktree_of_its_own_and_runs_only_trials(loop, runner):
    simplified(loop, NO_FINDINGS)

    made = [call for call in runner.made if call.args[0] == "claude"]
    check = next(call for call in made if call.stdin.startswith(SIMPLIFY_CHECK))
    assert check.stdin.split("\n")[0] == "{} {} {}".format(SIMPLIFY_CHECK, SPEC, base_of(loop))
    assert "--session-id" in check.args and "--resume" not in check.args
    assert all(call.where != check.where for call in made if call is not check)
    assert spec_loop.SUITE_IN_TRIALS in check.stdin
    assert spec_loop.TOLD_TO_JUDGE in check.stdin


def test_the_simplify_check_s_log_names_its_scope_its_start_and_its_report(loop):
    _, ran = simplified(loop, NO_FINDINGS)

    assert ran.status == 0, said(ran)
    log = loop.log()
    assert "SCOPE the Simplify check reads 1 commit of spec #158" in log
    assert "simplify-check looking for code spec #158 made harder than it has to be." in log
    assert "simplify-check the report is recorded on spec #158. Read it at" in log
    assert "simplify-check no cleanup is owed on spec #158" in log
    assert (loop.records() / "simplify-check.md").read_text(encoding="utf-8") == (
        NO_FINDINGS.removeprefix("## Simplify report\n\n"))


def test_a_findings_list_that_says_none_files_nothing_and_the_loop_goes_straight_on(loop, runner):
    _, ran = simplified(loop, NO_FINDINGS)

    assert ran.status == 0, said(ran)
    assert not runner.built("issue create")
    assert "END   spec #158" in loop.log()


def test_a_simplify_check_that_records_no_report_is_nudged_twice_then_stops_the_loop(loop, runner):
    _, ran = simplified(loop, "Looks good to me.\n")

    assert ran.status == 1
    assert unstamped_nudges(loop) == [
        "NUDGE spec #158 simplify-check 1 of 2, failed report-recorded",
        "NUDGE spec #158 simplify-check 2 of 2, failed report-recorded"]
    assert stopped_after_the_last_nudge(loop)
    assert ("STOP  the Simplify check recorded no report on spec #158, so no cleanup was read and "
            "the spec stays open.") in loop.log()
    assert prompts_asking(runner, "/skillworks:spec-drift-check") == []


def test_a_simplify_check_nudge_names_what_is_missing_and_the_command_that_records_it(loop, runner):
    simplified(loop, "Looks good to me.\n")

    assert nudge_calls(runner)[0][-1].split("\n") == [
        SIMPLIFY_OWED, BACKGROUND_LINE, FINDING_LINE, ""]


def test_a_simplify_report_with_no_findings_list_stops_the_loop_with_no_nudge(loop, runner):
    _, ran = simplified(loop, "## Simplify report\n\nThe code is as simple as it gets.\n")

    assert ran.status == 1
    assert nudge_lines(loop) == []
    assert ("STOP  the Simplify report on spec #158 holds no ### Findings list, so no cleanup was "
            "read and the spec stays open.") in loop.log()
    assert prompts_asking(runner, "/skillworks:spec-drift-check") == []


def test_a_blocked_simplify_check_stops_the_loop_at_once(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    tracker.simplify_report = "Looks good to me.\n"
    sessions.says["spec-simplify-check"] = "BLOCKED docs/skillworks/simplify-check.md is missing."

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert nudge_lines(loop) == []
    assert ("STOP  spec #158 simplify-check is Blocked: BLOCKED docs/skillworks/simplify-check.md is "
            "missing.") in loop.log()
    assert prompts_asking(runner, "/skillworks:spec-drift-check") == []


def test_every_finding_is_filed_in_one_simplify_ticket(loop, runner):
    _, ran = simplified(loop, simplify_report(PARSED, TAXED), SIMPLIFY_TICKET)

    assert ran.status == 0, said(ran)
    assert filed_titles(runner) == ["TICKET: Make the cleanups the Simplify check found"]
    made = runner.built("issue create")[0]
    assert "- [ ] {}\n- [ ] {}\n".format(PARSED, TAXED) in made[made.index("--body") + 1]
    assert "ready-for-agent" in made


def test_each_finding_and_the_ticket_filed_for_them_are_logged(loop):
    _, ran = simplified(loop, simplify_report(PARSED, TAXED), SIMPLIFY_TICKET)

    assert ran.status == 0, said(ran)
    log = loop.log()
    assert "FINDING " + PARSED + "\n" in log
    assert "FINDING " + TAXED + "\n" in log
    assert ("FILED #162 under spec #158 makes 2 cleanups, so the loop builds it through every "
            "step") in log


def test_the_simplify_ticket_is_built_through_every_step_and_lands_before_the_drift_check(
        loop, runner):
    _, ran = simplified(loop, simplify_report(PARSED), SIMPLIFY_TICKET)

    assert ran.status == 0, said(ran)
    asked = [call[-1].split()[0] for call in step_calls(runner)
             if call[-1].split()[1:2] == [SIMPLIFY_TICKET]]
    assert asked == ["/skillworks:" + name for name in (
        "implement", "review-standards", "review-spec", "review-architecture", "implement",
        "implement")]
    log = loop.log()
    assert log.index("FILED") < log.index("DONE  #" + SIMPLIFY_TICKET) < log.index(
        "drift-check all tickets closed")


def test_a_simplify_ticket_that_fails_stops_the_loop_before_the_drift_check(loop, runner):
    _, ran = simplified(loop, simplify_report(PARSED))

    assert ran.status == 1
    assert "FAIL  #{} step finish".format(SIMPLIFY_TICKET) in loop.log()
    assert prompts_asking(runner, "/skillworks:spec-drift-check") == []


def test_the_list_at_the_end_names_the_simplify_ticket_the_run_built(loop):
    _, ran = simplified(loop, simplify_report(PARSED, TAXED), SIMPLIFY_TICKET)

    assert ran.status == 0, said(ran)
    assert ("LIST  this run built the simplify ticket\n"
            "      #162 TICKET: Make the cleanups the Simplify check found\n") in loop.log()


# Numbered after the one deepening ticket filed before it.
SIMPLIFY_AFTER_DEEPENING = "163"


def test_the_name_check_reads_the_deepening_and_simplify_tickets_commits_as_the_spec_s(loop):
    _, ran = simplified(loop, simplify_report(PARSED), FIRST_DEEPENING, SIMPLIFY_AFTER_DEEPENING,
                        deepening=deepening_report(FOLDED))

    assert ran.status == 0, said(ran)
    assert ("SCOPE the Name check reads 3 commits of spec #158, and leaves out 0 other commits "
            "after the base commit\n") in loop.log()


def test_the_dry_run_names_the_deepening_check_then_the_simplify_check_then_the_drift_check(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    steps = planned_steps(ran)
    assert steps[steps.index("deepening-check"):steps.index("drift-check") + 1] == [
        "deepening-check", "deepening-ticket", "simplify-check", "simplify-ticket", "drift-check"]
    assert planned_call(ran, "simplify-check") == (
        'simplify-check claude -p "/skillworks:spec-simplify-check 158 <base>" --session-id <new id>')
    assert planned_checks(ran, "simplify-check") == "a Simplify report recorded, a Findings list"
    assert planned_nudges(ran, "simplify-check") == "up to 2, on report-recorded"
    assert ("one ticket under the spec that quotes every line of the Findings list, built through "
            "every step above") in planned_call(ran, "simplify-ticket")


# --- each end judge runs once for each spec, and can be off -------------------

DEEPENED_BEFORE = ("162", "closed", "TICKET: Deepen The order intake module")
SIMPLIFY_STILL_OPEN = ("162", "open", "TICKET: Make the cleanups the Simplify check found")


def given_simplify_enabled(loop, enabled):
    held = loop.repo.work / "docs" / "skillworks" / "simplify-check.md"
    held.write_text(held.read_text(encoding="utf-8").replace("enabled: true", "enabled: " + enabled),
                    encoding="utf-8", newline="\n")


def rerun_holding(loop, *held):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET + held)
    sessions = given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    return tracker, sessions


def test_a_spec_that_already_holds_a_closed_deepening_ticket_runs_no_deepening_check(loop, runner):
    tracker, _ = rerun_holding(loop, DEEPENED_BEFORE)
    tracker.deepening_report = deepening_report(FOLDED)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert prompts_asking(runner, DEEPENING_CHECK) == []
    assert ("deepening-check spec #158 already holds the Deepening check's tickets, #162, so the check runs "
            "once and does not run again") in loop.log()


def test_a_spec_that_holds_an_open_simplify_ticket_builds_it_and_runs_no_simplify_check(
        loop, runner):
    tracker, sessions = rerun_holding(loop, SIMPLIFY_STILL_OPEN)
    given_a_filed_ticket_that_lands(loop, tracker, sessions, "162")
    tracker.simplify_report = simplify_report(PARSED)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert prompts_asking(runner, SIMPLIFY_CHECK) == []
    assert "DONE  #162" in loop.log()
    assert not runner.built("issue create")


def test_a_rerun_after_a_deepening_check_that_filed_nothing_runs_no_deepening_check(loop, runner):
    tracker, _ = rerun_holding(loop)
    tracker.posted_before = [NO_STRONG]
    tracker.deepening_report = deepening_report(FOLDED)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert prompts_asking(runner, DEEPENING_CHECK) == []
    assert not runner.built("issue create")
    assert ("deepening-check spec #158 already holds the Deepening report, so the check runs once and does "
            "not run again") in loop.log()


# The report kind deepen, now deepening-check, wrote this same heading, so a report it recorded still counts.
def test_a_deepening_report_recorded_under_the_old_deepen_kind_stops_the_check_from_running_again(loop, runner):
    tracker, _ = rerun_holding(loop)
    tracker.posted_before = ["## Deepening report\n\n### Strong\n\n- None\n"]

    ran = loop.run(SPEC)

    assert (ran.status, prompts_asking(runner, DEEPENING_CHECK)) == (0, []), said(ran)


# The report kind simplify, now simplify-check, wrote this same heading, so a report it recorded still counts.
def test_a_simplify_report_recorded_under_the_old_simplify_kind_stops_the_check_from_running_again(loop, runner):
    tracker, _ = rerun_holding(loop)
    tracker.posted_before = ["## Simplify report\n\n### Findings\n\n- None\n"]

    ran = loop.run(SPEC)

    assert (ran.status, prompts_asking(runner, SIMPLIFY_CHECK)) == (0, []), said(ran)


# The report kind drift, now drift-check, wrote this same heading, so a report it recorded still counts.
def test_a_drift_report_recorded_under_the_old_drift_kind_stops_the_check_from_running_again(loop, runner):
    tracker, _ = rerun_holding(loop)
    tracker.posted_before = [drift_report()]

    ran = loop.run(SPEC)

    assert (ran.status, prompts_asking(runner, "/skillworks:spec-drift-check")) == (0, []), said(ran)
    assert ("drift-check spec #158 already holds the drift report, so the check runs once and does not run "
            "again") in loop.log()


# The report kind names, now name-check, wrote this same heading, so a report it recorded still counts.
def test_a_name_report_recorded_under_the_old_names_kind_stops_the_check_from_running_again(loop, runner):
    tracker, _ = rerun_holding(loop)
    tracker.posted_before = [drift_report(), NO_RENAMES]

    ran = loop.run(SPEC)

    assert (ran.status, prompts_asking(runner, NAME_CHECK)) == (0, []), said(ran)
    assert ("name-check spec #158 already holds the Name report, so the check runs once and does not run "
            "again") in loop.log()


RENAME_STILL_OPEN = (RENAME_TICKET, "open", "TICKET: Make the renames the Name check found")


def test_a_spec_that_holds_the_rename_ticket_builds_it_files_no_second_and_runs_only_the_re_check(
        loop, runner):
    tracker, sessions = rerun_holding(loop, RENAME_STILL_OPEN)
    given_a_filed_ticket_that_lands(loop, tracker, sessions, RENAME_TICKET)
    tracker.posted_before = [drift_report(), name_report(*RENAMED)]
    tracker.name_report = rename_verdicts(Batch="Done", Gap_and_Hole="Done")

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert commands_asking(runner, NAME_CHECK) == [
        "{} {} {} {}".format(NAME_CHECK, SPEC, base_of(loop), RENAME_TICKET)]
    assert not runner.built("issue create")


RENAME_CLOSED = (RENAME_TICKET, "closed", "TICKET: Make the renames the Name check found")


def test_a_rerun_after_a_name_re_check_that_found_every_rename_made_runs_no_name_check(loop, runner):
    tracker, _ = rerun_holding(loop, RENAME_CLOSED)
    tracker.posted_before = [drift_report(), name_report(*RENAMED),
                             rename_verdicts(Batch="Done", Gap_and_Hole="Done")]

    ran = loop.run(SPEC)

    assert (ran.status, prompts_asking(runner, NAME_CHECK)) == (0, []), said(ran)


def test_a_rerun_after_a_name_re_check_that_found_a_rename_not_made_stops_again(loop, runner):
    tracker, _ = rerun_holding(loop, RENAME_CLOSED)
    tracker.posted_before = [drift_report(), name_report(*RENAMED),
                             rename_verdicts(Batch="Not done. The old name is still in the code.",
                                             Gap_and_Hole="Done")]

    ran = loop.run(SPEC)

    assert (ran.status, "      Not made: Batch is Not done: The old name is still in the code.\n"
            in loop.log()) == (1, True), said(ran)


GAP_STILL_OPEN = (GAP_TICKET, "open", "TICKET: Build the Gaps the drift check found")


def test_a_spec_that_holds_the_gap_ticket_builds_it_files_no_second_and_runs_only_the_re_check(
        loop, runner):
    tracker, sessions = rerun_holding(loop, GAP_STILL_OPEN)
    given_a_filed_ticket_that_lands(loop, tracker, sessions, GAP_TICKET)
    tracker.posted_before = [drift_report(S2="Missing. No code stops.")]
    tracker.drift_report = verdicts_alone(S2="Done")

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert commands_asking(runner, "/skillworks:spec-drift-check") == [
        "/skillworks:spec-drift-check {} {} S2".format(SPEC, base_of(loop))]
    assert "DONE  #{}".format(GAP_TICKET) in loop.log()
    assert not runner.built("issue create")


def test_a_rerun_after_a_simplify_check_that_filed_nothing_runs_no_simplify_check(loop, runner):
    tracker, _ = rerun_holding(loop)
    tracker.posted_before = [NO_FINDINGS]
    tracker.simplify_report = simplify_report(PARSED)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert prompts_asking(runner, SIMPLIFY_CHECK) == []
    assert not runner.built("issue create")
    assert ("simplify-check spec #158 already holds the Simplify report, so the check runs once and does "
            "not run again") in loop.log()


def test_a_rerun_files_the_tickets_a_recorded_deepening_report_owes_without_the_check(
        loop, runner):
    tracker, sessions = rerun_holding(loop)
    given_a_filed_ticket_that_lands(loop, tracker, sessions, FIRST_DEEPENING)
    tracker.posted_before = [deepening_report(FOLDED)]

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert prompts_asking(runner, DEEPENING_CHECK) == []
    assert filed_titles(runner) == ["TICKET: Deepen The order intake module"]


def test_a_rerun_files_no_deepening_ticket_past_the_limit_for_the_whole_spec(loop, runner):
    tracker, sessions = rerun_holding(loop, ("162", "open", "TICKET: Deepen The order intake module"))
    given_a_filed_ticket_that_lands(loop, tracker, sessions, "162")
    given_a_deepening_limit(loop, "1")
    tracker.deepening_report = deepening_report(PRICED, LEDGER)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert not runner.built("issue create")
    assert ("LIST  this run built 1 deepening ticket\n"
            "      #162 TICKET: Deepen The order intake module\n") in loop.log()


def test_a_limit_of_0_skips_the_deepening_check_with_a_note(loop, runner):
    _, ran = deepened(loop, deepening_report(FOLDED), limit="0")

    assert ran.status == 0, said(ran)
    assert prompts_asking(runner, DEEPENING_CHECK) == []
    assert not runner.built("issue create")
    assert ("NOTE  the Deepening check is off, because docs/skillworks/deepening-check.md sets "
            "limit to 0") in loop.log()


def test_enabled_false_skips_the_simplify_check_with_a_note(loop, runner):
    tracker, _ = rerun_holding(loop)
    tracker.simplify_report = simplify_report(PARSED)
    given_simplify_enabled(loop, "false")

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert prompts_asking(runner, SIMPLIFY_CHECK) == []
    assert not runner.built("issue create")
    assert ("NOTE  the Simplify check is off, because docs/skillworks/simplify-check.md sets "
            "enabled to false") in loop.log()


def test_a_simplify_check_file_with_no_enabled_stops_the_loop_before_the_check_runs(loop, runner):
    rerun_holding(loop)
    given_simplify_enabled(loop, "maybe")

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert ("STOP  docs/skillworks/simplify-check.md says neither true nor false for enabled in the "
            "YAML block at its end, so the Simplify check did not run. Run "
            "/skillworks:skillworks-setup to write it again.") in loop.log()
    assert prompts_asking(runner, SIMPLIFY_CHECK) == []


def test_the_dry_run_shows_each_judge_that_is_off(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_deepening_limit(loop, "0")
    given_simplify_enabled(loop, "false")

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    steps = planned_steps(ran)
    assert steps[:steps.index("drift-check")][-2:] == ["deepening-check", "simplify-check"]
    assert planned_call(ran, "deepening-check") == (
        "deepening-check off: docs/skillworks/deepening-check.md sets limit to 0")
    assert planned_call(ran, "simplify-check") == (
        "simplify-check off: docs/skillworks/simplify-check.md sets enabled to false")


# --- the Bash limit each Session runs with -----------------------------------

FORTY_FIVE_MINUTES_MS = "2700000"


def test_every_session_runs_with_a_45_minute_bash_limit_and_background_tasks_on(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    loop.run(SPEC)

    calls = [call for call in runner.made if call.args[0] == "claude"]
    assert any("--resume" in call.args for call in calls)
    assert any("--resume" not in call.args for call in calls)
    for call in calls:
        changes = call.env or {}
        assert changes.get("BASH_DEFAULT_TIMEOUT_MS") == FORTY_FIVE_MINUTES_MS
        assert changes.get("BASH_MAX_TIMEOUT_MS") == FORTY_FIVE_MINUTES_MS
        assert "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS" not in changes


# --- the permission mode a run is in -----------------------------------------

RESOLVE = "/skillworks:resolve-conflict"


# The build and main both add the same file, so the landing asks the build Session to resolve it.
def given_a_run_that_reaches_a_landing_conflict(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(
        committed(loop.runner), closed(tracker),
        lambda: loop.repo.push_from_elsewhere("built.txt", "theirs", "Somebody else's built"))


def modes_of_sessions(runner):
    calls = session_calls(runner)
    assert call_asking(runner, RESOLVE) is not None, "the landing asked no Session to resolve"
    return {call[call.index("--permission-mode") + 1] for call in calls}


def loop_line(loop):
    return next(line for line in loop.log().split("\n") if " LOOP " in line)


def read_rules_of_sessions(runner):
    calls = session_calls(runner)
    assert call_asking(runner, RESOLVE) is not None, "the landing asked no Session to resolve"
    return {call[call.index("--allowedTools") + 1] if "--allowedTools" in call else None for call in calls}


# A Session works in its worktree and Claude Code refuses a read outside it, so a skill could not read its own files.
def test_every_session_and_the_landing_may_read_the_plugins_own_files(loop, runner):
    given_a_run_that_reaches_a_landing_conflict(loop)

    loop.run(SPEC)

    assert read_rules_of_sessions(runner) == {read_rule(ROOT / "plugins" / "skillworks")}


# The id is left out, because it is the one part of the call a Fresh and a resumed Session do not share.
def call_but_for_its_session(runner, mark):
    call = next(call for call in runner.made
                if call.args[0] == "claude" and call.stdin.startswith(mark))
    return call.args[:2] + call.args[4:], call.where, call.env


def test_the_landing_starts_its_session_as_the_build_s_was_started(loop, runner):
    given_a_run_that_reaches_a_landing_conflict(loop)

    loop.run(SPEC)

    assert call_but_for_its_session(runner, RESOLVE) == call_but_for_its_session(
        runner, "/skillworks:implement 168 --stop-after-tests")


def system_prompts_of_sessions(runner):
    calls = session_calls(runner)
    assert call_asking(runner, RESOLVE) is not None, "the landing asked no Session to resolve"
    return {call[call.index("--append-system-prompt") + 1] if "--append-system-prompt" in call else None
            for call in calls}


# The allow rule matches steering-file alone, so a status check written after it is a Denial.
def test_every_session_and_the_landing_is_told_to_run_steering_file_with_no_status_check(loop, runner):
    given_a_run_that_reaches_a_landing_conflict(loop)

    loop.run(SPEC)

    assert system_prompts_of_sessions(runner) == {
        "Run `steering-file` on its own, with no `echo`, no `$?` and no `$LASTEXITCODE` after it. "
        "It says when a file is missing."}


@pytest.mark.parametrize("folder, rule", [
    (PureWindowsPath("C:/tools/skillworks"), "Read(//c/tools/skillworks/**)"),
    (PurePosixPath("/opt/skillworks"), "Read(//opt/skillworks/**)"),
])
def test_the_read_rule_names_a_folder_the_way_claude_code_reads_one(folder, rule):
    assert read_rule(folder) == rule


def test_bypass_runs_every_session_and_the_landing_in_bypass_mode(loop, runner):
    given_a_run_that_reaches_a_landing_conflict(loop)

    ran = loop.run(SPEC, "--bypass")

    assert ran.status == 1
    assert modes_of_sessions(runner) == {"bypassPermissions"}
    assert "bypassPermissions" in loop_line(loop)


def test_with_no_flag_and_no_setting_every_session_runs_in_accept_edits(loop, runner):
    given_a_run_that_reaches_a_landing_conflict(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert modes_of_sessions(runner) == {"acceptEdits"}
    assert "acceptEdits" in loop_line(loop)


def test_the_setting_still_sets_the_mode_of_every_session(loop, runner, monkeypatch):
    monkeypatch.setenv("SPEC_LOOP_PERMISSION_MODE", "plan")
    given_a_run_that_reaches_a_landing_conflict(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert modes_of_sessions(runner) == {"plan"}
    assert "plan" in loop_line(loop)


def test_the_flag_wins_over_the_setting(loop, runner, monkeypatch):
    monkeypatch.setenv("SPEC_LOOP_PERMISSION_MODE", "acceptEdits")
    given_a_run_that_reaches_a_landing_conflict(loop)

    ran = loop.run(SPEC, "--bypass")

    assert ran.status == 1
    assert modes_of_sessions(runner) == {"bypassPermissions"}
    assert "bypassPermissions" in loop_line(loop)


@pytest.mark.parametrize("flags", [("--bypass", "--dry-run"), ("--dry-run", "--bypass")])
def test_bypass_and_the_dry_run_go_together_in_either_order(loop, runner, flags):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, *flags)

    assert ran.status == 0, said(ran)
    assert "DRY   no session was run" in ran.out
    assert session_calls(runner) == []


@pytest.mark.parametrize("flags", [("--bypas",), ("--bypass", "--dry-run", "--later")])
def test_an_unknown_argument_still_prints_the_usage(loop, flags):
    ran = loop.run(SPEC, *flags)

    assert ran.status == 64
    assert ran.err == spec_loop.USAGE


LOOP_OVERVIEW = "docs/usage/the-loop.md"


def test_the_stops_page_names_the_bypass_flag():
    text = (ROOT / STOPS_PAGE).read_text(encoding="utf-8")

    assert "--bypass" in text


# A heading inside a fence belongs to an example file, so it never ends the section.
def page_section(text, heading):
    held = []
    fenced = False
    for line in text.split("\n" + heading + "\n", 1)[1].split("\n"):
        if line.startswith("## ") and not fenced:
            break
        if line.startswith("```"):
            fenced = not fenced
        held.append(line)
    return "\n".join(held)


LOOP_FOLDER = "docs/usage/the-loop"

TARGET_BRANCH_PAGE = LOOP_FOLDER + "/target-branch.md"

TRACKER_PAGE = LOOP_FOLDER + "/tracker.md"

GRILL_PAGE = LOOP_FOLDER + "/the-grill.md"

TICKETS_PAGE = LOOP_FOLDER + "/tickets.md"

STEPS_PAGE = LOOP_FOLDER + "/steps.md"

LANDING_PAGE = LOOP_FOLDER + "/landing.md"

DRIFT_CHECK_PAGE = LOOP_FOLDER + "/drift-check.md"

NAME_CHECK_PAGE = LOOP_FOLDER + "/name-check.md"

FULL_RUN_PAGE = LOOP_FOLDER + "/full-run.md"

STOPS_PAGE = LOOP_FOLDER + "/stops.md"

READING_A_RUN_PAGE = LOOP_FOLDER + "/reading-a-run.md"

STEP_MAP_PAGE = LOOP_FOLDER + "/step-map.md"

SESSIONS_PAGE = LOOP_FOLDER + "/sessions.md"

WATCHING_A_RUN_PAGE = LOOP_FOLDER + "/watching-a-run.md"


def test_the_watching_a_run_page_calls_each_loop_a_card_and_never_a_block():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert "The pane draws each loop as a card." in watching
    assert not re.search(r"\b(a|one|its|the|each) block\b", watching, re.IGNORECASE)


def test_the_watching_a_run_page_says_how_the_cards_stack_and_what_each_border_means():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert "Running cards come first, then cards of loops that ended. In each group the newest comes first" in watching
    for border in ["| yellow | running |", "| green | finished |", "| red | stopped |", "| grey | gone |"]:
        assert border in watching, border


def test_the_watching_a_run_page_says_the_pane_reads_the_position_and_the_step_times_and_never_the_log():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert ("The pane reads the Position, `.spec-loop/<spec>/position.json`, and the Step times, "
            "`.spec-loop/<spec>/step-times.jsonl`, every few seconds. It never reads `loop.log`") in watching


def test_the_watching_a_run_page_says_the_bar_counts_the_whole_path_and_a_judge_s_tickets_fill_half_its_share():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert ("The bar counts one share for each of the spec's own tickets, one for each judge that is "
            "not off, and one for the full run.") in watching
    assert ("A judge that filed tickets fills half its share when it is done, and its own tickets fill "
            "the second half as they Land.") in watching
    assert "64% · tickets 4/4 · checks 1/4 · full run to come" in watching


def test_the_watching_a_run_page_says_what_the_path_row_shows():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert ("The path row has one chip for the spec's own tickets, one for each judge in the order the "
            "loop runs them, and one for the full run.") in watching
    assert "deepen · 2 Strong → 2 tickets" in watching
    assert "An off chip is drawn crossed out" in watching


def test_the_watching_a_run_page_says_what_the_step_strip_and_the_time_in_the_step_show():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert ("the step strip: one chip for each step of the ticket, from `build` to `land`. `✓` is a step "
            "that is done, a spinner such as `⠋` is the step the loop is on now, and `○` is a step still to "
            "come.") in watching
    assert ("The time in the step, which is how long the step now has run, and under it a line that says "
            "what the step does.") in watching


def test_the_watching_a_run_page_says_the_ticket_list_splits_in_two_with_each_judge_s_tag():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert ("First come the spec's own tickets. Then come the line `Filed by the checks` and the tickets a "
            "judge filed.") in watching
    assert ("Each ticket a judge filed carries a tag: a diamond, `◆`, and the judge's short name, such as "
            "`◆ deepen`. The tag is drawn in the judge's own colour") in watching


def test_the_watching_a_run_page_draws_a_running_card_with_the_step_strip_and_a_filed_ticket():
    watching = page_text(WATCHING_A_RUN_PAGE)

    assert "✓ build  ✓ review: standards  ⠋ review: spec  ○ rebase, verify, and push\n4m in step\n" in watching
    assert "Filed by the checks\n▶ now     #601 TICKET: Deepen the Position  ◆ deepen\n" in watching


def test_the_watching_a_run_page_says_an_ended_card_folds_into_a_summary_of_the_time_and_the_checks():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert "An ended card folds into a summary, so old loops take little room." in watching
    assert "Spec #589 · finished · 1h 50m · ended 17:00" in watching
    assert "So the time a loop sat stopped does not count." in watching
    assert "`· restarted N times`" in watching
    assert "deepen · 2 Strong → 2 tickets" in watching
    assert "A judge that did not run says `did not run`" in watching


def test_the_watching_a_run_page_says_a_stopped_or_gone_card_keeps_the_stop_line_the_log_and_where_it_stopped():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert ("A stopped card shows the stop line, the path to the log, such as `Log: .spec-loop/589/loop.log`, "
            "and where it stopped") in watching
    assert "A gone card shows the path to the log and the last piece it reached" in watching


def test_the_watching_a_run_page_says_where_the_time_went_with_one_colour_for_each_piece_and_the_longest_piece():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert "Under the judges, the summary shows where the time went. It is one bar across the card." in watching
    assert "Each kind of piece has one colour of its own" in watching
    assert "`■ build · 71% · 30m`" in watching
    assert "The last line names the longest piece: its ticket or its judge, the piece and its time" in watching
    assert "`Longest: #590 build, 22m`" in watching
    assert "A running card shows no bar of where the time went." in watching


def test_the_watching_a_run_page_says_clear_all_finished_clears_finished_cards_only():
    watching = flat(page_text(WATCHING_A_RUN_PAGE))

    assert ("`Clear all finished` clears finished cards only. A stopped or gone card stays, because it "
            "still needs you.") in watching
    assert "It shows only when two or more cards are finished" in watching


@pytest.mark.parametrize("step", ["baseline", "cut", "deepening-check", "simplify-check", "drift-check",
                                  "name-check", "full-run"])
def test_the_watching_a_run_page_names_each_piece_beyond_the_ticket_steps(step):
    watching = page_text(WATCHING_A_RUN_PAGE)

    assert re.search(r"^\| `{}` \| .+ \|$".format(re.escape(step)), watching, re.MULTILINE), step


def loop_folder_pages():
    return sorted((ROOT / LOOP_FOLDER).glob("*.md"))


def test_the_loop_folder_holds_the_pages_split_from_the_loop_page():
    assert {ROOT / TARGET_BRANCH_PAGE, ROOT / TRACKER_PAGE, ROOT / GRILL_PAGE,
            ROOT / TICKETS_PAGE, ROOT / STEPS_PAGE, ROOT / LANDING_PAGE,
            ROOT / DRIFT_CHECK_PAGE, ROOT / NAME_CHECK_PAGE,
            ROOT / FULL_RUN_PAGE, ROOT / STOPS_PAGE, ROOT / READING_A_RUN_PAGE,
            ROOT / STEP_MAP_PAGE, ROOT / SESSIONS_PAGE} <= set(loop_folder_pages())


def page_text(page):
    return (ROOT / page).read_text(encoding="utf-8")


def flat(text):
    return " ".join(text.split())


def test_the_stops_page_holds_when_a_step_fails_the_keep_and_a_denial():
    text = page_text(STOPS_PAGE)

    assert text.startswith("# When a step fails\n")
    for heading in ["\n## Restarting a stopped run: the Keep\n", "\n## A Denial, and `--bypass`\n"]:
        assert heading in text, heading
    assert 'rerun["Rerun: Keep, then build again"]' in text


def test_the_reading_a_run_page_holds_reading_a_run():
    text = page_text(READING_A_RUN_PAGE)

    assert text.startswith("# Reading a run\n")
    assert "The log is `.spec-loop/<spec>/loop.log`." in text


def test_the_reading_a_run_page_links_the_stops_page():
    reading = flat(page_text(READING_A_RUN_PAGE))

    assert "in place of the `SCOPE` line, as [When a step fails](stops.md) shows." in reading
    assert "with no commit to read, as [When a step fails](stops.md) shows." in reading


def test_the_step_map_page_holds_the_step_map():
    text = page_text(STEP_MAP_PAGE)

    assert text.startswith("# The step map\n")
    assert "[Steering](../steering.md) has the detail on each file." in flat(text)


def test_the_overview_holds_only_its_text_its_chart_and_its_table():
    headings = [line for line in page_text(LOOP_OVERVIEW).split("\n") if line.startswith("#")]

    assert headings == ["# The Dev loop", "## The pages of the loop"]


def overview_charts():
    opening = (ROOT / LOOP_OVERVIEW).read_text(encoding="utf-8").split("\n## ", 1)[0]
    return re.findall(r"```mermaid\n(.*?)```", opening, re.DOTALL)


def test_the_overview_says_the_baseline_runs_after_the_fetch_and_before_the_cut():
    assert ("After it fetches the Target branch, and before the Cut, the script checks a "
            "**Baseline**") in flat(page_text(LOOP_OVERVIEW))


def test_the_overview_says_a_machine_that_is_not_ready_stops_the_baseline_with_the_team_s_message():
    assert ("A machine that is not ready stops the run with the `message` your team wrote for "
            "that check, and no Session starts.") in flat(page_text(LOOP_OVERVIEW))


def test_the_overview_shows_the_warning_for_a_suite_file_with_no_baseline():
    assert spec_loop.NO_BASELINE in page_text(LOOP_OVERVIEW)


def test_the_overview_gives_the_stop_line_of_a_red_baseline():
    assert ("ABORT the Target branch <branch> at <sha> fails its Baseline: <command>. It is not the "
            "spec's to mend. Bring a fix onto <branch>, then rerun. See <the kept output>"
            ) in page_text(LOOP_OVERVIEW)


def test_the_overview_says_where_a_red_baseline_s_output_is_kept():
    assert "`.spec-loop/<spec>/baseline.out`" in page_text(LOOP_OVERVIEW)


def test_the_suite_page_describes_the_baseline_key_with_its_command_folder_and_image():
    page = flat(page_text("docs/usage/suite.md"))

    assert ("`baseline` takes a `command`, a `folder` and an `image`, read as a check reads them"
            ) in page


def suite_page_full_run():
    return flat(page_text("docs/usage/suite.md").split("\n## The full run\n")[1].split("\n## ")[0])


def test_the_readme_says_the_suite_runs_once_more_with_every_check_or_the_touched_ones():
    readme = flat(page_text("README.md"))

    assert ("Then the Suite runs once more, every check or only the touched ones, as your Suite file "
            "says.") in readme
    assert "Then the whole Suite runs once more." not in readme


def test_the_suite_page_names_the_full_run_key_its_two_values_and_its_default():
    section = suite_page_full_run()

    assert '`"full-run"` takes `"all"` or `"touched"`. `"all"` is the default' in section
    assert '"full-run": "touched",' in section


def test_the_suite_page_says_a_touched_check_is_measured_from_the_spec_s_base_on_the_target():
    section = suite_page_full_run()

    assert "A **Touched check** is a check with an input that changed after the spec's base commit" in section
    assert "`ignores`" in section
    assert "the Target branch on `origin` when the spec's first run started, and never `main`" in section


def test_the_suite_page_says_no_touched_check_is_green_and_logged():
    section = suite_page_full_run()

    assert "When no check is touched, the full run is green" in section
    assert "checks are touched after the base commit 1f0a3c8e5b22, so none ran" in section


def test_the_suite_page_says_a_change_outside_the_repo_needs_a_touched_check_or_everything():
    section = suite_page_full_run()

    assert "a change outside the repo, such as a new SDK, is found only by a Touched check" in section
    assert "delete the Proofs" in section
    assert 'set `"full-run": "all"`' in section


def test_the_full_run_page_shows_the_touched_log_lines_and_links_the_suite_page():
    page = page_text(FULL_RUN_PAGE)

    assert "FULL  2 of 5 checks are touched after the base commit 1f0a3c8e5b22, and these ran:\n" in page
    assert "FULL  0 of 5 checks are touched after the base commit 1f0a3c8e5b22, so none ran\n" in page
    assert "](../suite.md#the-full-run)" in page


def test_the_suite_page_says_each_readiness_command_also_runs_at_the_start_of_a_run():
    assert ("Each `ready` command also runs at the start of every run, in the "
            "[Baseline](the-loop.md)") in flat(page_text("docs/usage/suite.md"))


def test_the_overview_holds_one_small_chart_of_the_loop():
    charts = overview_charts()
    boxes = set(re.findall(r"\b(\w+)\s*[\[{(]", charts[0])) if charts else set()

    assert len(charts) == 1
    assert 6 <= len(boxes) <= 10, boxes


def test_the_overview_no_longer_holds_the_large_chart():
    text = (ROOT / LOOP_OVERVIEW).read_text(encoding="utf-8")

    for node in ['drift["Drift check', 'names["Name check', 'renames["The rename ticket',
                 'clean["A clean finish']:
        assert node not in text, node


def test_the_stops_and_reading_a_run_pages_link_the_full_run_and_a_clean_finish():
    stopping = flat(page_text(STOPS_PAGE))
    reading = flat(page_text(READING_A_RUN_PAGE))

    assert "[the full run](full-run.md) runs next" in stopping
    assert "`END` comes only on [a clean finish](full-run.md#a-clean-finish)." in reading


def test_the_stops_page_links_the_count_the_gap_round_and_the_name_check():
    stopping = flat(page_text(STOPS_PAGE))

    assert "[counts the drift check's Verdicts](drift-check.md#the-count)" in stopping
    assert "[one round](drift-check.md#the-gap-round)" in stopping
    assert "[the Name check](name-check.md)" in stopping
    assert "[the rename ticket](name-check.md#the-rename-ticket)" in stopping
    assert "[the Name re-check](name-check.md#the-name-re-check)" in stopping


def test_the_reading_a_run_page_links_the_gap_round_and_the_rename_ticket():
    reading = flat(page_text(READING_A_RUN_PAGE))

    assert "[the Gap round](drift-check.md#the-gap-round) adds its lines" in reading
    assert "[the rename ticket](name-check.md#the-rename-ticket) adds its lines" in reading


def test_the_steps_page_holds_the_steps_an_edit_the_run_by_hand_and_the_suite():
    text = (ROOT / STEPS_PAGE).read_text(encoding="utf-8")
    page = " ".join(text.split())

    assert text.startswith("# The steps of one ticket\n")
    assert "\n## The Suite\n" in text
    assert "**An Edit.**" in page
    assert "**The run by hand.**" in page
    assert "[The Suite](../suite.md) has the whole file." in page
    assert "When [the full run](full-run.md) left its worktree in place" in page
    overview = (ROOT / LOOP_OVERVIEW).read_text(encoding="utf-8")
    assert "### The steps of one ticket" not in overview
    assert "### The Suite" not in overview


def test_the_steps_page_says_the_reviews_start_fresh_and_fix_and_finish_resume():
    page = " ".join((ROOT / STEPS_PAGE).read_text(encoding="utf-8").split())

    assert ("The three reviews start Fresh. A review that resumed the build Session would mark its "
            "own work. `fix` and `finish` resume the build Session") in page


@pytest.mark.parametrize("said", [
    "Before it writes code, `build` reads the section and uses each Reusable where it fits.",
    "When one does not fit, it extends that Reusable. When that is wrong too, it builds what the ticket needs.",
    "`spec` checks each line of the section.",
    "[The list at the end of the run](reading-a-run.md) shows it, and so does the ticket's Closing note.",
])
def test_the_steps_page_says_what_the_build_and_the_spec_review_do_with_the_reusables(said):
    assert said in flat(page_section(page_text(STEPS_PAGE), "## The Reusables in a ticket"))


@pytest.mark.parametrize("said", [
    "`build` changes the map in the same change as the code",
    "`spec` checks that the ticket made each change it owes the map.",
])
def test_the_steps_page_says_the_build_changes_the_map_and_the_spec_review_checks_it(said):
    assert said in flat(page_section(page_text(STEPS_PAGE), "### The Reuse map changes with the code"))


def test_the_landing_page_holds_rebasing_and_landing_with_the_push_race_and_the_turn():
    text = (ROOT / LANDING_PAGE).read_text(encoding="utf-8")
    page = " ".join(text.split())

    assert text.startswith("# Rebasing and Landing\n")
    assert "\n## The push race and the Turn\n" in text
    assert "Nothing is pushed unless every step passes." in page
    assert "The **Turn** is the right to push" in page
    assert "## Rebasing and Landing" not in (ROOT / LOOP_OVERVIEW).read_text(encoding="utf-8")


def test_the_stops_page_links_the_round_a_red_suite_goes_on_the_steps_page():
    stopping = flat(page_text(STOPS_PAGE))

    assert "the round a red Suite goes, in [the Suite](steps.md#the-suite)." in stopping


def loop_pages():
    return [ROOT / LOOP_OVERVIEW] + loop_folder_pages()


def session_of_each_call():
    table = page_section(page_text(SESSIONS_PAGE), "## Every call in a run")
    return dict(re.findall(r"^\| `([^`]+)` \| ([^|]+?) \|", table, re.MULTILINE))


def session_the_driver_gives(step):
    if not step.session:
        return "No Session"
    return "Resumed" if step.resumes else "Fresh"


def test_the_sessions_page_says_resumed_exactly_where_the_driver_resumes():
    said = session_of_each_call()

    assert {step.name: said.get(step.name) for step in spec_loop.STEPS} == {
        step.name: session_the_driver_gives(step) for step in spec_loop.STEPS}


def test_the_sessions_page_holds_a_sequence_chart_the_two_call_shapes_and_the_word_fresh():
    text = page_text(SESSIONS_PAGE)

    assert "```mermaid\nsequenceDiagram\n" in text
    assert '`claude -p "<prompt>" --session-id <new id>`' in text
    assert '`claude -p "<prompt>" --resume <build session>`' in text
    assert re.search(r"\bFresh\b", text)


def test_no_page_of_the_loop_says_cold_of_a_session():
    saying = [page.name for page in loop_pages()
              if re.search(r"\bcold\b", page.read_text(encoding="utf-8"), re.IGNORECASE)]

    assert saying == []


def test_no_page_of_the_loop_says_fresh_in_lower_case():
    saying = [page.name for page in loop_pages()
              if re.search(r"\bfresh\b", page.read_text(encoding="utf-8"))]

    assert saying == []


def test_the_grill_page_holds_stage_one_the_grill_the_gate_and_the_spec():
    text = (ROOT / GRILL_PAGE).read_text(encoding="utf-8")

    assert text.startswith("# Stage one: settle the design\n")
    for heading in ["\n## The grill\n", "\n## The gate\n", "\n## The spec\n"]:
        assert heading in text, heading
    assert "## Stage one" not in (ROOT / LOOP_OVERVIEW).read_text(encoding="utf-8")


def test_the_tickets_page_holds_the_cut_picking_claiming_and_the_worktrees():
    text = (ROOT / TICKETS_PAGE).read_text(encoding="utf-8")
    page = " ".join(text.split())

    assert text.startswith("# The tickets\n")
    assert "\n## Worktrees and Job branches\n" in text
    assert "the **Cut**" in page
    assert "**Picking a ticket** is a query, not a judgement." in page
    assert "as [the Tracker](tracker.md#one-loop-to-a-spec-and-a-close) says." in page
    assert "| The Job branch | `spec-loop/<spec>/ticket-<n>` |" in text
    overview = (ROOT / LOOP_OVERVIEW).read_text(encoding="utf-8")
    assert "### The tickets" not in overview
    assert "### Worktrees and Job branches" not in overview


@pytest.mark.parametrize("said", [
    "Each line names the Reusable, its path, what the ticket uses it for, and its trap when it has one.",
    "A ticket with no Reusable to use or make has no such section.",
    "When the map is not filled, the Cut searches the code",
    "It does not write to the map.",
])
def test_the_tickets_page_says_what_the_reusables_section_holds_and_what_an_unfilled_map_changes(said):
    assert said in flat(page_section(page_text(TICKETS_PAGE), "## The Reusables a ticket names"))


def overview_table_links():
    table = page_section((ROOT / LOOP_OVERVIEW).read_text(encoding="utf-8"), "## The pages of the loop")
    return re.findall(r"^\| \[[^\]]+\]\(([^)]+)\) \|", table, re.MULTILINE)


def test_the_overview_s_table_lists_the_pages_in_run_order():
    assert overview_table_links() == ["the-loop/target-branch.md", "the-loop/tracker.md",
                                      "the-loop/sidecar-steering.md",
                                      "the-loop/sidecar-steering.md#share-the-steering-through-a-steering-repo",
                                      "the-loop/the-grill.md", "the-loop/tickets.md",
                                      "the-loop/steps.md", "the-loop/landing.md",
                                      "the-loop/deepening-check.md",
                                      "the-loop/simplify-check.md",
                                      "the-loop/drift-check.md", "the-loop/name-check.md",
                                      "the-loop/full-run.md", "the-loop/stops.md",
                                      "the-loop/reading-a-run.md", "the-loop/watching-a-run.md",
                                      "the-loop/step-map.md",
                                      "the-loop/sessions.md"]


@pytest.mark.parametrize("page", [STOPS_PAGE, FULL_RUN_PAGE, READING_A_RUN_PAGE, LOOP_OVERVIEW])
def test_a_page_about_the_run_names_no_export_line_no_left_line_and_no_export_stop(page):
    text = (ROOT / page).read_text(encoding="utf-8")

    for named in ["EXPORT", "LEFT", "does not apply in the Export", "the Export runs",
                  "what goes onto your branch"]:
        assert named not in text, named


def test_this_repo_s_loop_file_holds_no_export_key():
    loop = json.loads((ROOT / "docs" / "skillworks" / "loop.json").read_text(encoding="utf-8"))

    assert "export" not in loop


def test_each_page_in_the_loop_folder_opens_with_a_link_back_to_the_overview():
    for page in loop_folder_pages():
        lines = [line for line in page.read_text(encoding="utf-8").split("\n") if line.strip()]

        assert lines[0].startswith("# "), page.name
        assert "](../the-loop.md)" in lines[1], page.name


def test_the_target_branch_page_explains_both_kinds_of_target_branch():
    text = (ROOT / TARGET_BRANCH_PAGE).read_text(encoding="utf-8")

    assert text.startswith("# The Target branch\n")
    for named in ["`docs/skillworks/loop.json`", "`target-branch`", "`pr`", "You name the branch and open the pull request"]:
        assert named in text, named
    assert "Pick a branch name when" in text
    assert "Pick `pr` when" in text


def test_the_target_branch_page_says_an_old_spec_value_is_refused_and_how_to_fix_it():
    text = (ROOT / TARGET_BRANCH_PAGE).read_text(encoding="utf-8")

    assert 'write `"target-branch": "pr"` in `docs/skillworks/loop.json`' in text


def test_in_pr_mode_the_target_branch_page_says_you_name_the_branch_at_the_grill_and_many_specs_run_at_once():
    text = " ".join((ROOT / TARGET_BRANCH_PAGE).read_text(encoding="utf-8").split())

    for named in ["you name the spec's branch at the grill", "Skillworks makes it", "many specs at once"]:
        assert named in text, named


def test_in_pr_mode_the_grill_page_says_the_grill_asks_for_the_branch_first_and_never_switches_branch():
    text = " ".join((ROOT / GRILL_PAGE).read_text(encoding="utf-8").split())

    for named in ["the grill asks for the spec's branch name first",
                  "your checkout never switches branch"]:
        assert named in text, named


README_TARGET_BRANCH = (
    "The Target branch is where each ticket Lands. It can be a branch you push to, such as `main`. Or, in PR mode, "
    "you name a branch for each spec, Skillworks makes it, and you open one pull request from it. Either way, you "
    "can grill and loop many specs at once. The specs and tickets live in GitHub Issues, or in Markdown files in "
    "the Sidecar: a folder beside your repo, whose specs never leave your machine.")


def test_the_readme_says_what_the_target_branch_is_in_one_paragraph():
    paragraphs = [" ".join(part.split()) for part in (ROOT / "README.md").read_text(encoding="utf-8").split("\n\n")]

    assert README_TARGET_BRANCH in paragraphs


def test_the_tracker_page_explains_the_files_tracker_beside_github():
    text = (ROOT / TRACKER_PAGE).read_text(encoding="utf-8")

    assert text.startswith("# The Tracker\n")
    for named in ["`docs/skillworks/loop.json`", "`tracker`", "`github`", "`files`", "`.specs/`",
                  "status: open", "blocked-by:", "gitignored", "## Closing note"]:
        assert named in text, named
    assert "Pick `github` when" in text
    assert "Pick `files` when" in text


def test_the_tracker_page_says_the_files_tracker_keeps_no_claims_and_runs_one_loop_to_a_spec():
    text = (ROOT / TRACKER_PAGE).read_text(encoding="utf-8")
    page = " ".join(text.split())

    assert "claimed-by" not in text
    for named in ["The files Tracker keeps no claims.",
                  "`spec-loop` refuses to start a spec that already has a loop running on this machine."]:
        assert named in page, named


@pytest.mark.parametrize("page", [STOPS_PAGE, FULL_RUN_PAGE, READING_A_RUN_PAGE])
def test_a_page_about_the_run_says_a_second_loop_on_a_spec_is_refused(page):
    text = " ".join((ROOT / page).read_text(encoding="utf-8").split())

    assert "already has a loop running" in text


@pytest.mark.parametrize("copy", ["docs/skillworks/issue-tracker.md",
                                  "plugins/skillworks/skills/skillworks-setup/seeds/issue-tracker.md",
                                  "plugins/skillworks/skills/to-tickets/SKILL.md"])
def test_no_copy_of_the_tracker_rules_asks_for_claimed_by(copy):
    text = (ROOT / copy).read_text(encoding="utf-8")

    assert "claimed-by" not in text


def test_the_grill_page_gives_the_counted_shape():
    the_spec = " ".join(page_section((ROOT / GRILL_PAGE).read_text(encoding="utf-8"),
                                     "## The spec").split())

    for named in ["**User Stories**", "**Implementation Decisions**", "**Surfaces**", "`S1`", "`D1`",
                  "starts at 1", "in bold", '"None"', "Testing Decisions are not counted",
                  "turned down"]:
        assert named in the_spec, named


def test_the_tickets_stops_and_sessions_pages_say_the_cut_is_nudged_before_it_stops_the_loop():
    said = [flat(page_text(TICKETS_PAGE)), flat(page_text(STOPS_PAGE)),
            flat(page_text(SESSIONS_PAGE))]

    assert [
        "A spec that still has no tickets after the last Nudge stops the loop" in said[0],
        "A Cut that still filed nothing after two Nudges stops the loop" in said[1],
        "A step of a ticket gets one, and so does the Cut when it filed no ticket." in said[2],
    ] == [True, True, True]


def test_the_check_stops_and_sessions_pages_say_the_checks_are_nudged_before_they_stop_the_loop():
    said = [flat(page_text(DRIFT_CHECK_PAGE)), flat(page_text(NAME_CHECK_PAGE)),
            flat(page_text(STOPS_PAGE)), flat(page_text(SESSIONS_PAGE))]

    assert [
        "the drift check recorded no report, after two Nudges." in said[0],
        "a drift re-check that recorded no new report after two Nudges" in said[0],
        "No report after two Nudges stops the loop" in said[1],
        "A Name re-check that recorded no new report is Nudged" in said[1],
        "A check that still recorded nothing after two Nudges stops the loop" in said[2],
        "The Deepening check, the Simplify check, the drift check and the Name check are Nudged "
        "before they stop the loop" in said[3],
    ] == [True] * 6


def test_the_stops_page_gives_the_stop_for_a_spec_in_another_shape():
    stopping = flat(page_text(STOPS_PAGE))

    assert "the spec's [counted shape](the-grill.md#the-spec)" in stopping
    assert "ABORT spec #200 is not in the shape the loop counts" in stopping


def test_the_stops_page_says_what_an_error_the_driver_did_not_expect_does():
    stopping = flat(page_text(STOPS_PAGE))

    assert [
        "**An error the driver did not expect.**" in stopping,
        "The script opens the ticket again" in stopping,
        "FAIL the driver met an error it did not expect, " in stopping,
        "The full run does not start" in stopping,
        "Rerun with `spec-loop <spec>`" in stopping,
    ] == [True] * 5


def test_the_keep_says_a_closed_ticket_with_no_landed_commit_is_named_to_be_reopened_by_hand():
    keep = flat(page_section(page_text(STOPS_PAGE), "## Restarting a stopped run: the Keep"))

    assert [
        "A ticket closed with no Landed commit gets a `STOP` line that names it" in keep,
        "#203 is closed with no Landed commit. Reopen it, then rerun with: spec-loop 200." in keep,
        "Reopen it by hand, and run the loop again." in keep,
    ] == [True] * 3


def test_the_reading_a_run_page_gives_the_shape_line_and_its_abort():
    reading = page_text(READING_A_RUN_PAGE)

    assert "SHAPE spec #200 holds" in reading
    assert "`ABORT` line" in reading


def test_the_tracker_page_shows_a_spec_file_and_a_ticket_file():
    text = (ROOT / TRACKER_PAGE).read_text(encoding="utf-8")
    shown = re.findall(r"```markdown\n(.*?)```", text, re.DOTALL)

    assert any(block.startswith("---\n") and "# SPEC:" in block for block in shown)
    assert any(block.startswith("---\n") and "# TICKET:" in block for block in shown)


@pytest.mark.parametrize("page", ["docs/usage/setup.md", "docs/usage/steering.md"])
def test_the_setup_and_steering_pages_describe_the_tracker_setting(page):
    text = (ROOT / page).read_text(encoding="utf-8")

    for named in ["`tracker`", "`github`", "`files`", "`.specs/`"]:
        assert named in text, named


def test_the_setup_page_links_the_tracker_page_and_the_target_branch_page():
    text = (ROOT / "docs/usage/setup.md").read_text(encoding="utf-8")

    assert "[The loop](the-loop/tracker.md) says how to choose a Tracker" in text
    assert "[the Target branch](the-loop/target-branch.md) how to choose a Target branch" in text


def test_the_steering_page_links_the_tracker_page():
    text = (ROOT / "docs/usage/steering.md").read_text(encoding="utf-8")

    assert "(the-loop/tracker.md) says how to choose each one." in text


@pytest.mark.parametrize("page, link", [("docs/usage/steering.md", "](the-loop/step-map.md)"),
                                        (SESSIONS_PAGE, "](step-map.md)"),
                                        (LOOP_OVERVIEW, "](the-loop/step-map.md)")])
def test_a_page_that_points_at_what_a_step_reads_links_the_step_map(page, link):
    assert link in page_text(page)


def test_no_page_of_the_user_docs_names_the_old_map():
    pages = sorted((ROOT / "docs" / "usage").rglob("*.md"))
    naming = [page.relative_to(ROOT).as_posix() for page in pages
              if re.search(r"stage[- ]map", page.read_text(encoding="utf-8"), re.IGNORECASE)]

    assert ROOT / STEP_MAP_PAGE in pages
    assert naming == []


def test_the_index_of_the_user_docs_has_one_row_for_the_loop_saying_the_overview_links_each_part():
    rows = [line for line in (ROOT / "docs/usage/README.md").read_text(encoding="utf-8").split("\n")
            if "the-loop" in line]

    assert len(rows) == 1
    assert rows[0].startswith("| [The loop](the-loop.md) |")
    assert "links each part" in rows[0]


def test_the_landing_chart_names_the_target_branch_and_never_main():
    landing = (ROOT / LANDING_PAGE).read_text(encoding="utf-8")
    chart = landing.split("```mermaid\n", 1)[1].split("```", 1)[0]

    assert "Target branch" in chart
    assert re.search(r"\bmain\b", chart) is None


def test_the_loop_page_never_names_main():
    assert re.search(r"\bmain\b", (ROOT / LOOP_OVERVIEW).read_text(encoding="utf-8")) is None


def test_no_page_in_the_loop_folder_but_the_target_branch_page_names_main():
    naming = [page.name for page in loop_folder_pages()
              if re.search(r"\bmain\b", page.read_text(encoding="utf-8"))]

    assert naming == ["target-branch.md"]


def test_the_target_branch_page_names_main_only_as_an_example_of_a_target_branch():
    paragraphs = (ROOT / TARGET_BRANCH_PAGE).read_text(encoding="utf-8").split("\n\n")
    naming = [paragraph for paragraph in paragraphs if re.search(r"\bmain\b", paragraph)]

    assert [paragraph.split("\n")[0] for paragraph in naming] == [
        "**A branch name**, such as `main`, `master` or `develop`. That branch is the Target branch for every",
        "```json"]
    assert '{ "target-branch": "main" }' in naming[1]


# --- what the landing says, and when ----------------------------------------

WAITS = "waits for the Turn"


def given_a_run_that_lands(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    return tracker


# Held in this process, since the OS turns away a second handle on the Turn's file even from here.
def holding_the_turn(loop):
    turn = land_ticket.Turn.of(Subprocess(), loop.repo.work.as_posix(), "main",
                               "spec #200 ticket #199")
    turn.take(lambda holder: None)
    return turn


# Each write is read as it lands, so a case can act the moment the loop says something.
class Heard(io.StringIO):
    def __init__(self, mark):
        super().__init__()
        self.mark = mark
        self.seen = threading.Event()

    def write(self, said):
        written = super().write(said)
        if self.mark in said:
            self.seen.set()
        return written


# The landing blocks on the Turn, so the loop runs beside the case that holds it.
class Beside:
    def __init__(self, loop, *args):
        self.out = Heard(WAITS)
        self.err = io.StringIO()
        self.status = None
        self.thread = threading.Thread(target=self.run, args=(loop, args), daemon=True)
        self.thread.start()

    def run(self, loop, args):
        try:
            self.status = spec_loop.main(
                [str(a) for a in args], loop.runner, self.out, self.err, loop.waits.append,
                loop.clock, loop.replaced)
        finally:
            # A loop that ended without the line must fail the case, not hang it.
            self.out.seen.set()

    def heard(self):
        self.out.seen.wait()

    def ended(self):
        self.thread.join()
        return Ran(self.status, self.out.getvalue(), self.err.getvalue())


def landing_output(loop):
    return (loop.records() / "ticket-168-land.out").read_text(encoding="utf-8")


def stamped_in_log(loop, line):
    return re.search("^" + STAMP + re.escape(line) + "$", loop.log(), re.MULTILINE) is not None


def test_a_line_the_driver_stamps_starts_with_the_date_and_the_time(loop):
    given_a_run_that_lands(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert re.search("^" + STAMP + "DONE  #168 ", loop.log(), re.MULTILINE)


def test_a_loop_waiting_for_the_turn_says_so_in_its_log_while_it_waits(loop):
    given_a_run_that_lands(loop)
    base = git(loop.repo.origin, "rev-parse", "main").strip()
    turn = holding_the_turn(loop)
    try:
        run = Beside(loop, SPEC)
        run.heard()

        assert stamped_in_log(loop, "note  #168 waits for the Turn, which spec #200 ticket #199 holds")
        assert git(loop.repo.origin, "rev-parse", "main").strip() == base
    finally:
        turn.let_go()
    ran = run.ended()

    assert ran.status == 0, said(ran)
    assert "DONE  #168" in loop.log()
    assert git(loop.repo.origin, "log", "-1", "--format=%s", "main").strip() == "Built"


def test_every_line_of_a_landing_that_waited_carries_the_time_in_the_log(loop):
    given_a_run_that_lands(loop)
    turn = holding_the_turn(loop)
    try:
        run = Beside(loop, SPEC)
        run.heard()
    finally:
        turn.let_go()
    run.ended()

    lines = landing_output(loop).splitlines()
    assert len(lines) == 2
    for line in lines:
        assert stamped_in_log(loop, line), line


def test_the_landing_output_of_a_ticket_that_lands_holds_what_the_landing_said(loop):
    given_a_run_that_lands(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert re.fullmatch(
        "ok    #168 landed on main as [0-9a-f]+ in 1 try, holding the Turn for its push\n",
        landing_output(loop))


def test_the_landing_output_of_a_ticket_that_stops_holds_what_the_landing_said(loop):
    given_a_run_that_lands(loop)
    loop.repo.refuse_pushes()

    ran = loop.run(SPEC)

    assert ran.status == 1
    held = landing_output(loop)
    assert held.startswith("FAIL  #168 could not be pushed. Nothing was pushed. git said:\n")
    assert "pre-receive hook declined" in held
    assert held.endswith("\n")
    assert not re.search("^" + STAMP, held, re.MULTILINE)
    for line in held.splitlines():
        assert stamped_in_log(loop, line), line


# --- the full run after a run that landed a ticket ---------------------------

TWO_OPEN_TICKETS = (("168", "open", "TICKET: The dry run prints the plan"),
                    ("169", "open", "TICKET: Blocked behind somebody else's"))


def full_run_tree(loop):
    return loop.repo.tree(SPEC, "full-run").as_posix()


def full_run_calls(loop, name):
    return [call.args for call in loop.runner.made
            if call.args[0] == name and call.where == full_run_tree(loop)]


def full_run_outputs(loop):
    return sorted(loop.records().glob("full-run-*.out"))


# Red in the full run alone, so the ticket's own Suite step still passes.
def given_a_full_run_that_goes_red(loop):
    def answer():
        if loop.runner.where == full_run_tree(loop):
            return Ran(1, "a test failed on this OS\n", "")
        return None
    loop.runner.stub("dotnet", says="the solution passed", does=answer)


# Blocked on another spec, so the loop lands 168 and then stops, stuck on 169.
def given_a_run_that_lands_one_ticket_then_sticks(loop):
    tracker = given_the_tracker_holds(loop, TWO_OPEN_TICKETS)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    asked = tracker.answer

    def answer():
        if "issues/169" in " ".join(loop.runner.calls[-1]) and "blocked_by" in " ".join(
                loop.runner.calls[-1]):
            return Ran(0, "1\n", "")
        return asked()
    loop.runner.stub("gh", does=answer)


# The Proof made on main holds every input the ticket leaves, so only a full run starts dotnet.
def test_a_run_that_landed_a_ticket_runs_the_whole_suite_after_it_trusting_no_proof(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_suite_on_the_target(
        loop, check("dotnet", "test", "Skillworks.slnx", ignores=["built.txt"]))
    earlier = RecordingRunner()
    earlier.stub("dotnet")
    assert Suite(earlier, loop.repo.work).run().passed
    runner.stub("dotnet")
    sessions = Sessions(loop.repo, runner)
    sessions.then[FINISH] = all_of(committed(runner), closed(tracker))

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert [call.where for call in runner.made if call.args[0] == "dotnet"] == [
        full_run_tree(loop)]


def given_the_target_moves_once_the_ticket_has_landed(loop, tracker):
    def answer():
        asked = " ".join(loop.runner.calls[-1])
        if 'select(.state=="open")' in asked and "168" in tracker.closed:
            loop.repo.advance_origin("late")
        return tracker.answer()
    loop.runner.stub("gh", does=answer)


def test_the_full_run_is_on_a_new_worktree_of_the_newest_origin_main(loop, runner):
    tracker = given_a_run_that_lands(loop)
    given_the_target_moves_once_the_ticket_has_landed(loop, tracker)
    heads = []

    def head_of_the_full_run():
        if runner.where == full_run_tree(loop):
            heads.append(git(runner.where, "rev-parse", "HEAD").strip())
    runner.stub("dotnet", does=head_of_the_full_run)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert heads == [git(loop.repo.origin, "rev-parse", "main").strip()]
    assert "late.txt" in git(loop.repo.origin, "ls-tree", "--name-only", heads[0])
    assert not Path(full_run_tree(loop)).exists()


def test_a_run_that_landed_no_ticket_has_no_full_run(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert full_run_calls(loop, "dotnet") == []
    assert "FULL" not in loop.log()


def test_a_run_that_stopped_early_after_landing_a_ticket_still_has_a_full_run(loop):
    given_a_run_that_lands_one_ticket_then_sticks(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "STUCK" in said(ran)
    assert full_run_calls(loop, "dotnet") == [["dotnet", "test", "Skillworks.slnx"]]


def test_a_red_full_run_stops_the_loop_naming_the_red_checks_and_the_landed_tickets(loop):
    given_a_run_that_lands(loop)
    given_a_full_run_that_goes_red(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "the full run of the Suite went red" in said(ran)
    assert "Red: dotnet test Skillworks.slnx" in said(ran)
    assert "Landed in this run: #168" in said(ran)
    [held] = full_run_outputs(loop)
    assert "a test failed on this OS" in held.read_text(encoding="utf-8")


def test_a_red_full_run_tries_no_fix_and_leaves_the_spec_open(loop, runner):
    given_a_run_that_lands(loop)
    given_a_full_run_that_goes_red(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert len(prompts_asking(runner, "/skillworks:implement 168 --fix")) == 1
    assert not runner.built("issue close")
    assert "END" not in loop.log()


def test_the_full_run_runs_once_and_last_after_the_drift_check_and_its_count(loop, runner):
    given_a_run_that_lands(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert len(full_run_calls(loop, "dotnet")) == 1
    log = loop.log()
    assert log.count("FULL  #168 landed in this run") == 1
    assert log.index("drift-check the report is recorded") < log.index("COUNT") < log.index("FULL  #168 landed in this run")
    drift = next(at for at, call in enumerate(runner.made)
                 if call.args[0] == "claude" and call.stdin.startswith("/skillworks:spec-drift-check"))
    full = next(at for at, call in enumerate(runner.made)
                if call.args[0] == "dotnet" and call.where == full_run_tree(loop))
    assert drift < full


def given_a_run_that_lands_and_goes_round(loop, *reports):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    given_a_filed_ticket_that_lands(loop, tracker, sessions, "169")
    given_drift_reports(sessions, tracker, *reports)
    return tracker


def test_a_gap_left_after_the_round_still_gets_the_full_run_and_writes_no_end(loop):
    given_a_run_that_lands_and_goes_round(loop, drift_report(S1="Missing. Not there."),
                                          verdicts_alone(S1="Missing. Not there."))

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert full_run_calls(loop, "dotnet") == [["dotnet", "test", "Skillworks.slnx"]]
    log = loop.log()
    assert "      Gap: S1 is Missing: Not there.\n" in log
    assert "FULL  #168, #169 landed in this run" in log
    assert "FULL  main at" in log
    assert "END" not in log


def test_the_full_run_runs_once_and_last_after_the_gap_round(loop, runner):
    given_a_run_that_lands_and_goes_round(loop, drift_report(S1="Missing"), verdicts_alone(S1="Done"))

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert len(full_run_calls(loop, "dotnet")) == 1
    log = loop.log()
    assert log.index("DONE  #169") < log.index("COUNT the re-check") < log.index("FULL  #168, #169")
    re_check = max(at for at, call in enumerate(runner.made) if call.args[0] == "claude"
                   and call.stdin.startswith("/skillworks:spec-drift-check"))
    full = next(at for at, call in enumerate(runner.made)
                if call.args[0] == "dotnet" and call.where == full_run_tree(loop))
    assert re_check < full


def test_the_full_run_runs_after_the_name_check(loop, runner):
    given_a_run_that_lands(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    log = loop.log()
    assert log.index("name-check no rename is owed") < log.index("FULL  #168 landed in this run")
    names = next(at for at, call in enumerate(runner.made)
                 if call.args[0] == "claude" and call.stdin.startswith(NAME_CHECK))
    full = next(at for at, call in enumerate(runner.made)
                if call.args[0] == "dotnet" and call.where == full_run_tree(loop))
    assert names < full


def given_a_run_that_lands_and_renames(loop, *reports):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    given_a_filed_ticket_that_lands(loop, tracker, sessions, "169")
    given_name_reports(sessions, tracker, *reports)
    return tracker


def test_a_rename_not_made_still_gets_the_full_run_once_and_last_and_writes_no_end(loop, runner):
    given_a_run_that_lands_and_renames(loop, name_report("`Batch`: it now holds a whole spec."),
                                       rename_verdicts(Batch="Not done. It is still there."))

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert full_run_calls(loop, "dotnet") == [["dotnet", "test", "Skillworks.slnx"]]
    log = loop.log()
    assert "      Not made: Batch is Not done: It is still there.\n" in log
    assert "FULL  #168, #169 landed in this run" in log
    assert "END" not in log
    name_re_check = max(at for at, call in enumerate(runner.made) if call.args[0] == "claude"
                       and call.stdin.startswith(NAME_CHECK))
    full = next(at for at, call in enumerate(runner.made)
                if call.args[0] == "dotnet" and call.where == full_run_tree(loop))
    assert name_re_check < full


def test_every_rename_made_is_a_clean_finish_after_the_full_run(loop):
    given_a_run_that_lands_and_renames(loop, name_report("`Batch`: it now holds a whole spec."),
                                       rename_verdicts(Batch="Done"))

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    log = loop.log()
    assert log.index("name-re-check every rename is made") < log.index("FULL  #168, #169 landed")
    assert log.index("FULL  main at") < log.index("END   spec #{}".format(SPEC))


def test_a_red_full_run_after_every_verdict_done_writes_no_end(loop):
    given_a_run_that_lands(loop)
    given_a_full_run_that_goes_red(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    log = loop.log()
    assert "COUNT the spec holds 5 items, and the drift report gives 5 Verdicts" in log
    assert "RED   the full run of the Suite went red" in log
    assert "END" not in log


def test_a_red_full_run_after_an_early_stop_names_why_the_loop_stopped_too(loop):
    given_a_run_that_lands_one_ticket_then_sticks(loop)
    given_a_full_run_that_goes_red(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "Red: dotnet test Skillworks.slnx" in said(ran)
    assert "STUCK" in said(ran)


def test_the_log_shows_the_full_run_and_its_result_before_the_end_line(loop):
    given_a_run_that_lands(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    log = loop.log()
    started = log.index("FULL  #168 landed in this run")
    passed = log.index("FULL  run 1 passed")
    assert started < passed < log.index("END   spec #158 complete")


# --- a Full run of the Touched checks alone -------------------------------------

# The build writes built.txt, so a check that ignores it is touched by nothing the ticket does.
EVERY_PATH = check("dotnet", "test", "Skillworks.slnx")
NOT_BUILT = check("dotnet", "test", "Docs.slnx", ignores=["built.txt"])


def given_a_run_that_lands_under(loop, full_run, *checks):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    write_suite(loop.repo.work, *checks, full_run=full_run)
    git(loop.repo.work, "add", "-A")
    git(loop.repo.work, "commit", "--quiet", "-m", "A Suite that names the Full run's scope")
    git(loop.repo.work, "push", "--quiet", "origin", loop.repo.target)
    loop.runner.stub("dotnet", says="the solution passed")
    sessions = Sessions(loop.repo, loop.runner)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    return tracker


def test_a_touched_full_run_runs_only_the_checks_with_an_input_changed_after_the_base_commit(loop):
    given_a_run_that_lands_under(loop, "touched", EVERY_PATH, NOT_BUILT)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert full_run_calls(loop, "dotnet") == [["dotnet", "test", "Skillworks.slnx"]]


def test_a_resumed_run_finds_the_touched_checks_from_the_first_run_s_base_commit(loop):
    given_a_run_that_lands_under(loop, "touched", NOT_BUILT)
    held = loop.records() / "base.sha"
    held.parent.mkdir(parents=True, exist_ok=True)
    first = git(loop.repo.work, "rev-parse", "origin/" + loop.repo.target).strip()
    held.write_text(first + "\n", encoding="utf-8", newline="\n")
    loop.repo.push_from_elsewhere("early.txt", "early", "Pushed before the run stopped")

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert full_run_calls(loop, "dotnet") == [["dotnet", "test", "Docs.slnx"]]
    assert "after the base commit {},".format(first) in loop.log()


def test_the_touched_full_run_logs_how_many_checks_are_touched_and_names_each_one_it_runs(loop):
    given_a_run_that_lands_under(loop, "touched", EVERY_PATH, NOT_BUILT)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert ("FULL  1 of 2 checks are touched after the base commit {}, and these ran:\n"
            "      dotnet test Skillworks.slnx\n").format(base_of(loop)) in loop.log()


def test_a_touched_full_run_with_no_touched_check_is_green_and_the_spec_completes(loop):
    given_a_run_that_lands_under(loop, "touched", NOT_BUILT)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    log = loop.log()
    assert full_run_calls(loop, "dotnet") == []
    assert ("FULL  0 of 1 checks are touched after the base commit {}, so none ran\n".format(
        base_of(loop))) in log
    assert "END   spec #158 complete" in log


def test_a_full_run_of_every_check_logs_as_it_did_before_the_key(loop):
    given_a_run_that_lands_under(loop, "all", EVERY_PATH, NOT_BUILT)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert sorted(full_run_calls(loop, "dotnet")) == [["dotnet", "test", "Docs.slnx"],
                                                      ["dotnet", "test", "Skillworks.slnx"]]
    assert "touched" not in loop.log()


# --- a full run with a red or a Flake leaves its worktree --------------------

def given_a_full_run_that_flakes(loop):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop, runs=2)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    red = []

    def answer():
        if loop.runner.where == full_run_tree(loop) and not red:
            red.append(True)
            return Ran(1, "a full run test failed once\n", "")
        return None
    loop.runner.stub("dotnet", says="the solution passed", does=answer)
    return tracker


# 169 is blocked in the first loop alone, so each loop lands one ticket and has a full run.
def given_two_loops_that_each_land_a_ticket(loop):
    tracker = given_the_tracker_holds(loop, TWO_OPEN_TICKETS)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    given_a_filed_ticket_that_lands(loop, tracker, sessions, "169")
    blocked = {"169"}
    asked = tracker.answer

    def answer():
        call = " ".join(loop.runner.calls[-1])
        if "blocked_by" in call and any("issues/" + n in call for n in blocked):
            return Ran(0, "1\n", "")
        return asked()
    loop.runner.stub("gh", does=answer)
    return blocked


def given_a_first_loop_whose_full_run_went_red(loop):
    blocked = given_two_loops_that_each_land_a_ticket(loop)
    given_a_full_run_that_goes_red(loop)
    assert loop.run(SPEC).status == 1
    assert Path(full_run_tree(loop)).exists()
    blocked.clear()
    loop.runner.stub("dotnet", says="the solution passed")


def full_run_flake_files(loop):
    return sorted(loop.records().glob("flake-full-run-*.out"))


def test_each_full_run_writes_a_file_of_its_own_and_a_later_loop_empties_none(loop):
    given_a_first_loop_whose_full_run_went_red(loop)
    [first] = full_run_outputs(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert re.fullmatch("full-run-" + FLAKE_STAMP + r"\.out", first.name)
    assert len(full_run_outputs(loop)) == 2
    assert "a test failed on this OS" in first.read_text(encoding="utf-8")


def test_a_full_run_flake_gets_a_flake_line_and_a_kept_red_output_file(loop):
    given_a_full_run_that_flakes(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    [line] = flake_lines(loop)
    assert "FLAKE full-run          dotnet test Skillworks.slnx went red and then passed" in line
    [kept] = full_run_flake_files(loop)
    assert re.fullmatch("flake-full-run-" + FLAKE_STAMP + r"\.out", kept.name)
    assert "a full run test failed once" in kept.read_text(encoding="utf-8")
    assert kept.as_posix() in line


def test_a_full_run_with_a_flake_leaves_its_worktree_and_the_log_names_it(loop):
    given_a_full_run_that_flakes(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert Path(full_run_tree(loop)).exists()
    assert "FULL  its worktree is left at {}".format(full_run_tree(loop)) in loop.log()
    assert "END   spec #158 complete" in loop.log()


def test_a_red_full_run_leaves_its_worktree_and_the_log_names_it(loop):
    given_a_run_that_lands(loop)
    given_a_full_run_that_goes_red(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert Path(full_run_tree(loop)).exists()
    assert "FULL  its worktree is left at {}".format(full_run_tree(loop)) in loop.log()


def test_a_clean_full_run_leaves_no_worktree(loop):
    given_a_run_that_lands(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert not Path(full_run_tree(loop)).exists()
    assert "its worktree is left" not in loop.log()


def test_the_next_full_run_removes_a_left_full_run_worktree_before_it_opens_its_own(loop):
    given_a_first_loop_whose_full_run_went_red(loop)
    (Path(full_run_tree(loop)) / "crash.dmp").write_text("dump\n", encoding="utf-8")

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    log = loop.log()
    removed = log.index("FULL  removed the worktree the last full run left at {}".format(
        full_run_tree(loop)))
    assert log.index("FULL  #169 landed in this run") < removed < log.index("FULL  run 1 passed")
    assert not Path(full_run_tree(loop)).exists()
    assert "KEPT  full-run" not in log
    assert "full-run-kept" not in git(loop.repo.work, "branch", "--list", "spec-loop/*")


def test_a_left_full_run_worktree_that_will_not_go_stops_the_run_naming_it(loop, runner):
    given_a_first_loop_whose_full_run_went_red(loop)
    runner.refuse("worktree remove --force " + full_run_tree(loop), "the folder is in use")
    started = len(runner.made)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert ("FAIL  the worktree the last full run left at {} would not go, so this full run "
            "did not start.".format(full_run_tree(loop))) in said(ran)
    assert [call for call in runner.made[started:]
            if call.args[0] == "dotnet" and call.where == full_run_tree(loop)] == []


# --- the spec's note of the run's Flakes -------------------------------------

def note_calls(runner):
    return [call for call in runner.calls if call[:2] == ["gh", "issue"] and call[2] == "comment"]


def test_a_run_with_flakes_in_a_suite_step_and_the_full_run_adds_one_note_naming_each(loop):
    tracker = given_a_full_run_that_flakes(loop)
    given_a_suite_red_on_its_first_run_alone(loop.runner)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    [note] = tracker.notes
    assert note.startswith("## Flakes\n")
    [in_suite] = flake_files(loop, "suite")
    [in_full_run] = full_run_flake_files(loop)
    assert "- dotnet test Skillworks.slnx, in #168 suite: {}\n".format(in_suite.as_posix()) in note
    assert "- dotnet test Skillworks.slnx, in the full run: {}\n".format(
        in_full_run.as_posix()) in note
    assert "NOTE  spec #158 has a note listing the 2 Flakes of this run" in loop.log()


def test_the_note_names_the_full_runs_left_worktree(loop):
    tracker = given_a_full_run_that_flakes(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    [note] = tracker.notes
    assert "The full run's worktree is left at {}.".format(full_run_tree(loop)) in note


def test_a_run_that_stops_early_with_a_flake_still_adds_the_note(loop, runner):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop, runs=2)
    given_a_suite_red_on_its_first_run_alone(runner)

    ran = loop.run(SPEC)

    assert ran.status == 1
    [note] = tracker.notes
    [kept] = flake_files(loop, "suite")
    assert "in #168 suite: " + kept.as_posix() in note
    assert "worktree" not in note


def test_a_run_with_no_flake_adds_no_note(loop, runner):
    tracker = given_a_run_that_lands(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert tracker.notes == []
    assert note_calls(runner) == []


def test_a_note_the_tracker_turns_down_is_warned_of_and_ends_nothing(loop, runner):
    given_a_full_run_that_flakes(loop)
    runner.refuse("issue comment", "GitHub is down")

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert "WARN  the note listing the Flakes of this run did not reach spec #158" in loop.log()
    assert "END   spec #158 complete" in loop.log()


# --- the Target branch ------------------------------------------------------

def test_a_run_with_no_loop_file_stops_before_it_starts_a_ticket_and_names_the_fix(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    (loop.repo.work / "docs" / "skillworks" / "loop.json").unlink()

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert "FAIL  docs/skillworks/loop.json is missing. Run seed-steering to write it.\n" in loop.log()
    assert "\n\n" not in loop.log()
    assert not runner.built("issue edit")


# --- a Target branch named master --------------------------------------------

# A whole word, since a temporary folder named for a case can hold "main" inside a longer one.
def names_main(said):
    return re.search(r"\bmain\b", said) is not None


def test_a_run_on_master_lands_its_ticket_on_master_and_makes_no_main(master):
    given_a_run_that_lands(master)

    ran = master.run(SPEC)

    assert ran.status == 0, said(ran)
    assert git(master.repo.origin, "log", "-1", "--format=%s", "master").strip() == "Built"
    assert git(master.repo.origin, "for-each-ref", "--format=%(refname)",
               "refs/heads").split() == ["refs/heads/master"]


def test_a_run_on_master_runs_the_full_suite_on_the_newest_origin_master(master, runner):
    tracker = given_a_run_that_lands(master)
    given_the_target_moves_once_the_ticket_has_landed(master, tracker)
    heads = []

    def head_of_the_full_run():
        if runner.where == full_run_tree(master):
            heads.append(git(runner.where, "rev-parse", "HEAD").strip())
    runner.stub("dotnet", does=head_of_the_full_run)

    ran = master.run(SPEC)

    assert ran.status == 0, said(ran)
    assert heads == [git(master.repo.origin, "rev-parse", "master").strip()]
    assert "late.txt" in git(master.repo.origin, "ls-tree", "--name-only", heads[0])


def test_a_run_on_master_names_master_and_never_main(master):
    given_a_run_that_lands(master)
    base = git(master.repo.origin, "rev-parse", "master").strip()

    ran = master.run(SPEC)

    assert ran.status == 0, said(ran)
    assert "the whole Suite runs on the newest origin/master" in master.log()
    assert re.search(r"FULL  master at [0-9a-f]+ passed the whole Suite", master.log())
    assert "Every ticket is on master." in master.log()
    assert "git log --oneline {}..origin/master".format(base) in master.log()
    assert not names_main(said(ran)), said(ran)


def test_a_landing_on_master_that_fails_says_it_did_not_reach_master(master):
    given_a_run_that_lands(master)
    master.repo.refuse_pushes()

    ran = master.run(SPEC)

    assert ran.status == 1
    assert "FAIL  #168 did not reach master." in said(ran)
    assert not names_main(said(ran)), said(ran)


def test_a_red_full_run_on_master_names_master(master):
    given_a_run_that_lands(master)
    given_a_full_run_that_goes_red(master)

    ran = master.run(SPEC)

    assert ran.status == 1
    assert re.search(r"RED   the full run of the Suite went red on master at [0-9a-f]+", said(ran))
    assert not names_main(said(ran)), said(ran)


# --- a spec reviewed as one pull request ------------------------------------

def pull_request_calls(runner):
    return [call for call in runner.started("gh") if call[1] == "pr"]


def test_in_pr_mode_a_ticket_is_cut_from_and_lands_on_the_spec_branch_and_not_main(pr_mode):
    given_a_run_that_lands(pr_mode)
    suite_commit = git(pr_mode.repo.origin, "rev-parse", SPEC_BRANCH).strip()
    main = git(pr_mode.repo.origin, "rev-parse", "main").strip()

    ran = pr_mode.run(SPEC)

    assert ran.status == 0, said(ran)
    assert git(pr_mode.repo.origin, "log", "-1", "--format=%s", SPEC_BRANCH).strip() == "Built"
    assert git(pr_mode.repo.origin, "rev-parse", SPEC_BRANCH + "^").strip() == suite_commit
    assert git(pr_mode.repo.origin, "rev-parse", "main").strip() == main
    assert "Every ticket is on {}.".format(SPEC_BRANCH) in pr_mode.log()


def test_in_pr_mode_the_run_ends_with_the_hint_to_open_the_pull_request_from_the_spec_branch(
        pr_mode):
    given_a_run_that_lands(pr_mode)

    ran = pr_mode.run(SPEC)

    assert ran.status == 0, said(ran)
    assert "PR    open the pull request from {}. A person reviews and merges it.".format(
        SPEC_BRANCH) in pr_mode.log()


def test_in_pr_mode_the_driver_touches_no_pull_request(pr_mode, runner):
    given_a_run_that_lands(pr_mode)

    ran = pr_mode.run(SPEC)

    assert ran.status == 0, said(ran)
    assert pull_request_calls(runner) == []


def test_in_pr_mode_the_run_writes_no_closing_keyword_for_the_pull_request(pr_mode):
    given_a_run_that_lands(pr_mode)

    ran = pr_mode.run(SPEC)

    assert ran.status == 0, said(ran)
    assert "Closes #" not in pr_mode.log()


def test_in_pr_mode_the_spec_is_closed_after_the_drift_check(pr_mode, runner):
    given_a_run_that_lands(pr_mode)

    ran = pr_mode.run(SPEC)

    assert ran.status == 0, said(ran)
    assert call_at(runner, "/skillworks:spec-drift-check") < call_at(runner, "gh issue close {} ".format(SPEC))
    assert "CLOSE spec #{} is closed".format(SPEC) in pr_mode.log()


def test_in_pr_mode_a_spec_that_would_not_close_stops_and_says_how_to_close_it(pr_mode):
    tracker = given_a_run_that_lands(pr_mode)
    tracker.spec_close = Ran(1, "", "HTTP 403\n")

    ran = pr_mode.run(SPEC)

    assert ran.status == 1
    assert "gh issue close {}".format(SPEC) in said(ran)
    assert "HTTP 403" in said(ran)


def test_in_pr_mode_a_spec_that_names_no_branch_stops_before_a_ticket_is_claimed(
        pr_mode, runner):
    tracker = given_the_tracker_holds(pr_mode, ONE_OPEN_TICKET)
    tracker.body = COUNTED

    ran = pr_mode.run(SPEC)

    assert ran.status == 1
    assert "names no branch under ## Branch" in pr_mode.log()
    assert not runner.built("issue edit")


def test_in_pr_mode_the_stop_for_a_spec_that_names_no_branch_says_the_grill_writes_it(pr_mode):
    tracker = given_the_tracker_holds(pr_mode, ONE_OPEN_TICKET)
    tracker.body = COUNTED

    pr_mode.run(SPEC)

    assert "/skillworks:grill writes it" in pr_mode.log()


def test_with_a_branch_name_the_driver_touches_no_pull_request(loop, runner):
    given_a_run_that_lands(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert call_asking(runner, "/skillworks:spec-drift-check") is not None
    assert pull_request_calls(runner) == []
    assert "READY" not in loop.log()


def test_with_a_branch_name_the_driver_leaves_the_spec_issue_open(loop, runner):
    given_a_run_that_lands(loop)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert call_at(runner, "gh issue close {} ".format(SPEC)) == -1


# --- an old export key ------------------------------------------------------

YOUR_BRANCH = "feature/PROJ-12/slug"
SPECS_OWN_BRANCH = "feature/PROJ-12/spec"


def write_loop_holding_export(top, export, target_branch="pr"):
    path = Path(top) / "docs" / "skillworks" / "loop.json"
    path.write_text(json.dumps({"tracker": "github", "target-branch": target_branch, "export": export}),
                    encoding="utf-8", newline="\n")


@pytest.fixture(params=[True, False], ids=["export-true", "export-false"])
def old_export(request, tmp_path, runner, monkeypatch):
    repo = Repo(tmp_path)
    git(repo.work, "branch", YOUR_BRANCH)
    git(repo.work, "checkout", "--quiet", "-b", SPECS_OWN_BRANCH)
    git(repo.work, "push", "--quiet", "origin", SPECS_OWN_BRANCH)
    repo.target = SPECS_OWN_BRANCH
    driven = driver_in(repo, runner, monkeypatch)
    write_loop_holding_export(repo.work, request.param)
    return driven


def given_a_run_that_lands_on_the_spec_s_own_branch(loop):
    tracker = given_the_tracker_holds(loop, ONE_CLOSED_TICKET + ONE_OPEN_TICKET)
    tracker.body = COUNTED + "\n## Branch\n\n`{}`\n".format(SPECS_OWN_BRANCH)
    sessions = given_sessions_that_report(loop)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))


def test_a_run_whatever_its_export_key_ends_with_the_ordinary_end_line(old_export):
    given_a_run_that_lands_on_the_spec_s_own_branch(old_export)

    ran = old_export.run(SPEC)

    assert ran.status == 0, said(ran)
    assert "END   spec #158 complete. Every ticket is on {}.".format(SPECS_OWN_BRANCH) in old_export.log()


def test_a_run_whatever_its_export_key_writes_no_export_and_no_left_line(old_export):
    given_a_run_that_lands_on_the_spec_s_own_branch(old_export)

    ran = old_export.run(SPEC)

    assert ran.status == 0, said(ran)
    assert [line for line in old_export.log().split("\n")
            if unstamped(line).startswith(("EXPORT", "LEFT"))] == []


def test_a_run_whatever_its_export_key_leaves_your_own_branch_where_it_was(old_export):
    given_a_run_that_lands_on_the_spec_s_own_branch(old_export)
    before = git(old_export.repo.work, "rev-parse", YOUR_BRANCH)

    ran = old_export.run(SPEC)

    assert ran.status == 0, said(ran)
    assert git(old_export.repo.work, "rev-parse", YOUR_BRANCH) == before


def test_a_run_whatever_its_export_key_ends_with_the_hint_to_open_the_pull_request(old_export):
    given_a_run_that_lands_on_the_spec_s_own_branch(old_export)

    ran = old_export.run(SPEC)

    assert ran.status == 0, said(ran)
    assert "PR    open the pull request from {}.".format(SPECS_OWN_BRANCH) in old_export.log()


@pytest.mark.parametrize("export", [True, False, "yes"])
def test_an_export_key_beside_a_named_target_branch_passes_preflight(loop, export):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    write_loop_holding_export(loop.repo.work, export, loop.repo.target)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)


# --- the claim --------------------------------------------------------------

def test_a_ticket_is_claimed_and_read_back_after_a_wait(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop)

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert loop.waits == [3]
    assert runner.built("issue edit 168 --add-assignee @me")


# --- the documents held to the step list -------------------------------------

# An ADR records what was decided on a day, so it keeps its old list and is not held here.
LIVE_DOCUMENTS = (
    STEPS_PAGE,
    "plugins/skillworks/skills/what-next/SKILL.md",
)

# A list gone short would leave the walk below silent rather than red, so it is counted first.
LIVE_DOCUMENT_COUNT = 2

# An HTML comment, so a reader of the rendered page never sees it and a writer editing the file does.
STEP_MARK = "<!-- steps -->"


def as_an_arrow(names):
    return " → ".join(names)


def the_step_list():
    return as_an_arrow(step.name for step in spec_loop.STEPS)


# Only the marked line is read, so the prose around it can be reworded freely.
def marked_line(text):
    lines = [line.strip() for line in text.splitlines()]
    marked = [at for at, line in enumerate(lines) if line == STEP_MARK]
    assert len(marked) == 1, "expected one marked line, found {}".format(len(marked))
    return lines[marked[0] + 1]


def given_a_document_marked_with(line):
    return "Prose a writer may reword.\n\n{}\n{}\n\nAnd more of it.\n".format(STEP_MARK, line)


def test_every_live_document_carries_the_step_list_as_its_marked_line():
    assert len(LIVE_DOCUMENTS) == LIVE_DOCUMENT_COUNT

    for path in LIVE_DOCUMENTS:
        held = (ROOT / path).read_text(encoding="utf-8")

        assert marked_line(held) == the_step_list(), path + " does not carry the step list"


def test_a_document_that_missed_a_step_added_to_the_driver_is_caught():
    missing = as_an_arrow(step.name for step in spec_loop.STEPS[:-1])

    assert marked_line(given_a_document_marked_with(missing)) == missing != the_step_list()


def test_a_document_that_holds_the_steps_out_of_order_is_caught():
    turned = as_an_arrow(step.name for step in reversed(spec_loop.STEPS))

    assert marked_line(given_a_document_marked_with(turned)) == turned != the_step_list()


def test_the_prose_around_the_marked_line_is_never_read():
    reworded = given_a_document_marked_with(the_step_list())

    assert marked_line(reworded) == the_step_list()


def test_the_step_list_is_marked_in_the_user_docs_on_the_steps_page_alone():
    marking = [page.relative_to(ROOT).as_posix()
               for page in sorted((ROOT / "docs" / "usage").rglob("*.md"))
               if STEP_MARK in page.read_text(encoding="utf-8")]

    assert marking == [STEPS_PAGE]


# --- the step map held to the step list ---------------------------------------

MAP_MARK = "<!-- step map -->"

STEP_LIST = ROOT / "plugins" / "skillworks" / "scripts" / "steering" / "steps.json"

SEEDS = ROOT / "plugins" / "skillworks" / "skills" / "skillworks-setup" / "seeds"

THE_GRILL = "the Grill"

THE_SPEC_LOOP = "the spec loop"


def listed_steps():
    return json.loads(STEP_LIST.read_text(encoding="utf-8"))["steps"]


def steps_of(listed):
    return [(step["name"], step["stage"], step["on-demand"]) for step in listed]


def map_rows(text):
    lines = [line.strip() for line in text.splitlines()]
    marked = [at for at, line in enumerate(lines) if line == MAP_MARK]
    assert len(marked) == 1, "expected one step map, found {}".format(len(marked))
    rows = []
    for line in lines[marked[0] + 1:]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows[2:]


# Only a backticked path counts as a file, so a setting such as `adr-folder` named beside the paths is not one.
def steps_in_the_map(text):
    steps = []
    for cells in map_rows(text):
        names = re.findall(r"`([^`]+)`", cells[0])
        assert len(names) == 1, cells[0]
        files = [held for held in re.findall(r"`([^`]+)`", cells[3]) if "/" in held]
        steps.append((names[0], cells[1], files))
    return steps


def given_a_map_of(steps):
    rows = "".join("| `{}` | {} | a | {} | c |\n".format(
        name, stage, ", ".join("`{}`".format(path) for path in files) or "Nothing more")
        for name, stage, files in steps)
    return ("Prose.\n\n{}\n| Step | Stage | Always | On demand | Change |\n|---|---|---|---|---|\n{}\n"
            "More.\n").format(MAP_MARK, rows)


def test_the_step_list_holds_the_steps_of_the_dev_loop_in_order():
    assert [(step["name"], step["stage"]) for step in listed_steps()] == [
        ("grill", THE_GRILL), ("gate", THE_GRILL), ("write-spec", THE_GRILL),
        ("cut", THE_SPEC_LOOP), ("build", THE_SPEC_LOOP), ("standards", THE_SPEC_LOOP),
        ("spec", THE_SPEC_LOOP), ("architecture", THE_SPEC_LOOP), ("fix", THE_SPEC_LOOP),
        ("sweep", THE_SPEC_LOOP), ("suite", THE_SPEC_LOOP), ("finish", THE_SPEC_LOOP),
        ("deepening-check", THE_SPEC_LOOP), ("simplify-check", THE_SPEC_LOOP),
        ("drift-check", THE_SPEC_LOOP), ("name-check", THE_SPEC_LOOP)]


def test_the_cut_reads_the_tracker_the_domain_docs_and_the_reuse_map_on_demand():
    held = {step["name"]: step["on-demand"] for step in listed_steps()}

    assert held["cut"] == ["docs/skillworks/issue-tracker.md", "docs/skillworks/domain.md",
                           "docs/skillworks/reuse.md"]


@pytest.mark.parametrize("step", ["grill", "build", "spec"])
def test_the_grill_the_build_and_the_spec_review_each_read_the_reuse_map_on_demand(step):
    held = {step["name"]: step["on-demand"] for step in listed_steps()}

    assert "docs/skillworks/reuse.md" in held[step]


def test_the_deepening_check_reads_its_own_file_the_tracker_and_the_domain_docs_on_demand():
    held = {step["name"]: step["on-demand"] for step in listed_steps()}

    assert held["deepening-check"] == ["docs/skillworks/deepening-check.md",
                                       "docs/skillworks/issue-tracker.md", "docs/skillworks/domain.md"]


def test_the_simplify_check_reads_its_own_file_and_the_tracker_on_demand():
    held = {step["name"]: step["on-demand"] for step in listed_steps()}

    assert held["simplify-check"] == ["docs/skillworks/simplify-check.md", "docs/skillworks/issue-tracker.md"]


def test_the_drift_check_reads_the_loop_file_the_tracker_the_domain_docs_and_the_surfaces_on_demand():
    held = {step["name"]: step["on-demand"] for step in listed_steps()}

    assert held["drift-check"] == ["docs/skillworks/loop.json", "docs/skillworks/issue-tracker.md",
                                   "docs/skillworks/domain.md", "docs/skillworks/surfaces.md"]


def test_the_name_check_reads_the_loop_file_the_tracker_and_the_domain_docs_on_demand():
    held = {step["name"]: step["on-demand"] for step in listed_steps()}

    assert held["name-check"] == ["docs/skillworks/loop.json", "docs/skillworks/issue-tracker.md",
                                  "docs/skillworks/domain.md"]


def test_no_two_steps_in_the_step_list_share_a_name():
    names = [step["name"] for step in listed_steps()]

    assert len(names) == len(set(names))


def test_every_step_in_the_step_list_has_a_one_line_description():
    blank = [step["name"] for step in listed_steps()
             if not step["description"].strip() or "\n" in step["description"]]

    assert blank == []


def test_every_on_demand_path_in_the_step_list_is_a_steering_path():
    stray = [path for step in listed_steps() for path in step["on-demand"]
             if not path.startswith("docs/skillworks/")]

    assert stray == []


def test_the_step_list_names_each_step_the_driver_runs_for_a_ticket_in_its_order():
    names = [step["name"] for step in listed_steps()]
    ticket_steps = names[names.index("build"):names.index("finish") + 1]

    assert ticket_steps == [step.name for step in spec_loop.STEPS]


def test_the_step_map_agrees_with_the_step_list():
    held = page_text(STEP_MAP_PAGE)

    assert steps_in_the_map(held) == steps_of(listed_steps())


def test_the_step_map_lists_no_step_among_what_runs_besides_the_steps():
    besides = page_text(STEP_MAP_PAGE).split("| What runs |", 1)[1].split("\n\n", 1)[0]
    named = [row.split("|")[1].strip().removeprefix("The ").lower().replace(" ", "-")
             for row in besides.splitlines()[2:]]

    assert (len(named), set(named) & {step["name"] for step in listed_steps()}) == (7, set())


def test_a_map_that_misses_a_step_is_caught():
    short = steps_of(listed_steps())[:-1]

    assert steps_in_the_map(given_a_map_of(short)) == short


def test_a_map_that_holds_the_steps_out_of_order_is_caught():
    turned = list(reversed(steps_of(listed_steps())))

    assert steps_in_the_map(given_a_map_of(turned)) == turned


def test_a_map_that_misses_a_file_a_step_reads_on_demand_is_caught():
    steps = steps_of(listed_steps())
    name, stage, files = steps[0]
    steps[0] = (name, stage, files[1:])

    assert steps_in_the_map(given_a_map_of(steps)) == steps


def test_a_setting_named_beside_the_paths_is_not_read_as_a_file():
    steps = steps_of(listed_steps())
    first = "`{}`".format(steps[0][2][0])
    named = given_a_map_of(steps).replace(first, first + ", the folder `adr-folder` names", 1)

    assert steps_in_the_map(named) == steps


def test_the_step_map_is_marked_in_the_user_docs_on_the_step_map_page_alone():
    marking = [page.relative_to(ROOT).as_posix()
               for page in sorted((ROOT / "docs" / "usage").rglob("*.md"))
               if MAP_MARK in page.read_text(encoding="utf-8")]

    assert marking == [STEP_MAP_PAGE]


# The map's Stage column heads cells that hold only the Grill or the spec loop, so its heading is free.
def test_the_step_map_says_stage_only_for_the_grill_and_the_spec_loop():
    pieces = [piece.strip() for piece in re.split(r"\. |\||\n", page_text(STEP_MAP_PAGE))]
    stray = [piece for piece in pieces if re.search(r"\bstages?\b", piece, re.IGNORECASE)
             and piece != "Stage" and "Grill" not in piece and "spec loop" not in piece]

    assert stray == []


# The map describes Machinery, so a copy seeded into a team's repo would go stale there.
def test_no_seed_holds_a_step_map():
    seeds = list(SEEDS.iterdir())
    holding = [seed.name for seed in seeds if MAP_MARK in seed.read_text(encoding="utf-8")]

    assert seeds != []
    assert holding == []


def test_this_repo_s_surfaces_hold_the_step_list():
    surface = flat(page_section(page_text("docs/skillworks/surfaces.md"), "## The step list"))

    assert "**Where it lives:** `plugins/skillworks/scripts/steering/steps.json` and `{}`".format(
        STEP_MAP_PAGE) in surface
    assert ("**The question:** Does this change alter which Steering a step reads, or add, rename or "
            "remove a step?") in surface
    assert ("**What to capture:** Each step that changes, and the files it reads once the change "
            "Lands.") in surface


# --- the command the Plugin puts on PATH ------------------------------------

def test_a_loop_started_below_the_top_of_the_repository_logs_at_the_top(loop, monkeypatch):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    below = loop.repo.work / "src" / "deep"
    below.mkdir(parents=True)
    monkeypatch.chdir(below)

    ran = loop.run(SPEC, "--dry-run")

    assert ran.status == 0, said(ran)
    assert "spec-loop/158/ticket-168" in loop.log()
    assert not (below / ".spec-loop").exists()


def test_the_spec_loop_command_starts_the_driver_in_the_plugin(repo):
    ran = launch("spec-loop", where=repo.work)

    assert ran.status == 64
    assert ran.err == "usage: spec-loop <spec-issue-number> [--dry-run] [--bypass]\n"


# The Plugin reaches repos with no Docker and no flaky tests, so what it tells them holds for any repo.
def test_what_next_leaves_the_reruns_to_the_suite_file_and_names_no_tool_of_this_repo():
    text = (ROOT / "plugins/skillworks/skills/what-next/SKILL.md").read_text(encoding="utf-8")

    assert "Docker" not in text
    assert "`uv`" not in text
    assert "container" not in text
    assert "Suite file sets how many times" in text


# --- the Journal ---------------------------------------------------------------

def journal(loop):
    held = loop.records() / "journal.jsonl"
    if not held.is_file():
        return []
    return [json.loads(line) for line in held.read_text(encoding="utf-8").split("\n") if line]


def journal_lines(loop):
    return (loop.records() / "journal.jsonl").read_text(encoding="utf-8").split("\n")


def entries_of(loop, step):
    return [entry for entry in journal(loop) if entry["step"] == step]


def attempts_of(loop, step):
    return [entry["attempt"] for entry in entries_of(loop, step)]


def test_a_nudged_step_leaves_one_journal_entry_for_each_result(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(
        given_sessions_that_report(loop), "standards", "## Standards. Nothing found.")

    loop.run(SPEC)

    assert [(entry["attempt"], entry["failed"], entry["result"]["result"])
            for entry in entries_of(loop, "standards")] == [
        (0, ["axis-reported"], STOPPED_SHORT), (1, [], "## Standards. Nothing found.")]


def test_a_rerun_adds_journal_entries_and_leaves_the_earlier_ones_unchanged(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = A_BLOCKED
    loop.run(SPEC)
    first = journal_lines(loop)[:-1]

    loop.run(SPEC)

    again = journal_lines(loop)[:-1]
    assert again[:len(first)] == first and len(again) > len(first)


def test_a_journal_entry_holds_every_field_of_a_session_result(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.says["review-spec"] = "\n".join(
        ["## Spec. Nothing found.", A_CHOICE, A_HAND_CHECK, A_DEPARTURE])
    given_a_session_that_was_denied(sessions, "review-spec", A_DENIED_COMMAND)

    loop.run(SPEC)

    entry = dict(entries_of(loop, "spec")[0])
    assert re.fullmatch(STAMP, entry.pop("at") + " ")
    assert entry == {
        "ticket": "168", "spec_step": None, "step": "spec", "attempt": 0, "status": 0,
        "failed": [], "denials": 1, "blocked": None, "choices": [A_CHOICE],
        "hand_checks": [A_HAND_CHECK], "departures": [A_DEPARTURE],
        "result": json.loads(Path(loop.records() / "ticket-168-spec.json").read_text(
            encoding="utf-8"))}


def test_a_blocked_result_is_kept_in_the_journal_with_its_line(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = A_BLOCKED

    loop.run(SPEC)

    assert [entry["blocked"] for entry in entries_of(loop, "build")] == [A_BLOCKED]


def test_a_result_that_is_not_json_is_kept_in_the_journal_as_raw_text(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).garbles.add("implement")

    loop.run(SPEC)

    assert [entry["result"] for entry in entries_of(loop, "build")] == [
        "the session ended before it wrote a result\n"]


def test_the_cut_and_each_of_its_nudges_leave_a_journal_entry(loop):
    given_the_tracker_holds(loop, ())
    given_sessions_that_report(loop)

    loop.run(SPEC)

    assert [(entry["spec_step"], entry["attempt"], entry["failed"])
            for entry in entries_of(loop, "cut")] == [
        ("Cut", n, ["tickets-filed"]) for n in range(3)]


def test_the_drift_check_and_each_of_its_nudges_leave_a_journal_entry(loop):
    drifted(loop, "Looks good to me.\n")

    assert attempts_of(loop, "drift-check") == [0, 1, 2]


def test_the_name_check_and_each_of_its_nudges_leave_a_journal_entry(loop):
    named_back(loop, "Looks good to me.\n")

    assert attempts_of(loop, "name-check") == [0, 1, 2]


def test_a_check_that_recorded_its_report_leaves_one_journal_entry_with_nothing_failed(loop):
    named_back(loop, NO_RENAMES)

    assert [entry["failed"] for entry in entries_of(loop, "name-check")] == [[]]


def test_the_conflict_session_of_the_landing_leaves_a_journal_entry(loop):
    given_a_run_that_reaches_a_landing_conflict(loop)

    loop.run(SPEC)

    assert [(entry["ticket"], entry["attempt"], entry["failed"])
            for entry in entries_of(loop, "resolve")] == [("168", 0, ["none-left-conflicting"])]


def test_the_result_file_of_a_nudged_step_keeps_its_name_and_holds_the_newest_result(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_an_axis_that_stops_short(
        given_sessions_that_report(loop), "standards", "## Standards. Nothing found.")

    loop.run(SPEC)

    assert spec_loop.field(loop.records() / "ticket-168-standards.json", "result") == (
        "## Standards. Nothing found.")


# --- the Steering repo a run pulls ------------------------------------------------

WORDS_RULE = "docs/skillworks/rules/words.md"

NEWER_WORDS = "# Words\n\nA teammate pushed these words.\n"


# The Sidecar is a clone of a real bare repo, so the run's pull meets git as a team member's would.
class SteeringRepo:
    def __init__(self, loop, limit=None):
        self.repo = loop.repo
        self.bare = self.repo.root / "steering.git"
        self.sidecar = self.repo.work.with_name(self.repo.work.name + "-skillworks")
        git(self.repo.root, "init", "--quiet", "--bare", "--initial-branch=main", self.bare.as_posix())
        git(self.repo.root, "clone", "--quiet", "-c", "core.autocrlf=false", self.bare.as_posix(),
            self.sidecar.as_posix())
        self.repo.configure(self.sidecar)
        # Under Sidecar Steering the repo holds no loop.json, or neither copy may win.
        (self.repo.work / "docs" / "skillworks" / "loop.json").unlink()
        write_loop(self.sidecar, self.repo.target)
        if limit is not None:
            path = self.sidecar / "docs" / "skillworks" / "loop.json"
            held = json.loads(path.read_text(encoding="utf-8"))
            held["steering-pull-seconds"] = limit
            path.write_text(json.dumps(held), encoding="utf-8", newline="\n")
        write_steering(self.sidecar)
        given_the_sidecars_rules_load(self.repo.work, self.repo.root / "claude")
        given_the_team_plugin_installed(self.sidecar, self.repo.work, loop.runner)
        git(self.sidecar, "add", "-A")
        git(self.sidecar, "commit", "--quiet", "-m", "The team's Steering")
        git(self.sidecar, "push", "--quiet", "origin", "main")

    def teammate_pushes(self, name, text):
        teammate = self.repo.root / "teammate"
        git(self.repo.root, "clone", "--quiet", "-c", "core.autocrlf=false", self.bare.as_posix(),
            teammate.as_posix())
        self.repo.configure(teammate)
        (teammate / name).write_text(text, encoding="utf-8", newline="\n")
        git(teammate, "commit", "--quiet", "-am", "A teammate's Steering")
        git(teammate, "push", "--quiet", "origin", "main")
        return git(teammate, "rev-parse", "HEAD").strip()

    def gone(self):
        git(self.sidecar, "remote", "set-url", "origin", (self.repo.root / "gone.git").as_posix())

    def commit(self):
        return git(self.sidecar, "rev-parse", "HEAD").strip()


def steering_held_by_the_run(loop):
    return (loop.records() / "steering.sha").read_text(encoding="utf-8").strip()


def pulls_of(runner, sidecar):
    return [call for call in runner.calls if call[:4] == ["git", "-C", sidecar.as_posix(), "pull"]]


def pull_warnings(ran):
    return [unstamped(line) for line in ran.out.split("\n") if "the pull of the Steering repo" in line]


def test_a_run_pulls_the_steering_repo_once_and_its_sessions_read_the_pulled_steering(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    steering = SteeringRepo(loop)
    steering.teammate_pushes(WORDS_RULE, NEWER_WORDS)
    read = []
    sessions.then["--stop-after-tests"] = lambda: read.append(
        (steering.sidecar / WORDS_RULE).read_text(encoding="utf-8"))

    loop.run(SPEC)

    assert (len(pulls_of(runner, steering.sidecar)), read) == (1, [NEWER_WORDS])


def test_a_run_writes_the_sidecar_s_pulled_commit_under_its_records(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    steering = SteeringRepo(loop)
    pushed = steering.teammate_pushes(WORDS_RULE, NEWER_WORDS)

    loop.run(SPEC, "--dry-run")

    assert steering_held_by_the_run(loop) == pushed


def test_a_run_whose_sidecar_has_no_remote_writes_the_sidecar_s_commit_and_pulls_nothing(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    steering = SteeringRepo(loop)
    git(steering.sidecar, "remote", "remove", "origin")

    loop.run(SPEC, "--dry-run")

    assert (steering_held_by_the_run(loop), pulls_of(runner, steering.sidecar)) == (steering.commit(), [])


def test_a_run_whose_steering_repo_is_gone_warns_once_and_goes_on_with_the_files_on_disk(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    steering = SteeringRepo(loop)
    steering.gone()

    ran = loop.run(SPEC, "--dry-run")

    warnings = pull_warnings(ran)
    assert (len(warnings), warnings[0].endswith("The Steering files on disk are read."),
            "DRY   the next ticket is #168" in ran.out) == (1, True, True), said(ran)


def test_a_run_whose_steering_repo_is_gone_still_writes_the_sidecar_s_commit(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    steering = SteeringRepo(loop)
    steering.gone()

    loop.run(SPEC, "--dry-run")

    assert steering_held_by_the_run(loop) == steering.commit()


# It takes git's connection and never answers it, so only the pull's limit can end the pull.
@pytest.fixture
def silent_remote():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    held = []

    def hold():
        while True:
            try:
                held.append(server.accept()[0])
            except OSError:
                return
    threading.Thread(target=hold, daemon=True).start()
    yield "git://127.0.0.1:{}/steering.git".format(server.getsockname()[1])
    for connection in held:
        connection.close()
    server.close()


def test_a_run_whose_steering_repo_never_answers_warns_once_the_pull_runs_past_its_limit(loop, silent_remote):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    steering = SteeringRepo(loop, limit=1)
    git(steering.sidecar, "remote", "set-url", "origin", silent_remote)

    ran = loop.run(SPEC, "--dry-run")

    assert pull_warnings(ran) == [
        "WARN  the pull of the Steering repo into the Sidecar ran past its limit of 1 second. "
        "The Steering files on disk are read."], said(ran)


# The folder above the Sidecar is a git repo, so a git command run in a plain Sidecar would read it.
def given_a_plain_sidecar_below_a_git_repo(loop, team_installed=True):
    sidecar = loop.repo.work.with_name(loop.repo.work.name + "-skillworks")
    (loop.repo.work / "docs" / "skillworks" / "loop.json").unlink()
    write_loop(sidecar, loop.repo.target)
    write_steering(sidecar)
    given_the_sidecars_rules_load(loop.repo.work, loop.repo.root / "claude")
    if team_installed:
        given_the_team_plugin_installed(sidecar, loop.repo.work, loop.runner)
    else:
        given_the_team_plugin(sidecar)
        loop.runner.reply("claude plugin list --json", "[]")
    git(loop.repo.root, "init", "--quiet", "--initial-branch=main")
    return sidecar


@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_a_run_whose_sidecar_holds_no_team_plugin_stops_before_any_ticket_and_says_to_run_setup(loop, flags):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sidecar = given_a_plain_sidecar_below_a_git_repo(loop)
    shutil.rmtree(sidecar / "plugins" / "team")

    ran = loop.run(SPEC, *flags)

    assert (ran.status, "START" in ran.out, "DRY" in ran.out) == (1, False, False), said(ran)
    assert ("ABORT the Sidecar holds no Team plugin at {}/plugins/team/, so no Session of the run would have the "
            "team's skills. Run /skillworks:skillworks-setup again to make it.".format(sidecar.as_posix())) in said(ran)


@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_a_run_whose_team_plugin_is_not_installed_stops_before_any_ticket_with_the_local_install_command(loop, flags):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_plain_sidecar_below_a_git_repo(loop, team_installed=False)

    ran = loop.run(SPEC, *flags)

    assert (ran.status, "START" in ran.out, "DRY" in ran.out) == (1, False, False), said(ran)
    assert ("ABORT team@work-skillworks is not installed on this machine, so no Session of the run would have the "
            "team's skills. Run: claude plugin install team@work-skillworks --scope local") in said(ran)


@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_a_run_whose_team_plugin_holds_rules_stops_before_any_ticket_and_says_where_they_go(loop, flags):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sidecar = given_a_plain_sidecar_below_a_git_repo(loop)
    rules = sidecar / "plugins" / "team" / "rules" / "sql.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("Name every column.\n", encoding="utf-8")

    ran = loop.run(SPEC, *flags)

    assert (ran.status, "START" in ran.out, "DRY" in ran.out) == (1, False, False), said(ran)
    assert ("ABORT the Team plugin holds rules at {}/plugins/team/rules/, which Claude Code never reads from a "
            "plugin. Move them to the Sidecar's docs/skillworks/rules/ instead.".format(sidecar.as_posix())) in said(ran)


def test_a_run_whose_team_plugin_is_there_and_installed_goes_on_to_its_plan(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_plain_sidecar_below_a_git_repo(loop)

    ran = loop.run(SPEC, "--dry-run")

    assert (ran.status, "DRY" in ran.out) == (0, True), said(ran)


def test_a_run_whose_team_hook_has_no_timeout_warns_and_goes_on_to_its_plan(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sidecar = given_a_plain_sidecar_below_a_git_repo(loop)
    hooks = sidecar / "plugins" / "team" / "hooks" / "hooks.json"
    hooks.parent.mkdir(parents=True)
    hooks.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "tidy-up"}]}]}}),
                     encoding="utf-8")

    ran = loop.run(SPEC, "--dry-run")

    assert (ran.status, "DRY" in ran.out, (
        "WARN  the Team plugin's Stop hook tidy-up in {}/plugins/team/hooks/hooks.json has no timeout, so one slow "
        "run of it holds up every step it fires on. Set \"timeout\" on it, in seconds.".format(sidecar.as_posix()))
        in said(ran)) == (0, True, True), said(ran)


def test_a_run_with_steering_in_the_repo_never_asks_for_a_team_plugin(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert (ran.status, "Team plugin" in said(ran), "team@" in said(ran)) == (0, False, False), said(ran)


@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_a_run_whose_main_checkout_has_no_import_stops_before_any_ticket_and_says_to_run_setup(loop, flags):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_plain_sidecar_below_a_git_repo(loop)
    (loop.repo.work / "CLAUDE.local.md").unlink()

    ran = loop.run(SPEC, *flags)

    assert (ran.status, "START" in ran.out, "DRY" in ran.out) == (1, False, False), said(ran)
    assert ("ABORT {}/CLAUDE.local.md has no import of the Sidecar's CLAUDE.md, so the team's rules do not load into "
            "a session. Run /skillworks:skillworks-setup again to write the import."
            .format(loop.repo.work.as_posix())) in said(ran)


@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_a_run_whose_import_is_not_approved_stops_before_any_ticket_and_says_how_to_approve_it(loop, flags):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_plain_sidecar_below_a_git_repo(loop)
    user_file = write_approval(loop.repo.root / "claude", loop.repo.work, approved=False)

    ran = loop.run(SPEC, *flags)

    assert (ran.status, "START" in ran.out, "DRY" in ran.out) == (1, False, False), said(ran)
    assert ("ABORT the import of the Sidecar's CLAUDE.md in {0}/CLAUDE.local.md is not approved, so the team's rules "
            "do not load into a session. Start `claude` in {0} and approve the external import. After a refusal "
            "Claude Code does not ask again. Then, with Claude Code closed, set hasClaudeMdExternalIncludesApproved "
            "to true by hand in {1}, in the entry \"{0}\" under \"projects\"."
            .format(loop.repo.work.as_posix(), user_file.as_posix())) in said(ran)


def test_a_run_whose_sidecar_is_a_plain_folder_writes_no_steering_commit(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_a_plain_sidecar_below_a_git_repo(loop)
    loop.repo.configure(loop.repo.root)
    git(loop.repo.root, "commit", "--quiet", "--allow-empty", "-m", "Above the Sidecar")

    loop.run(SPEC, "--dry-run")

    assert not (loop.records() / "steering.sha").exists()


def test_a_run_whose_sidecar_is_a_plain_folder_pulls_nothing_though_the_folder_above_has_a_remote(loop, runner):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sidecar = given_a_plain_sidecar_below_a_git_repo(loop)
    git(loop.repo.root, "remote", "add", "origin", loop.repo.origin.as_posix())

    loop.run(SPEC, "--dry-run")

    assert pulls_of(runner, sidecar) == []


def test_a_run_without_sidecar_steering_writes_no_steering_commit(loop):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    loop.run(SPEC, "--dry-run")

    assert not (loop.records() / "steering.sha").exists()


# --- the Reuse map -----------------------------------------------------------

FORMS_FILE = "docs/skillworks/reuse/forms.md"

GOOD_ROW = "| Read the base | `base` | `base.py` | |"

BAD_ROW = "| Lay out a form | `Form` | `src/form.py` | It holds no state. |"

SAID_OF_THE_BAD_ROW = "`Form` in docs/skillworks/reuse/forms.md: its path src/form.py is not on main"

ONE_BAD_ROW = "LIST  the Reuse map has 1 bad row. Run /skillworks:update-reuse-map to mend it"

NOT_FILLED = ("LIST  the Reuse map is not filled, so nobody has searched the code for Reusables yet. "
              "Run /skillworks:update-reuse-map to fill it")


def forms_area_holding(*rows):
    return "# Forms\n\n| Need | Use | Path | Trap |\n|---|---|---|---|\n" + "".join(row + "\n" for row in rows)


def write_reuse_map(top, *rows, filled=True, area_file=True):
    index = (SEEDS / "reuse.md").read_text(encoding="utf-8")
    if filled:
        index = index.replace("filled: false", "filled: true")
    if rows or not area_file:
        ruled = "| Area | What it covers | File |\n|---|---|---|\n"
        index = index.replace(ruled, ruled + "| Forms | Laying out a form | `{}` |\n".format(FORMS_FILE))
    path = Path(top) / "docs" / "skillworks" / "reuse.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(index, encoding="utf-8", newline="\n")
    if rows and area_file:
        held = Path(top) / FORMS_FILE
        held.parent.mkdir(parents=True, exist_ok=True)
        held.write_text(forms_area_holding(*rows), encoding="utf-8", newline="\n")


# The Sessions read the map in worktrees cut from origin, so a case about its rows puts it there.
def given_a_reuse_map(loop, *rows, **shape):
    write_reuse_map(loop.repo.work, *rows, **shape)
    git(loop.repo.work, "add", "docs/skillworks")
    git(loop.repo.work, "commit", "--quiet", "-m", "The Reuse map")
    git(loop.repo.work, "push", "--quiet", "origin", loop.repo.target)


def finished(loop):
    given_the_tracker_holds(loop, ONE_CLOSED_TICKET)
    given_sessions_that_report(loop)
    given_the_closed_ticket_landed_after_the_base(loop)
    return loop.run(SPEC)


def stopped_at_the_first_ticket(loop, *lines):
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = "\n".join((A_BLOCKED,) + lines)
    return loop.run(SPEC)


def map_lines(loop):
    return [unstamped(line) for line in loop.log().split("\n") if "Reuse map" in line]


def test_a_run_with_a_bad_row_finishes_and_lists_the_row_with_the_command_that_mends_it(loop):
    given_a_reuse_map(loop, GOOD_ROW, BAD_ROW)

    ran = finished(loop)

    assert ran.status == 0, said(ran)
    assert last_stamped(loop) == ONE_BAD_ROW
    assert lines_under(loop, ONE_BAD_ROW) == ["      " + SAID_OF_THE_BAD_ROW]


def test_a_run_that_stops_lists_the_bad_rows_after_the_stop(loop):
    given_a_reuse_map(loop, BAD_ROW)

    ran = stopped_at_the_first_ticket(loop)

    assert ran.status == 1
    assert last_stamped(loop) == ONE_BAD_ROW


@pytest.mark.parametrize("path", ["src/forms", "src/forms/", "src/forms/box one é.py"])
def test_a_row_whose_path_is_a_folder_or_a_file_on_the_target_branch_is_no_bad_row(loop, path):
    (loop.repo.work / "src" / "forms").mkdir(parents=True)
    loop.repo.write_commit(loop.repo.work, "src/forms/box one é.py", "box = 1", "A form")
    given_a_reuse_map(loop, BAD_ROW, "| Lay out a box | `Box` | `{}` | |".format(path))

    finished(loop)

    assert lines_under(loop, ONE_BAD_ROW) == ["      " + SAID_OF_THE_BAD_ROW]


def test_a_row_whose_path_is_only_in_the_checkout_is_a_bad_row(loop):
    given_a_reuse_map(loop, BAD_ROW)
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    given_sessions_that_report(loop).says["implement"] = A_BLOCKED
    # Written last, because the Suite above is committed and pushed with every file in the checkout.
    (loop.repo.work / "src").mkdir()
    (loop.repo.work / "src" / "form.py").write_text("form = 1\n", encoding="utf-8")

    loop.run(SPEC)

    assert lines_under(loop, ONE_BAD_ROW) == ["      " + SAID_OF_THE_BAD_ROW]


def test_an_area_whose_file_is_missing_is_listed_as_a_bad_row_and_the_run_finishes(loop):
    given_a_reuse_map(loop, area_file=False)

    ran = finished(loop)

    assert ran.status == 0, said(ran)
    assert lines_under(loop, ONE_BAD_ROW) == [
        "      the area Forms: its file docs/skillworks/reuse/forms.md is missing"]


def test_a_malformed_row_is_listed_and_the_run_finishes(loop):
    given_a_reuse_map(loop, "| Send a mail | `Mailer`", "| Send a letter", BAD_ROW)

    ran = finished(loop)

    assert ran.status == 0, said(ran)
    assert lines_under(
        loop, "LIST  the Reuse map has 3 bad rows. Run /skillworks:update-reuse-map to mend them") == [
            "      `Mailer` in docs/skillworks/reuse/forms.md: it names no path",
            "      the row for \"Send a letter\" in docs/skillworks/reuse/forms.md: it names no path",
            "      " + SAID_OF_THE_BAD_ROW]


def test_a_run_whose_map_is_not_filled_finishes_and_names_the_command_that_fills_it(loop):
    given_a_reuse_map(loop, filled=False)

    ran = finished(loop)

    assert ran.status == 0, said(ran)
    assert map_lines(loop) == [NOT_FILLED]


def test_a_run_that_stops_says_the_map_is_not_filled_after_the_stop(loop):
    given_a_reuse_map(loop, filled=False)

    stopped_at_the_first_ticket(loop)

    assert last_stamped(loop) == NOT_FILLED


def test_a_map_not_filled_that_holds_a_bad_row_says_both(loop):
    given_a_reuse_map(loop, BAD_ROW, filled=False)

    finished(loop)

    assert map_lines(loop) == [ONE_BAD_ROW, NOT_FILLED]


def test_a_filled_map_with_no_bad_row_adds_nothing_to_the_log(loop):
    given_a_reuse_map(loop, GOOD_ROW)

    finished(loop)

    assert map_lines(loop) == []


def test_what_the_run_says_of_the_map_comes_after_the_list_its_sessions_wrote(loop):
    given_a_reuse_map(loop, BAD_ROW)

    stopped_at_the_first_ticket(loop, A_CHOICE)

    said_at_the_end = [unstamped(line) for line in loop.log().split("\n") if unstamped(line).startswith("LIST")]
    assert said_at_the_end == [
        "LIST  this run wrote 0 Departures, made 1 Choice and named 0 Hand checks", ONE_BAD_ROW]


def test_the_cut_is_handed_the_bad_rows_and_told_to_use_none_of_them(loop, runner):
    given_a_reuse_map(loop, GOOD_ROW, BAD_ROW)

    cut_and_built(loop)

    assert prompt_asking(runner, CUT_TICKETS).endswith(
        "\n\n## The bad rows of the Reuse map\n\nEach line below names a row or an area file of the Reuse map "
        "that points to nothing. Use none of them, name none of them in a ticket, and mend none of them.\n\n"
        + SAID_OF_THE_BAD_ROW + "\n")


def test_the_cut_is_handed_nothing_about_the_map_when_no_row_is_bad(loop, runner):
    given_a_reuse_map(loop, GOOD_ROW, filled=False)

    cut_and_built(loop)

    assert "Reuse map" not in prompt_asking(runner, CUT_TICKETS)


def test_under_sidecar_steering_the_map_is_read_from_the_sidecar(loop):
    given_a_reuse_map(loop, filled=False)
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    write_reuse_map(given_a_plain_sidecar_below_a_git_repo(loop), BAD_ROW)

    loop.run(SPEC)

    assert (map_lines(loop), lines_under(loop, ONE_BAD_ROW)) == (
        [ONE_BAD_ROW], ["      " + SAID_OF_THE_BAD_ROW])


ONE_CHANGE = "LIST  this run wrote 1 change to the Reuse map"

LAYOUT_ROW = "| Lay out a page | `Layout` | `src/layout.py` | |"

SAID_OF_THE_NEW_ROW = "      #168 added `Layout` to docs/skillworks/reuse/forms.md, at src/layout.py"


def given_a_ticket_that_writes_the_map(loop, *rows, **shape):
    tracker = given_the_tracker_holds(loop, ONE_OPEN_TICKET)
    sessions = given_sessions_that_report(loop)
    sessions.then["--stop-after-tests"] = lambda: write_reuse_map(loop.runner.where, *rows, **shape)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))
    return sessions, tracker


def test_the_end_of_the_run_lists_a_row_a_landed_ticket_added_to_the_map(loop):
    given_a_reuse_map(loop, GOOD_ROW)
    given_a_ticket_that_writes_the_map(loop, GOOD_ROW, LAYOUT_ROW)

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert (map_lines(loop), lines_under(loop, ONE_CHANGE)) == ([ONE_CHANGE], [SAID_OF_THE_NEW_ROW])


def test_the_first_row_of_a_new_area_is_listed_and_the_map_still_reads_as_not_filled(loop):
    given_a_reuse_map(loop, filled=False)
    given_a_ticket_that_writes_the_map(loop, LAYOUT_ROW, filled=False)

    loop.run(SPEC)

    assert (map_lines(loop), lines_under(loop, ONE_CHANGE)) == ([ONE_CHANGE, NOT_FILLED], [SAID_OF_THE_NEW_ROW])


def test_the_end_of_the_run_lists_each_row_a_landed_ticket_changed_or_removed(loop):
    given_a_reuse_map(loop, GOOD_ROW, LAYOUT_ROW, "| Send a mail | `Mailer` | `base.py` | |")
    given_a_ticket_that_writes_the_map(
        loop, GOOD_ROW.replace("base.py", "built.txt"), "| Send a mail | `Post` | `built.txt` | |")

    loop.run(SPEC)

    assert lines_under(loop, "LIST  this run wrote 3 changes to the Reuse map") == [
        "      #168 changed `base` in docs/skillworks/reuse/forms.md, now at built.txt",
        "      #168 changed `Mailer` to `Post` in docs/skillworks/reuse/forms.md, now at built.txt",
        "      #168 removed `Layout` from docs/skillworks/reuse/forms.md"]


def test_a_run_that_stops_after_a_ticket_landed_still_lists_the_row_it_wrote(loop):
    given_a_reuse_map(loop, GOOD_ROW)
    tracker = given_the_tracker_holds(loop, TWO_OPEN_TICKETS)
    sessions = given_sessions_that_report(loop)
    sessions.then["168 --stop-after-tests"] = lambda: write_reuse_map(loop.runner.where, GOOD_ROW, LAYOUT_ROW)
    # Nothing commits ticket 169, so the run stops at its finish.
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))

    ran = loop.run(SPEC)

    assert ran.status == 1, said(ran)
    assert lines_under(loop, ONE_CHANGE) == [SAID_OF_THE_NEW_ROW]


def test_a_ticket_that_does_not_land_adds_no_row_to_the_list(loop):
    given_a_reuse_map(loop, GOOD_ROW)
    given_a_ticket_that_writes_the_map(loop, GOOD_ROW, LAYOUT_ROW)
    loop.repo.refuse_pushes()

    ran = loop.run(SPEC)

    assert ran.status == 1
    assert map_lines(loop) == []


def test_a_row_somebody_else_landed_while_the_ticket_was_built_is_not_listed(loop):
    given_a_reuse_map(loop, GOOD_ROW)
    sessions, tracker = given_a_ticket_that_writes_the_map(loop, GOOD_ROW)
    sessions.then[FINISH] = all_of(
        committed(loop.runner), closed(tracker),
        lambda: loop.repo.push_from_elsewhere(
            FORMS_FILE, forms_area_holding(GOOD_ROW, LAYOUT_ROW), "A row by hand"))

    ran = loop.run(SPEC)

    assert ran.status == 0, said(ran)
    assert map_lines(loop) == []


def test_under_sidecar_steering_a_ticket_that_lands_in_the_run_writes_no_row(loop):
    given_a_reuse_map(loop, GOOD_ROW)
    given_a_ticket_that_writes_the_map(loop, GOOD_ROW, LAYOUT_ROW)
    sidecar = given_a_plain_sidecar_below_a_git_repo(loop)
    write_reuse_map(sidecar, GOOD_ROW)
    write_suite(sidecar, project_suite()[0])

    ran = loop.run(SPEC)

    assert ("DONE  #168" in loop.log(), map_lines(loop), forms_in(sidecar)) == (
        True, [], forms_area_holding(GOOD_ROW)), said(ran)


ADDED ={"kind": "added", "area": "Forms", "need": "Lay out a page", "use": "Layout", "path": "src/layout.py"}

MOVED = {"kind": "moved", "old-use": "Mailer", "old-path": "src/mailer.py", "use": "Post", "path": "src/post.py"}

REMOVED = {"kind": "removed", "use": "OldForm", "path": "src/old_form.py"}

ONE_WAITS = "LIST  1 change to the Reuse map waits for its branch to merge"

SAID_OF_THE_WAITING_ROW = "      #168 added `Layout` to the area Forms, at src/layout.py, waiting for main"


def write_change_file(where, text):
    path = Path(where) / ".spec-loop" / "reuse-map-changes.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def given_a_ticket_that_writes_a_change_file(loop, *changes, text=None, tickets=ONE_OPEN_TICKET):
    given_a_reuse_map(loop, GOOD_ROW)
    tracker = given_the_tracker_holds(loop, tickets)
    sessions = given_sessions_that_report(loop)
    sessions.then["168 --stop-after-tests"] = lambda: write_change_file(
        loop.runner.where, json.dumps({"changes": changes}) if text is None else text)
    sessions.then[FINISH] = all_of(committed(loop.runner), closed(tracker))


def given_the_steering_sits_in_the_sidecar(loop):
    sidecar = given_a_plain_sidecar_below_a_git_repo(loop)
    write_reuse_map(sidecar, GOOD_ROW)
    write_suite(sidecar, project_suite()[0])
    return sidecar


def waiting_in(sidecar):
    path = sidecar / "waiting-map-changes.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


@pytest.mark.parametrize("with_a_steering_repo", [False, True])
def test_a_landed_tickets_map_changes_wait_in_the_sidecar_with_the_spec_the_ticket_and_the_branch(
        loop, with_a_steering_repo):
    given_a_ticket_that_writes_a_change_file(loop, ADDED, MOVED, REMOVED)
    sidecar = given_the_steering_sits_in_the_sidecar(loop)
    if with_a_steering_repo:
        loop.repo.make_the_sidecar_a_git_repo(sidecar, ".gitignore", ".specs/\n")

    ran = loop.run(SPEC)

    assert waiting_in(sidecar) == [
        {"spec": SPEC, "ticket": "#168", "branch": "main", "change": change}
        for change in (ADDED, MOVED, REMOVED)], said(ran)


def test_the_end_of_the_run_lists_each_waiting_change_and_the_branch_it_waits_for(loop):
    given_a_ticket_that_writes_a_change_file(loop, ADDED, MOVED, REMOVED)
    given_the_steering_sits_in_the_sidecar(loop)

    loop.run(SPEC)

    several_wait = "LIST  3 changes to the Reuse map wait for their branch to merge"
    assert (map_lines(loop), lines_under(loop, several_wait)) == ([several_wait], [
        SAID_OF_THE_WAITING_ROW,
        "      #168 changed `Mailer` to `Post`, now at src/post.py, waiting for main",
        "      #168 removed `OldForm`, which was at src/old_form.py, waiting for main"])


def test_a_run_that_stops_lists_a_change_an_earlier_run_left_waiting(loop):
    given_a_reuse_map(loop, GOOD_ROW)
    sidecar = given_the_steering_sits_in_the_sidecar(loop)
    leave_waiting(sidecar, ADDED, branch="feature/é")

    ran = stopped_at_the_first_ticket(loop)

    assert (ran.status, lines_under(loop, ONE_WAITS)) == (
        1, ["      7/2 added `Layout` to the area Forms, at src/layout.py, waiting for feature/é"])


def test_a_ticket_that_does_not_land_leaves_no_change_waiting(loop):
    given_a_ticket_that_writes_a_change_file(loop, ADDED)
    sidecar = given_the_steering_sits_in_the_sidecar(loop)
    loop.repo.refuse_pushes()

    ran = loop.run(SPEC)

    assert ("did not reach main" in loop.log(), waiting_in(sidecar), map_lines(loop)) == (True, [], []), said(ran)


def test_a_change_the_same_ticket_already_left_waiting_is_not_added_again(loop):
    given_a_ticket_that_writes_a_change_file(loop, ADDED, ADDED, REMOVED)
    sidecar = given_the_steering_sits_in_the_sidecar(loop)
    already = {"spec": SPEC, "ticket": "#168", "branch": "main", "change": ADDED}
    (sidecar / "waiting-map-changes.jsonl").write_text(json.dumps(already) + "\n", encoding="utf-8", newline="\n")

    loop.run(SPEC)

    assert waiting_in(sidecar) == [already, {**already, "change": REMOVED}]


def test_a_change_whose_text_holds_a_hidden_line_break_is_still_listed_at_the_end_of_the_run(loop):
    given_a_ticket_that_writes_a_change_file(loop, {**ADDED, "trap": "UTC only.\u2028Never local."})
    given_the_steering_sits_in_the_sidecar(loop)

    loop.run(SPEC)

    assert lines_under(loop, ONE_WAITS) == [SAID_OF_THE_WAITING_ROW]


@pytest.mark.parametrize("text, fault", [
    ("{not json", "it is not JSON"),
    (json.dumps({"changes": [{"kind": "added", "area": "Forms"}]}), 'change 1: it names no "need"'),
])
def test_a_change_file_that_cannot_be_read_gives_a_warning_and_the_run_goes_on(loop, text, fault):
    given_a_ticket_that_writes_a_change_file(loop, text=text)
    sidecar = given_the_steering_sits_in_the_sidecar(loop)

    ran = loop.run(SPEC)

    [warned] = [line for line in map_lines(loop) if line.startswith("WARN")]
    assert (".spec-loop/reuse-map-changes.json cannot be read: " + fault in warned,
            "DONE  #168" in loop.log(), waiting_in(sidecar)) == (True, True, []), said(ran)


# Git answers the landing itself, so it can only turn the Sidecar's question down once the push is done.
def refuse_the_sidecar_after_the_push(runner):
    def answer():
        call = runner.made[-1]
        ran = runner.real.run(*call)
        if "HEAD:main" in call.args:
            runner.refuse("worktree list", "fatal: not a git repository", times=1)
        return ran
    runner.stub("git", does=answer)


def test_a_change_the_sidecar_will_not_keep_gives_a_warning_with_no_fail_mark_and_the_run_goes_on(loop):
    given_a_ticket_that_writes_a_change_file(loop, ADDED)
    sidecar = given_the_steering_sits_in_the_sidecar(loop)
    refuse_the_sidecar_after_the_push(loop.runner)

    ran = loop.run(SPEC)

    [warned] = [line for line in map_lines(loop) if line.startswith("WARN")]
    assert (re.search("the Sidecar would not keep it: (FAIL)?.* is not in a git repository", warned)[1],
            "DONE  #168" in loop.log(), waiting_in(sidecar)) == (None, True, []), said(ran)


def test_with_the_steering_in_the_repo_no_change_is_put_on_the_waiting_list(loop):
    given_a_ticket_that_writes_a_change_file(loop, ADDED)

    ran = loop.run(SPEC)

    sidecar = loop.repo.work.with_name(loop.repo.work.name + "-skillworks")
    assert (ran.status, waiting_in(sidecar), map_lines(loop)) == (0, [], []), said(ran)


# --- the waiting changes a run writes when it starts -------------------------

# Its path is on the default branch, so a run that starts now can write it.
READY = {**MOVED, "old-use": "Form", "old-path": "src/form.py", "use": "Sheet", "path": "base.py"}

SHEET_ROW = "| Lay out a form | `Sheet` | `base.py` | It holds no state. |"

SAID_OF_THE_READY_ROW = ("      7/2 changed `Form` to `Sheet` in docs/skillworks/reuse/forms.md, now at base.py")


def leave_waiting(sidecar, change, branch="feature/forms"):
    (sidecar / "waiting-map-changes.jsonl").write_text(json.dumps(
        {"spec": "7", "ticket": "7/2", "branch": branch, "change": change}) + "\n",
        encoding="utf-8", newline="\n")


def given_a_ready_change_to_a_bad_row(loop):
    sidecar = given_the_steering_sits_in_the_sidecar(loop)
    write_reuse_map(sidecar, BAD_ROW)
    leave_waiting(sidecar, READY)
    return sidecar


def forms_in(sidecar):
    return (sidecar / FORMS_FILE).read_text(encoding="utf-8")


def test_a_run_writes_a_ready_change_before_it_checks_the_rows_and_lists_it_as_written(loop):
    sidecar = given_a_ready_change_to_a_bad_row(loop)

    ran = stopped_at_the_first_ticket(loop)

    assert (forms_in(sidecar), waiting_in(sidecar)) == (forms_area_holding(SHEET_ROW), []), said(ran)
    assert (map_lines(loop), lines_under(loop, ONE_CHANGE)) == ([ONE_CHANGE], [SAID_OF_THE_READY_ROW])


def test_a_run_never_clears_a_waiting_change_whose_branch_is_gone_from_origin(loop):
    sidecar = given_the_steering_sits_in_the_sidecar(loop)
    write_reuse_map(sidecar, GOOD_ROW)
    leave_waiting(sidecar, ADDED)

    ran = stopped_at_the_first_ticket(loop)

    assert [entry["change"] for entry in waiting_in(sidecar)] == [ADDED], said(ran)


def test_the_cut_reads_a_map_that_already_holds_the_ready_change(loop, runner):
    given_a_ready_change_to_a_bad_row(loop)

    cut_and_built(loop)

    assert "Reuse map" not in prompt_asking(runner, CUT_TICKETS)


def test_a_dry_run_writes_no_waiting_change(loop):
    sidecar = given_a_ready_change_to_a_bad_row(loop)
    given_the_tracker_holds(loop, ONE_OPEN_TICKET)

    ran = loop.run(SPEC, "--dry-run")

    assert (forms_in(sidecar), waiting_in(sidecar)) == (forms_area_holding(BAD_ROW), [
        {"spec": "7", "ticket": "7/2", "branch": "feature/forms", "change": READY}]), said(ran)


def test_a_run_that_cannot_ask_origin_for_its_default_branch_warns_and_goes_on(loop):
    given_a_ticket_that_writes_a_change_file(loop)
    sidecar = given_a_ready_change_to_a_bad_row(loop)
    loop.runner.refuse("ls-remote --symref", "fatal: unable to access origin")

    ran = loop.run(SPEC)

    [warned] = [line for line in map_lines(loop) if line.startswith("WARN")]
    assert ("no waiting change was written to the Reuse map" in warned, "fatal: unable to access origin" in warned,
            "DONE  #168" in loop.log(), len(waiting_in(sidecar))) == (True, True, True, 1), said(ran)


def push_reminders(loop):
    return [line for line in map_lines(loop) if "commit and push" in line]


def given_a_steering_repo_with_a_map(loop, *rows):
    steering = SteeringRepo(loop)
    write_reuse_map(steering.sidecar, *rows)
    git(steering.sidecar, "add", "docs/skillworks")
    git(steering.sidecar, "commit", "--quiet", "-m", "The Reuse map")
    git(steering.sidecar, "push", "--quiet", "origin", "main")
    return steering


def test_a_run_writes_a_ready_change_onto_the_map_its_pull_brought_and_commits_nothing(loop):
    steering = given_a_steering_repo_with_a_map(loop, BAD_ROW)
    pushed = steering.teammate_pushes(FORMS_FILE, forms_area_holding(GOOD_ROW, BAD_ROW))
    leave_waiting(steering.sidecar, READY)

    stopped_at_the_first_ticket(loop)

    assert (forms_in(steering.sidecar), steering.commit(), git(steering.bare, "rev-parse", "main").strip()) == (
        forms_area_holding(GOOD_ROW, SHEET_ROW), pushed, pushed)


def test_a_run_whose_steering_repo_holds_an_uncommitted_map_says_to_commit_and_push_it(loop):
    steering = given_a_steering_repo_with_a_map(loop, BAD_ROW)
    leave_waiting(steering.sidecar, READY)

    stopped_at_the_first_ticket(loop)

    assert push_reminders(loop) == [
        "LIST  the Reuse map holds changes nobody has committed. Check them, then commit and push them in "
        + steering.sidecar.as_posix()]


def test_a_new_area_file_git_does_not_track_yet_is_an_uncommitted_change_too(loop):
    steering = given_a_steering_repo_with_a_map(loop, BAD_ROW)
    (steering.sidecar / "docs/skillworks/reuse/pages.md").write_text("# Pages\n", encoding="utf-8")

    stopped_at_the_first_ticket(loop)

    assert len(push_reminders(loop)) == 1


def test_a_run_whose_map_is_committed_gives_no_reminder_though_other_steering_is_not(loop):
    steering = given_a_steering_repo_with_a_map(loop, GOOD_ROW)
    (steering.sidecar / WORDS_RULE).write_text("# Words\n", encoding="utf-8")

    stopped_at_the_first_ticket(loop)

    assert map_lines(loop) == []


def test_a_sidecar_that_is_a_git_repo_with_no_steering_repo_gets_no_reminder(loop):
    sidecar = given_a_ready_change_to_a_bad_row(loop)
    loop.repo.make_the_sidecar_a_git_repo(sidecar, "note.txt", "Steering")

    stopped_at_the_first_ticket(loop)

    assert (map_lines(loop), git(sidecar, "diff", "--name-only", "--", "docs").split()) == (
        [ONE_CHANGE], [FORMS_FILE])


@pytest.mark.parametrize("line", [
    ONE_BAD_ROW, "      " + SAID_OF_THE_BAD_ROW.replace("main", "master"), NOT_FILLED,
    "      6/3 added `Mailer` to docs/skillworks/reuse/mail.md, at src/mailer.py",
    "LIST  the Reuse map holds changes nobody has committed. Check them, then commit and push them in "
    "C:/Projects/shop-skillworks",
    "LIST  this run wrote 3 changes to the Reuse map",
    "      #202 added `Layout` to docs/skillworks/reuse/forms.md, at src/layout.py",
    "      #203 changed `Mailer` to `Post` in docs/skillworks/reuse/mail.md, now at src/post.py",
    "      #203 removed `OldForm` from docs/skillworks/reuse/forms.md",
    "LIST  2 changes to the Reuse map wait for their branch to merge",
    "      7/1 added `Layout` to the area Forms, at src/layout.py, waiting for feature/PROJ-12/slug",
    "      7/2 changed `Mailer` to `Post`, now at src/post.py, waiting for feature/PROJ-12/slug"])
def test_the_reading_a_run_page_shows_the_lines_about_the_reuse_map(line):
    assert line in page_text(READING_A_RUN_PAGE)
