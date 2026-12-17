# Claude Code decides how a plugin loads, so only the real one can prove that a loop Session gets the Team plugin.

import io
import json
import uuid

import pytest

import seed_steering
from claude_code.real_claude import the_real_claude, the_stand_in_answers
from conftest import git, sidecar_steering
from runner import Subprocess
from seeds.team_plugin import MARKETPLACE, SETUP
from session.start import SIDECAR_SETTINGS, start_session

PROMPT = "Say that the stand-in heard you."

SKILL_BODY = "The team's greeting skill ran."

ECHOED = "the team tool ran"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_skill(sidecar, name, front_matter):
    write(sidecar / "plugins" / "team" / "skills" / name / "SKILL.md",
          "---\nname: {}\ndescription: Greets the team.\n{}---\n\n{}\n".format(name, front_matter, SKILL_BODY))


# Setup writes the Marketplace and the settings in its settings step, with the pin and the repo's name filled in.
def set_up_as_setup_does(repo, runner):
    assert seed_steering.main([repo.work.as_posix(), "--sidecar-steering"], Subprocess(), io.StringIO(),
                              io.StringIO()) == 0
    sidecar = sidecar_steering(repo)
    marketplace = (SETUP / MARKETPLACE).read_text(encoding="utf-8").replace(
        "<repo name>", repo.work.name).replace("<the commit at the tip of Skillworks main>", "0" * 40)
    write(sidecar / MARKETPLACE, marketplace)
    write(sidecar / SIDECAR_SETTINGS, json.dumps({
        "permissions": {"allow": ["Skill(team:*)"]},
        "extraKnownMarketplaces": {
            "{}-skillworks".format(repo.work.name): {"source": {"source": "directory", "path": "./"}}},
        "enabledPlugins": {"team@{}-skillworks".format(repo.work.name): True},
    }))
    added = runner.run(["claude", "plugin", "marketplace", "add", sidecar.as_posix(), "--scope", "local"],
                       repo.work.as_posix())
    assert added.status == 0, added.out + added.err
    return sidecar


class LoopSession:
    def __init__(self, repo, api, runner, sidecar):
        self.repo = repo
        self.api = api
        self.runner = runner
        self.sidecar = sidecar

    def run(self):
        worktree = self.repo.tree("7", "ticket-1")
        git(self.repo.work, "worktree", "add", "--quiet", "--detach", worktree.as_posix())
        ran = start_session(self.runner, worktree.as_posix(), PROMPT, str(uuid.uuid4()), resumed=False,
                            permission_mode="acceptEdits", sidecar_steering=self.sidecar)
        assert ran.status == 0, "claude did not end well:\n" + ran.out + ran.err
        return [json.dumps([request.get("system"), request["messages"], request.get("tools")])
                for request in self.api.requests if request.get("tools")]

    def tool_results(self):
        messages = [request for request in self.api.requests if request.get("tools")][-1]["messages"]
        blocks = [block for message in messages if isinstance(message["content"], list)
                  for block in message["content"]]
        called = {block["id"]: block["name"] for block in blocks if block.get("type") == "tool_use"}
        return [{**block, "called": called.get(block["tool_use_id"], "")}
                for block in blocks if block.get("type") == "tool_result"]


@pytest.fixture
def loop_session(repo, tmp_path, monkeypatch):
    with the_stand_in_answers(tmp_path, tmp_path / "config", monkeypatch) as api:
        runner = the_real_claude(Subprocess())
        yield LoopSession(repo, api, runner, set_up_as_setup_does(repo, runner))


def test_a_loop_session_lists_a_team_skill_and_runs_it(loop_session):
    write_skill(loop_session.sidecar, "greet", "")
    loop_session.api.calls_next("Skill", {"skill": "team:greet"})

    sent = loop_session.run()

    assert ("team:greet" in sent[0], any(SKILL_BODY in text for text in sent[1:])) == (True, True)


def test_a_team_skill_with_its_own_allowed_tools_runs_in_a_loop_session_with_no_denial(loop_session):
    # Claude Code allows a read-only command such as echo with no rule, so only a command that needs one proves the grant.
    write_skill(loop_session.sidecar, "stamp", "allowed-tools: Bash(node:*)\n")
    loop_session.api.calls_next("Skill", {"skill": "team:stamp"})
    loop_session.api.calls_next("Bash", {"command": "node -e \"console.log('{}')\"".format(ECHOED),
                                         "description": "Print a line"})

    loop_session.run()

    answered = [result for result in loop_session.tool_results() if result["called"] == "Bash"]
    assert [(result.get("is_error", False), json.dumps(result["content"]).count(ECHOED))
            for result in answered] == [(False, 1)], answered
