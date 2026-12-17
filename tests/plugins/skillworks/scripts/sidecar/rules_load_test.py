# Claude Code can change how it loads files, so only the real one can prove that the rules arrive.

import io
import json
import os

import pytest

import spec_loop
from claude_code.real_claude import the_real_claude, the_stand_in_answers
from clock.held_clock import HeldClock
from conftest import (PLUGIN, RecordingRunner, git, given_the_sidecars_rules_load, no_wait, sidecar_steering,
                      write_approval)
from runner import Subprocess
from steering.rule_check import RULES_FOLDER

SPEC = "7"
PROMPT = "Say that the stand-in heard you."
RULES = ("first", "second", "third")

RULE_LINE = "A team's rule says one thing on each line of its file.\n"
# Each rule alone is past the 10,000 characters Claude Code gives a hook's text.
LONG = RULE_LINE * 220

NOT_LOADED = "WARNING: the team's rules did not load"


def end_of(rule):
    return "This is the end of the {} rule.".format(rule)


def write_rule(sidecar, rule, end):
    path = sidecar / RULES_FOLDER / (rule + ".md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# The {} rule\n\n{}\n{}\n".format(rule, LONG, end), encoding="utf-8", newline="\n")


# The loop names no Plugin folder, and without one its Session would run no hook from this checkout.
class WithThisPlugin(Subprocess):
    def run(self, args, *given, **named):
        if args[0] == "claude":
            args = [*args[:2], "--plugin-dir", PLUGIN.as_posix(), *args[2:]]
        return super().run(args, *given, **named)


class Started:
    def __init__(self, repo, config, api):
        self.repo = repo
        self.config = config
        self.api = api
        self.sidecar = sidecar_steering(repo)
        self.runner = the_real_claude(Subprocess())

    def in_the_main_checkout(self):
        return self.only(self.requests_in_the_main_checkout())

    # Without --plugin-dir, the Session would run no hook from this checkout.
    def requests_in_the_main_checkout(self, *options):
        return self.sent(self.runner.run(
            ["claude", "-p", "--output-format", "json", "--plugin-dir", PLUGIN.as_posix(), *options],
            self.repo.work.as_posix(), stdin=PROMPT))

    def by_the_loop_in_a_worktree(self):
        worktree = self.repo.tree(SPEC, "ticket-1")
        git(self.repo.work, "worktree", "add", "--quiet", "--detach", worktree.as_posix())
        loop = spec_loop.Loop(WithThisPlugin(), SPEC, io.StringIO(), io.StringIO(), no_wait,
                              "acceptEdits", HeldClock(), os.replace)
        loop.root = self.repo.work
        loop.job_worktree = worktree.as_posix()
        return self.only(self.sent(loop.claude_p(PROMPT)))

    # Claude Code can ask the model for more than the answer, and only the answer's request offers it tools.
    def sent(self, ran):
        assert ran.status == 0, "claude did not end well:\n" + ran.out + ran.err
        asked = [json.dumps([request.get("system"), request["messages"]])
                 for request in self.api.requests if request.get("tools")]
        return [text for text in asked if PROMPT in text]

    def only(self, asked):
        assert len(asked) == 1, "claude sent the prompt {} times".format(len(asked))
        return asked[0]


@pytest.fixture
def started(repo, tmp_path, monkeypatch):
    config = tmp_path / "config"
    with the_stand_in_answers(tmp_path, config, monkeypatch) as api:
        held = Started(repo, config, api)
        (held.sidecar / "CLAUDE.md").write_text(
            "# Repo\n\n" + "".join("@{}/{}.md\n".format(RULES_FOLDER, rule) for rule in RULES),
            encoding="utf-8", newline="\n")
        for rule in RULES:
            write_rule(held.sidecar, rule, end_of(rule))
        given_the_sidecars_rules_load(repo.work, config)
        yield held


def ends_in(sent):
    return {rule: sent.count(end_of(rule)) for rule in RULES}


def test_a_session_in_the_main_checkout_gets_the_end_of_every_rule_once(started):
    sent = started.in_the_main_checkout()

    assert ends_in(sent) == {"first": 1, "second": 1, "third": 1}


def test_a_loop_session_in_a_worktree_gets_the_end_of_every_rule_once(started):
    sent = started.by_the_loop_in_a_worktree()

    assert ends_in(sent) == {"first": 1, "second": 1, "third": 1}


def test_a_session_gets_the_new_text_of_a_rule_its_session_start_hook_pulled(started):
    # Arrange
    new_end = "A teammate wrote this new end."
    started.repo.make_the_sidecar_a_git_repo(started.sidecar, "team.txt", "team")
    shared = started.repo.root / "steering.git"
    teammate = started.repo.root / "teammate"
    git(started.repo.root, "clone", "--quiet", "--bare", started.sidecar.as_posix(), shared.as_posix())
    git(started.sidecar, "remote", "add", "origin", shared.as_posix())
    git(started.sidecar, "push", "--quiet", "-u", "origin", "HEAD")
    git(started.repo.root, "clone", "--quiet", shared.as_posix(), teammate.as_posix())
    started.repo.configure(teammate)
    write_rule(teammate, "second", new_end)
    git(teammate, "commit", "--quiet", "--all", "-m", "A new end")
    git(teammate, "push", "--quiet")

    # Act
    sent = started.in_the_main_checkout()

    # Assert
    assert (sent.count(new_end), ends_in(sent)) == (1, {"first": 1, "second": 0, "third": 1})


def test_a_session_with_no_approval_gets_no_rule_and_is_warned(started):
    write_approval(started.config, started.repo.work, approved=False)

    sent = started.in_the_main_checkout()

    # A rule cut to a preview loses its end, so the line every rule repeats is what shows that none came.
    assert (NOT_LOADED in sent, sent.count(RULE_LINE.strip())) == (True, 0)


PATH_RULE_LINE = "This is the rule for the source files."


@pytest.fixture
def started_with_a_path_rule(started):
    (started.sidecar / RULES_FOLDER / "source.md").write_text(
        "---\npaths: src/*.cs\n---\n\n# Source\n\n{}\n".format(PATH_RULE_LINE), encoding="utf-8", newline="\n")
    (started.repo.work / "src").mkdir()
    for name in ("a.cs", "b.cs"):
        path = started.repo.work / "src" / name
        path.write_text("x\n", encoding="utf-8", newline="\n")
        started.api.reads_next(path.as_posix())
    return started


def test_a_path_rule_in_the_sidecar_loads_once_when_a_session_reads_the_files_it_names(started_with_a_path_rule):
    requests = started_with_a_path_rule.requests_in_the_main_checkout()

    assert [sent.count(PATH_RULE_LINE) for sent in requests] == [0, 1, 1]


LIST_SENTENCE = ("The team has a rule for some files. Before you write a file that a rule below names, "
                 "read that rule.")


def test_a_session_starts_with_the_list_of_the_path_rules_in_the_sidecar(started_with_a_path_rule):
    first = started_with_a_path_rule.requests_in_the_main_checkout()[0]

    rule = started_with_a_path_rule.sidecar / RULES_FOLDER / "source.md"
    assert (first.count(LIST_SENTENCE), first.count("- Source: {} (src/*.cs)".format(rule.as_posix()))) == (1, 1)


def test_a_path_rule_that_a_session_read_in_full_does_not_come_again_with_a_file_it_names(started_with_a_path_rule):
    rule = started_with_a_path_rule.sidecar / RULES_FOLDER / "source.md"
    started_with_a_path_rule.api.reads.insert(0, rule.as_posix())

    requests = started_with_a_path_rule.requests_in_the_main_checkout("--allowedTools", "Read")

    assert [sent.count(PATH_RULE_LINE) for sent in requests] == [0, 1, 1, 1]


@pytest.mark.parametrize("over, comes_whole", [(0, True), (1, False)])
def test_the_biggest_path_rule_that_is_sent_is_the_biggest_one_claude_code_does_not_cut(
        started_with_a_path_rule, over, comes_whole):
    rule = started_with_a_path_rule.sidecar / RULES_FOLDER / "source.md"
    opening = "---\npaths: src/*.cs\n---\n\n# Source\n\n"
    around = len("The team's rule docs/skillworks/rules/source.md is about the file you touched:\n\n")
    size = 10000 - around + over
    ending = "\n" + PATH_RULE_LINE
    rule.write_text(opening + "x" * (size - len(opening) - len(ending)) + ending, encoding="utf-8", newline="\n")

    last = started_with_a_path_rule.requests_in_the_main_checkout()[-1]

    assert (last.count(PATH_RULE_LINE), "Read each of these files now" in last) == (int(comes_whole), not comes_whole)


def test_a_path_rule_that_cannot_load_lets_the_read_go_on_and_says_why_in_the_debug_log(
        started_with_a_path_rule, tmp_path):
    # A file in place of any folder higher up would stop Claude Code from starting the hook.
    state = started_with_a_path_rule.config / "plugins" / "data" / "skillworks-inline" / "given-rules"
    state.parent.mkdir(parents=True)
    state.write_text("", encoding="utf-8")
    log = tmp_path / "debug.log"

    requests = started_with_a_path_rule.requests_in_the_main_checkout("--debug-file", log.as_posix())

    assert [sent.count(PATH_RULE_LINE) for sent in requests] == [0, 0, 0]
    assert "The Path rules did not load: " in log.read_text(encoding="utf-8")


def test_a_missing_claude_fails_with_a_message_that_says_so():
    runner = RecordingRunner()
    runner.hide("claude")

    with pytest.raises(pytest.fail.Exception, match="claude is not on PATH"):
        the_real_claude(runner)
