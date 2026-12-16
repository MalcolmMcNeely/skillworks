# Claude Code can change how it loads files, so only the real one can prove that the rules arrive.

import io
import os

import pytest

import spec_loop
from clock.held_clock import HeldClock
from conftest import (PLUGIN, RecordingRunner, git, given_the_sidecars_rules_load, no_wait, sidecar_steering,
                      write_approval)
from model_api import model_api
from runner import Subprocess
from steering.rule_imports import RULES_FOLDER

SPEC = "7"
PROMPT = "Say that the stand-in heard you."
RULES = ("first", "second", "third")

RULE_LINE = "A team's rule says one thing on each line of its file.\n"
# Each rule alone is past the 10,000 characters Claude Code gives a hook's text.
LONG = RULE_LINE * 220

NOT_LOADED = "WARNING: the team's rules did not load"

# A Session that runs these tests sets names like these, and they would leak into the one under test.
INHERITED = ("CLAUDE", "ANTHROPIC", "OTEL_", "SKILLWORKS_")


def end_of(rule):
    return "This is the end of the {} rule.".format(rule)


def write_rule(sidecar, rule, end):
    path = sidecar / RULES_FOLDER / (rule + ".md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# The {} rule\n\n{}\n{}\n".format(rule, LONG, end), encoding="utf-8", newline="\n")


def the_real_claude(runner):
    if not runner.found("claude"):
        pytest.fail("claude is not on PATH, and this test starts the real Claude Code. Install Claude Code, or run "
                    "the test as a Trial in the script tests' image, which holds it.")
    return runner


def texts_in(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, list):
        return []
    return [text for held in value for text in texts_in(held)]


class Started:
    def __init__(self, repo, config, api):
        self.repo = repo
        self.config = config
        self.api = api
        self.sidecar = sidecar_steering(repo)
        self.runner = the_real_claude(Subprocess())

    # Without --plugin-dir, the Session would run no hook from this checkout.
    def in_the_main_checkout(self):
        return self.sent(self.runner.run(
            ["claude", "-p", "--output-format", "json", "--plugin-dir", PLUGIN.as_posix()],
            self.repo.work.as_posix(), stdin=PROMPT))

    def by_the_loop_in_a_worktree(self):
        worktree = self.repo.tree(SPEC, "ticket-1")
        git(self.repo.work, "worktree", "add", "--quiet", "--detach", worktree.as_posix())
        loop = spec_loop.Loop(self.runner, SPEC, io.StringIO(), io.StringIO(), no_wait,
                              "acceptEdits", HeldClock(), os.replace)
        loop.root = self.repo.work
        loop.job_worktree = worktree.as_posix()
        return self.sent(loop.claude_p(PROMPT, *loop.new_session(), "--plugin-dir", PLUGIN.as_posix()))

    # Claude Code can ask the model for more than the answer, and only the answer's request offers it tools.
    def sent(self, ran):
        assert ran.status == 0, "claude did not end well:\n" + ran.out + ran.err
        asked = ["\n".join(texts_in([request.get("system"), request["messages"]]))
                 for request in self.api.requests if request.get("tools")]
        asked = [text for text in asked if PROMPT in text]
        assert len(asked) == 1, "claude sent the prompt {} times:\n{}".format(len(asked), ran.out + ran.err)
        return asked[0]


@pytest.fixture
def started(repo, tmp_path, monkeypatch):
    # Claude Code loads no CLAUDE.md from a scratchpad of its own, so every case would fail with no reason given.
    assert not {"claude", "scratchpad"} & {part.lower() for part in tmp_path.parts}, (
        "{} looks like a Claude Code scratchpad. Run the tests with another temp folder.".format(tmp_path))
    for name in [name for name in os.environ if name.upper().startswith(INHERITED)]:
        monkeypatch.delenv(name)
    config = tmp_path / "config"
    with model_api() as api:
        for name, value in {
            "CLAUDE_CONFIG_DIR": config.as_posix(),
            "ANTHROPIC_BASE_URL": api.url,
            "ANTHROPIC_API_KEY": "no-real-key",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "DISABLE_AUTOUPDATER": "1",
            "HTTP_PROXY": api.url, "http_proxy": api.url,
            "HTTPS_PROXY": api.url, "https_proxy": api.url,
            "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1",
        }.items():
            monkeypatch.setenv(name, value)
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
    git(started.sidecar, "fetch", "--quiet", "origin")
    branch = git(started.sidecar, "branch", "--show-current").strip()
    git(started.sidecar, "branch", "--quiet", "--set-upstream-to", "origin/" + branch)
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


def test_a_missing_claude_fails_with_a_message_that_says_so():
    runner = RecordingRunner()
    runner.hide("claude")

    with pytest.raises(pytest.fail.Exception, match="claude is not on PATH"):
        the_real_claude(runner)
