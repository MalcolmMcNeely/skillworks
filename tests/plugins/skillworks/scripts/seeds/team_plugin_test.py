import io
import json

import seed_steering
from conftest import Ran, git, write_steering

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
