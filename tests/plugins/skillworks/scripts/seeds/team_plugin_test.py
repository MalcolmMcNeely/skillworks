import io
import json

import pytest

import seed_steering
from claude_code.real_claude import the_real_claude, the_stand_in_answers
from conftest import PLUGIN, Ran, git, write_steering
from runner import Subprocess
from seeds.team_plugin import SETUP
from session.start import read_rule

MANIFEST = "plugins/team/.claude-plugin/plugin.json"

README = "plugins/team/README.md"


def run_seed(runner, where, *flags):
    out, err = io.StringIO(), io.StringIO()
    status = seed_steering.main([where.as_posix(), *flags], runner, out, err)
    return Ran(status, out.getvalue(), err.getvalue())


def sidecar_of(repo):
    return repo.work.parent / (repo.work.name + "-skillworks")


MARKETPLACE = ".claude-plugin/marketplace.json"

PINNED = {"name": "skillworks", "source": {"source": "git-subdir", "url": "https://example.com/skillworks.git",
                                           "path": "plugins/skillworks", "sha": "a" * 40}}

TEAM_ENTRY = {"name": "team", "source": "./plugins/team"}

TEAM_SKILL = "plugins/team/skills/review-sql/SKILL.md"

TEAM_MANIFEST = '{"name": "team", "description": "The shop team\'s skills."}\n'


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def a_sidecar_set_up_before_the_team_plugin(repo, runner):
    run_seed(runner, repo.work, "--sidecar-steering")
    sidecar = sidecar_of(repo)
    for name in (MANIFEST, README):
        (sidecar / name).unlink()
    for folder in ("plugins/team/.claude-plugin", "plugins/team", "plugins"):
        (sidecar / folder).rmdir()
    write(sidecar / MARKETPLACE, json.dumps({"name": "work-skillworks", "owner": {"name": "A team"},
                                             "plugins": [PINNED]}, indent=2) + "\n")
    write(sidecar / "notes.md", "The team's own notes.\n")
    return sidecar


def listed(sidecar):
    return json.loads((sidecar / MARKETPLACE).read_text(encoding="utf-8"))


def test_an_older_sidecars_marketplace_gains_the_team_entry_and_keeps_every_other_entry(repo, runner):
    sidecar = a_sidecar_set_up_before_the_team_plugin(repo, runner)

    ran = run_seed(runner, repo.work, "--sidecar-steering")

    marketplace = listed(sidecar)
    assert (ran.status, marketplace["owner"], marketplace["plugins"][0],
            [{key: plugin[key] for key in TEAM_ENTRY} for plugin in marketplace["plugins"][1:]]) == (
        0, {"name": "A team"}, PINNED, [TEAM_ENTRY]), ran.err


def test_an_older_sidecar_gains_the_team_plugin_and_keeps_the_files_the_team_wrote(repo, runner):
    sidecar = a_sidecar_set_up_before_the_team_plugin(repo, runner)

    run_seed(runner, repo.work, "--sidecar-steering")

    assert ((sidecar / MANIFEST).is_file(), (sidecar / README).is_file(),
            (sidecar / "notes.md").read_text(encoding="utf-8")) == (True, True, "The team's own notes.\n")


def test_a_marketplace_that_lists_the_team_plugin_is_left_as_it_is(repo, runner):
    sidecar = a_sidecar_set_up_before_the_team_plugin(repo, runner)
    held = json.dumps({"name": "work-skillworks", "plugins": [{**TEAM_ENTRY, "description": "Ours."}, PINNED]})
    write(sidecar / MARKETPLACE, held)

    run_seed(runner, repo.work, "--sidecar-steering")

    assert (sidecar / MARKETPLACE).read_text(encoding="utf-8") == held


def test_a_team_plugin_already_in_the_sidecar_is_kept_as_it_is(repo, runner):
    run_seed(runner, repo.work, "--sidecar-steering")
    sidecar = sidecar_of(repo)
    write(sidecar / MANIFEST, TEAM_MANIFEST)
    write(sidecar / TEAM_SKILL, "---\nname: review-sql\n---\n\nReview the SQL.\n")
    (sidecar / README).unlink()
    before = {path: path.read_bytes() for path in (sidecar / "plugins").rglob("*") if path.is_file()}

    run_seed(runner, repo.work, "--sidecar-steering")

    assert {path: path.read_bytes() for path in (sidecar / "plugins").rglob("*") if path.is_file()} == before


def a_steering_repo_holding_a_team_plugin(repo):
    bare = repo.root / "steering.git"
    git(repo.root, "init", "--quiet", "--bare", "--initial-branch=main", bare.as_posix())
    first = repo.root / "first-member"
    git(repo.root, "clone", "--quiet", "-c", "core.autocrlf=false", bare.as_posix(), first.as_posix())
    repo.configure(first)
    write_steering(first)
    write(first / MANIFEST, TEAM_MANIFEST)
    write(first / TEAM_SKILL, "Review the SQL.\n")
    git(first, "add", "--all")
    git(first, "commit", "--quiet", "-m", "The team's Steering")
    git(first, "push", "--quiet", "origin", "HEAD:main")
    return bare


def test_a_clone_of_a_steering_repo_that_holds_a_team_plugin_keeps_it_unchanged(repo, runner):
    url = a_steering_repo_holding_a_team_plugin(repo)

    ran = run_seed(runner, repo.work, "--sidecar-steering", "--steering-repo", url.as_posix())

    sidecar = sidecar_of(repo)
    assert (ran.status, (sidecar / MANIFEST).read_text(encoding="utf-8"), (sidecar / README).exists(),
            git(sidecar, "status", "--porcelain", "--untracked-files=all")) == (0, TEAM_MANIFEST, False, ""), ran.err


def test_setup_with_steering_in_the_repo_makes_no_team_plugin(repo, runner):
    ran = run_seed(runner, repo.work)

    assert (ran.status, (repo.work / "plugins").exists(), sidecar_of(repo).exists()) == (0, False, False), ran.err


def test_the_client_repo_shows_nothing_to_git_after_setup_makes_the_team_plugin(repo, runner):
    run_seed(runner, repo.work, "--sidecar-steering")

    assert ((sidecar_of(repo) / MANIFEST).is_file(),
            git(repo.work, "status", "--porcelain", "--untracked-files=all")) == (True, "")


def test_a_new_sidecar_gets_a_team_plugin_named_team_with_no_version_and_a_readme(repo, runner):
    ran = run_seed(runner, repo.work, "--sidecar-steering")

    manifest = json.loads((sidecar_of(repo) / MANIFEST).read_text(encoding="utf-8"))
    assert (ran.status, manifest["name"], "version" in manifest, (sidecar_of(repo) / README).is_file()) == (
        0, "team", False, True), ran.err


EVERY_PLACE = [".claude-plugin/", "skills/", "commands/", "agents/", "bin/", "hooks/hooks.json", ".mcp.json",
               ".lsp.json"]


def test_a_new_sidecars_team_plugin_readme_says_where_each_part_goes(repo, runner):
    run_seed(runner, repo.work, "--sidecar-steering")

    readme = (sidecar_of(repo) / README).read_text(encoding="utf-8")
    assert [place for place in EVERY_PLACE if "`{}`".format(place) not in readme] == []


PROMPT = "Say that the stand-in heard you."

LOCAL_SETTINGS = ".claude/settings.local.json"

TEAM_SKILL_BODY = "The team's greeting skill ran."

CLIENT_SKILL_BODY = "The client's greeting skill ran."

CHECKLIST = "The team's checklist says to greet everyone."


def write_skill(folder, description, body):
    write(folder / "SKILL.md", "---\nname: greet\ndescription: {}\n---\n\n{}\n".format(description, body))


def set_up_the_main_checkout_as_setup_does(repo, runner):
    assert seed_steering.main([repo.work.as_posix(), "--sidecar-steering"], Subprocess(), io.StringIO(),
                              io.StringIO()) == 0
    sidecar = sidecar_of(repo)
    name = "{}-skillworks".format(repo.work.name)
    write(sidecar / MARKETPLACE, (SETUP / MARKETPLACE).read_text(encoding="utf-8").replace(
        "<repo name>", repo.work.name).replace("<the commit at the tip of Skillworks main>", "0" * 40))
    settings = {
        "permissions": {"allow": ["Skill(team:*)", read_rule(sidecar / "plugins" / "team")]},
        "extraKnownMarketplaces": {name: {"source": {"source": "directory", "path": "../" + sidecar.name}}},
        "enabledPlugins": {"team@" + name: True},
    }
    write(repo.work / LOCAL_SETTINGS, json.dumps(settings))
    for command in (["claude", "plugin", "marketplace", "add", sidecar.as_posix(), "--scope", "local"],
                    ["claude", "plugin", "install", "team@" + name, "--scope", "local"]):
        ran = runner.run(command, repo.work.as_posix())
        assert ran.status == 0, ran.out + ran.err
    # The add writes the Sidecar's absolute path, and setup writes the relative one back.
    write(repo.work / LOCAL_SETTINGS, json.dumps(settings))
    return sidecar


class MainCheckoutSession:
    def __init__(self, repo, api, runner, sidecar):
        self.repo = repo
        self.api = api
        self.runner = runner
        self.sidecar = sidecar
        self.team_skill = sidecar / "plugins" / "team" / "skills" / "greet"

    def run(self, *options):
        earlier = len(self.api.requests)
        ran = self.runner.run(["claude", "-p", "--output-format", "json", *options], self.repo.work.as_posix(),
                              stdin=PROMPT)
        assert ran.status == 0, "claude did not end well:\n" + ran.out + ran.err
        return [json.dumps([request.get("system"), request["messages"], request.get("tools")])
                for request in self.api.requests[earlier:] if request.get("tools")]

    def results_of(self, tool):
        messages = [request for request in self.api.requests if request.get("tools")][-1]["messages"]
        blocks = [block for message in messages if isinstance(message["content"], list)
                  for block in message["content"]]
        called = {block["id"]: block["name"] for block in blocks if block.get("type") == "tool_use"}
        return [(block.get("is_error", False), json.dumps(block["content"]))
                for block in blocks if block.get("type") == "tool_result" and called.get(block["tool_use_id"]) == tool]


@pytest.fixture
def main_checkout_session(repo, tmp_path, monkeypatch):
    with the_stand_in_answers(tmp_path, tmp_path / "config", monkeypatch) as api:
        runner = the_real_claude(Subprocess())
        yield MainCheckoutSession(repo, api, runner, set_up_the_main_checkout_as_setup_does(repo, runner))


def test_a_session_in_the_main_checkout_lists_a_team_skill_and_runs_it(main_checkout_session):
    write_skill(main_checkout_session.team_skill, "Greets the team.", TEAM_SKILL_BODY)
    main_checkout_session.api.calls_next("Skill", {"skill": "team:greet"})

    sent = main_checkout_session.run()

    assert ("team:greet" in sent[0], any(TEAM_SKILL_BODY in text for text in sent[1:])) == (True, True)


def test_a_team_skill_reads_its_own_extra_file_in_the_main_checkout_with_no_prompt(main_checkout_session):
    write_skill(main_checkout_session.team_skill, "Greets the team.", TEAM_SKILL_BODY)
    write(main_checkout_session.team_skill / "checklist.md", CHECKLIST + "\n")
    main_checkout_session.api.calls_next("Skill", {"skill": "team:greet"})
    main_checkout_session.api.reads_next((main_checkout_session.team_skill / "checklist.md").as_posix())

    main_checkout_session.run()

    answered = main_checkout_session.results_of("Read")
    assert [(is_error, CHECKLIST in content) for is_error, content in answered] == [(False, True)], answered


FIRST_PARTS = {
    "skill": ("plugins/team/skills/greet/SKILL.md",
              "---\nname: greet\ndescription: Greets the team.\n---\n\n{}\n".format(TEAM_SKILL_BODY)),
    "slash command": ("plugins/team/commands/greet.md",
                      "---\ndescription: Greets the team.\n---\n\n{}\n".format(TEAM_SKILL_BODY)),
}


def a_steering_repo_and_a_teammate(repo, sidecar):
    repo.make_the_sidecar_a_git_repo(sidecar, "team.txt", "team")
    shared = repo.root / "steering.git"
    teammate = repo.root / "teammate"
    git(repo.root, "clone", "--quiet", "--bare", sidecar.as_posix(), shared.as_posix())
    git(sidecar, "remote", "add", "origin", shared.as_posix())
    git(sidecar, "push", "--quiet", "-u", "origin", "HEAD")
    git(repo.root, "clone", "--quiet", "-c", "core.autocrlf=false", shared.as_posix(), teammate.as_posix())
    repo.configure(teammate)
    return teammate


# The Session before the pull is the first one after setup, and it finds no skills or commands folder.
@pytest.mark.parametrize("part", FIRST_PARTS)
def test_the_teams_first_part_a_session_start_hook_pulls_is_listed_in_that_same_session(main_checkout_session, part):
    # Arrange
    teammate = a_steering_repo_and_a_teammate(main_checkout_session.repo, main_checkout_session.sidecar)
    main_checkout_session.run("--plugin-dir", PLUGIN.as_posix())
    path, text = FIRST_PARTS[part]
    write(teammate / path, text)
    git(teammate, "add", "--all")
    git(teammate, "commit", "--quiet", "-m", "The team's first " + part)
    git(teammate, "push", "--quiet")

    # Act
    sent = main_checkout_session.run("--plugin-dir", PLUGIN.as_posix())

    # Assert
    assert ((main_checkout_session.sidecar / path).is_file(), "team:greet" in sent[0]) == (True, True)


def test_a_client_skill_with_the_bare_name_of_a_team_skill_keeps_its_bare_name(main_checkout_session):
    write_skill(main_checkout_session.team_skill, "Greets the team.", TEAM_SKILL_BODY)
    write_skill(main_checkout_session.repo.work / ".claude" / "skills" / "greet", "Greets the client.",
                CLIENT_SKILL_BODY)
    main_checkout_session.api.calls_next("Skill", {"skill": "greet"})

    sent = main_checkout_session.run()

    assert any(CLIENT_SKILL_BODY in text for text in sent[1:]), sent[-1]
