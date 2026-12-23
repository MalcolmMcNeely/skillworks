# Git stays real, so loop.json, CLAUDE.md and a bare remote are really read.

import io
import json
import os
import shutil

import pytest
import seed_steering

from conftest import (Ran, Repo, git, given_the_sidecars_rules_load, given_the_team_plugin, launch, run,
                      team_install, write_approval)
from preflight import main
from seeds import agent_skills

WARNING = "autoMemoryEnabled is not false in .claude/settings.json"
STYLE_WARNING = "also forces an output style"
COLD_CACHE = "Each ticket will pay a cold prompt cache."

FORCED = "---\nname: {name}\nforce-for-plugin: true\n---\n\nTalk like a pirate.\n"

LABEL_CREATE = "label create ready-for-agent --color 0e8a16 --description Fully specified. An agent can take it."


def protection(*held, users=(), teams=()):
    body = {"enforce_admins": {"enabled": "enforced" in held}, "lock_branch": {"enabled": "lock_branch" in held}}
    if "pull_request" in held:
        body["required_pull_request_reviews"] = {"required_approving_review_count": 1}
    if "required_status_checks" in held:
        body["required_status_checks"] = {"strict": True, "contexts": []}
    if "restrictions" in held:
        body["restrictions"] = {"users": [{"login": user} for user in users],
                                "teams": [{"slug": team} for team in teams]}
    return json.dumps(body)


NOT_PROTECTED = (1, "gh: Branch not protected (HTTP 404)")


class Work:
    def __init__(self, root, runner):
        self.root = root
        self.runner = runner
        self.repo = root / "work"
        self.config = root / "claude-config"
        run(["git", "init", "--quiet", "--initial-branch=main", self.repo.as_posix()])
        git(self.repo, "remote", "add", "origin", "https://github.com/owner/repo.git")
        self.plugins = []
        self.claude_version = "2.1.242"
        self.default_branch = "main"
        self.branches = {"main"}
        self.may_push = True
        self.labels = ["ready-for-agent"]
        self.rules = {}
        self.protections = {}
        self.target("main")
        self.domain_docs("# Domain Docs\n\n```yaml\nadr-folder: docs/adr\n```\n")
        self.install("skillworks")
        runner.stub("gh", does=self.gh)
        runner.stub("claude", does=self.claude)

    def target(self, branch, tracker="github"):
        loop = self.repo / "docs" / "skillworks" / "loop.json"
        loop.parent.mkdir(parents=True, exist_ok=True)
        loop.write_text(json.dumps({"tracker": tracker, "target-branch": branch}, indent=2) + "\n",
                        encoding="utf-8", newline="\n")

    def domain_docs(self, text):
        (self.repo / "docs" / "skillworks" / "domain.md").write_text(text, encoding="utf-8", newline="\n")

    def loop_file(self, text):
        (self.repo / "docs" / "skillworks" / "loop.json").write_text(text, encoding="utf-8", newline="\n")

    # Every call the preflight makes is answered, and any other one fails, so a new call cannot pass on a guess.
    def gh(self):
        line = " ".join(self.runner.calls[-1][1:])
        branches = "api repos/owner/repo/branches/"
        if line == "auth status":
            return Ran(0, "", "")
        if line == "api user --jq .login":
            return Ran(0, "me\n", "")
        if line == "repo view --json nameWithOwner --jq .nameWithOwner":
            return Ran(0, "owner/repo\n", "")
        if line == "api repos/owner/repo":
            return Ran(0, json.dumps({"has_issues": True, "default_branch": self.default_branch,
                                      "permissions": {"push": self.may_push}}), "")
        if line.startswith("api repos/owner/repo/rules/branches/"):
            branch = line.removeprefix("api repos/owner/repo/rules/branches/")
            return Ran(0, json.dumps([{"type": kind} for kind in self.rules.get(branch, [])]), "")
        if line.startswith(branches) and line.endswith("/protection"):
            status, said = self.protections.get(line.removeprefix(branches).removesuffix("/protection"),
                                                NOT_PROTECTED)
            return Ran(0, said, "") if status == 0 else Ran(status, "", said + "\n")
        if line.startswith(branches) and line.endswith(" --jq .name"):
            branch = line.removeprefix(branches).removesuffix(" --jq .name")
            if branch in self.branches:
                return Ran(0, branch + "\n", "")
            return Ran(1, "", "gh: Branch not found (HTTP 404)\n")
        if line == "label list --limit 200 --json name --jq .[].name":
            return Ran(0, "".join(label + "\n" for label in self.labels), "")
        if line == LABEL_CREATE:
            return Ran(0, "", "")
        return Ran(97, "", "unplanned gh call: " + line + "\n")

    def claude(self):
        line = " ".join(self.runner.calls[-1][1:])
        if line == "--version":
            return Ran(0, self.claude_version + " (Claude Code)\n", "")
        if line == "plugin list --json":
            return Ran(0, json.dumps(self.plugins), "")
        return Ran(97, "", "unplanned claude call: " + line + "\n")

    def protect(self, *held, users=(), teams=()):
        self.protections["main"] = (0, protection(*held, users=users, teams=teams))

    def cannot_read_protection(self, said):
        self.protections["main"] = (1, said)

    # A bare repo on disk answers for the url, so a remote no test can reach is still really read.
    def serve(self, url, *branches):
        bare = self.root / "remote.git"
        run(["git", "init", "--quiet", "--bare", "--initial-branch=" + branches[0], bare.as_posix()])
        for name, value in Repo.SETTINGS:
            git(self.repo, "config", name, value)
        git(self.repo, "commit", "--quiet", "--allow-empty", "-m", "Base")
        git(self.repo, "config", f"url.{bare.as_posix()}.insteadOf", url)
        git(self.repo, "remote", "set-url", "origin", url)
        for branch in branches:
            git(self.repo, "push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")

    def install(self, name):
        home = self.root / "plugins" / f"{name}-{len(self.plugins)}"
        (home / ".claude-plugin").mkdir(parents=True)
        (home / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": name}), encoding="utf-8")
        folder = home / "output-styles"
        folder.mkdir(parents=True)
        (folder / f"{name}.md").write_text(FORCED.format(name=name), encoding="utf-8", newline="\n")
        self.plugins.append({"id": f"{name}@market", "scope": "user", "enabled": True, "installPath": str(home)})

    def settings(self, text):
        (self.repo / ".claude").mkdir(exist_ok=True)
        (self.repo / ".claude" / "settings.json").write_text(text, encoding="utf-8", newline="\n")


@pytest.fixture
def work(tmp_path, runner, monkeypatch):
    made = Work(tmp_path, runner)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", made.config.as_posix())
    return made


def preflight(work, *args, where=None):
    out, err = io.StringIO(), io.StringIO()
    status = main(list(args), work.runner, out, err, where=str(where or work.repo))
    return Ran(status, out.getvalue(), err.getvalue())


def said(ran):
    return ran.out + ran.err


def test_settings_that_turn_auto_memory_off_draw_no_warning(work):
    work.settings('{"permissions": {"allow": []}, "autoMemoryEnabled": false}')

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert WARNING not in said(ran)
    assert "auto-memory off" in ran.out


def test_settings_without_the_key_warn_naming_the_key_and_the_file(work):
    work.settings('{"permissions": {"allow": []}}')

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert WARNING in ran.out


def test_settings_that_turn_auto_memory_on_warn(work):
    work.settings('{"autoMemoryEnabled": true}')

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert WARNING in ran.out


def test_no_settings_file_warns(work):
    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert WARNING in ran.out


def test_a_settings_file_that_is_not_json_warns_and_does_not_crash(work):
    work.settings('{"autoMemoryEnabled": false,')

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert WARNING in ran.out


def test_a_machine_without_node_still_checks_the_setting_and_the_output_styles(work):
    work.settings('{"autoMemoryEnabled": true}')
    work.install("pirate")
    work.runner.hide("node")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert WARNING in ran.out
    assert "warn  pirate@market " + STYLE_WARNING in ran.out
    assert "node" not in said(ran)
    assert work.runner.started("node") == []


def test_check_only_prints_the_same_warning_and_writes_no_label(work):
    work.settings('{"autoMemoryEnabled": true}')
    work.labels = []

    ran = preflight(work, "--check-only")

    assert ran.status == 0, said(ran)
    assert WARNING in ran.out
    assert "no labels were written" in ran.out
    assert work.runner.built("label") == []
    assert "Ready." not in ran.out


def test_a_missing_label_is_created(work):
    work.labels = []

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    label ready-for-agent created" in ran.out
    assert len(work.runner.built(LABEL_CREATE)) == 1


def test_a_label_that_is_there_is_left_alone(work):
    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    label ready-for-agent (already there, left alone)" in ran.out
    assert work.runner.built("label create") == []
    assert ran.out.endswith("\nReady. Next: the rest of /skillworks:skillworks-setup.\n")


def test_the_warning_comes_after_the_label_work(work):
    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert ran.out.index("label ready-for-agent") < ran.out.index(WARNING)


def test_the_preflight_reads_the_settings_at_the_top_of_the_repository(work):
    work.settings('{"autoMemoryEnabled": false}')
    below = work.repo / "src" / "deep"
    below.mkdir(parents=True)

    ran = preflight(work, where=below)

    assert ran.status == 0, said(ran)
    assert "auto-memory off" in ran.out
    assert WARNING not in said(ran)


def test_an_unknown_argument_prints_the_usage_and_starts_nothing(work):
    ran = preflight(work, "--no-such-flag")

    assert ran.status == 64
    assert ran.err == "usage: skillworks-preflight [--check-only] [--setup]\n"
    assert work.runner.calls == []


@pytest.mark.parametrize("program, reason", [
    ("git", "FAIL  git is not installed\n"),
    ("claude", "FAIL  claude is not on PATH. The loop shells out to it.\n"),
])
def test_a_missing_program_fails_naming_it(work, program, reason):
    work.runner.hide(program)

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ran.err == reason
    assert work.runner.calls == []


def test_a_folder_outside_a_repository_fails(work):
    outside = work.root / "outside"
    outside.mkdir()

    ran = preflight(work, where=outside)

    assert ran.status == 1, said(ran)
    assert ran.err == "FAIL  not inside a git repository\n"


def test_a_claude_older_than_2_1_242_warns_of_a_cold_prompt_cache(work):
    work.claude_version = "2.1.241"

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "warn  claude 2.1.241 predates 2.1.242" in ran.out
    assert COLD_CACHE in ran.out


def test_a_claude_of_2_1_1000_is_newer_than_2_1_242(work):
    work.claude_version = "2.1.1000"

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    claude 2.1.1000" in ran.out
    assert COLD_CACHE not in said(ran)


def test_the_gh_version_is_never_asked(work):
    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert work.runner.built("--version") == [["claude", "--version"]]


def test_a_missing_loop_file_fails_naming_the_command_that_writes_it(work):
    (work.repo / "docs" / "skillworks" / "loop.json").unlink()

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  docs/skillworks/loop.json is missing. Run seed-steering to write it." in ran.err
    assert "label ready-for-agent" not in ran.out


def test_a_loop_file_with_no_target_branch_fails(work):
    work.loop_file('{"tracker": "github"}\n')

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  docs/skillworks/loop.json names no target-branch." in ran.err


def test_domain_docs_that_name_no_adr_folder_fail_naming_setup(work):
    work.domain_docs("# Domain Docs\n\nNo settings yet.\n")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  docs/skillworks/domain.md " in ran.err
    assert "adr-folder" in ran.err
    assert "/skillworks:skillworks-setup" in ran.err
    assert "label ready-for-agent" not in ran.out


def test_the_adr_folder_the_domain_docs_name_is_reported(work):
    work.domain_docs("# Domain Docs\n\n```yaml\nadr-folder: docs/decisions\n```\n")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    adr-folder docs/decisions" in ran.out


def test_a_loop_file_with_no_tracker_fails(work):
    work.loop_file('{"target-branch": "main"}\n')

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  docs/skillworks/loop.json names no tracker." in ran.err


@pytest.mark.parametrize("target_branch", ["main", "pr"])
@pytest.mark.parametrize("export", [True, False, "yes"])
def test_an_old_export_key_passes_whatever_its_value(work, target_branch, export):
    work.loop_file(json.dumps({"tracker": "github", "target-branch": target_branch, "export": export}))

    ran = preflight(work)

    assert ran.status == 0, said(ran)


PULL_SECONDS_REASON = ("must be a whole number from 1 to 240, because Claude Code stops the hook that pulls the "
                       "Steering repo at 300 seconds, and the pull has to stop first.")


@pytest.mark.parametrize("seconds", [241, 0])
def test_a_steering_pull_limit_outside_1_to_240_fails_and_says_why(work, seconds):
    work.loop_file(json.dumps({"tracker": "github", "target-branch": "main", "steering-pull-seconds": seconds}))

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ('FAIL  docs/skillworks/loop.json says "steering-pull-seconds": {}, and it {}'
            .format(seconds, PULL_SECONDS_REASON)) in ran.err


@pytest.mark.parametrize("seconds", [2.5, "30", True])
def test_a_steering_pull_limit_that_is_not_a_whole_number_fails_and_says_why(work, seconds):
    work.loop_file(json.dumps({"tracker": "github", "target-branch": "main", "steering-pull-seconds": seconds}))

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ('FAIL  docs/skillworks/loop.json says "steering-pull-seconds": {}, and it {}'
            .format(json.dumps(seconds), PULL_SECONDS_REASON)) in ran.err


@pytest.mark.parametrize("seconds", [1, 240])
def test_a_steering_pull_limit_from_1_to_240_passes(work, seconds):
    work.loop_file(json.dumps({"tracker": "github", "target-branch": "main", "steering-pull-seconds": seconds}))

    ran = preflight(work)

    assert ran.status == 0, said(ran)


def test_a_loop_file_with_no_steering_pull_limit_passes(work):
    work.loop_file(json.dumps({"tracker": "github", "target-branch": "main"}))

    ran = preflight(work)

    assert ran.status == 0, said(ran)


def test_an_old_spec_value_fails_before_any_check_of_the_remote_and_says_to_write_pr(work):
    work.target("spec")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ('FAIL  docs/skillworks/loop.json says "target-branch": "spec", and spec mode is now PR mode. To go on, '
            'write "target-branch": "pr" in docs/skillworks/loop.json.') in ran.err
    assert "gh authenticated" not in ran.out


def test_a_target_branch_split_across_lines_passes(work):
    work.loop_file('{\n  "tracker": "github",\n  "target-branch":\n    "main"\n}\n')

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    target-branch main" in ran.out


# A reader that matched text rather than JSON would take the last key it saw, which is develop.
def test_a_target_branch_nested_in_another_setting_is_not_the_target_branch(work):
    work.loop_file(json.dumps({"tracker": "github", "target-branch": "main", "was": {"target-branch": "develop"}}))

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    target-branch main" in ran.out


def test_a_target_branch_named_master_that_is_on_the_remote_passes(work):
    work.target("master")
    work.default_branch = "master"
    work.branches = {"master"}

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    target-branch master" in ran.out
    assert "me may push to master" in ran.out


def test_a_target_branch_missing_on_the_remote_fails_naming_it(work):
    work.target("master")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  the Target branch master in docs/skillworks/loop.json is not on owner/repo." in ran.err
    assert "label ready-for-agent" not in ran.out


def test_a_target_branch_other_than_the_default_branch_passes(work):
    work.default_branch = "develop"
    work.branches = {"develop", "main"}

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    target-branch main" in ran.out


def test_in_pr_mode_a_protected_default_branch_passes(work):
    work.target("pr")
    work.rules["main"] = ["pull_request", "required_status_checks"]
    work.protect("enforced", "pull_request", "required_status_checks")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    target-branch pr, each reviewed into main" in ran.out
    assert "label ready-for-agent" in ran.out


def test_in_pr_mode_a_default_branch_missing_on_the_remote_fails(work):
    work.target("pr")
    work.branches = set()

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  the default branch main is not on owner/repo" in ran.err


def test_in_pr_mode_a_repo_that_refuses_this_login_a_push_fails(work):
    work.target("pr")
    work.may_push = False

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  me may not push to owner/repo, so the loop cannot land a ticket on a spec's branch." in ran.err


def test_a_repo_that_refuses_this_login_a_push_fails(work):
    work.may_push = False

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  me may not push to owner/repo, so the loop cannot land a ticket on main." in ran.err


def test_a_rule_that_refuses_a_push_to_main_fails_naming_the_rule(work):
    work.rules["main"] = ["deletion", "pull_request"]

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  a rule on main in owner/repo refuses a direct push (pull_request)" in ran.err


def test_a_rule_that_lets_a_push_through_passes(work):
    work.rules["main"] = ["deletion", "non_fast_forward"]

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "may push to main" in ran.out


@pytest.mark.parametrize("held", ["pull_request", "required_status_checks", "lock_branch"])
def test_classic_protection_that_refuses_a_push_to_main_fails_naming_the_protection(work, held):
    work.protect("enforced", held)

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert f"FAIL  classic branch protection on main in owner/repo refuses a direct push ({held})" in ran.err
    assert "label ready-for-agent" not in ran.out


def test_classic_protection_that_lets_admins_through_passes(work):
    work.protect("pull_request", "restrictions")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "me may push to main" in ran.out


def test_classic_protection_that_restricts_pushes_to_others_fails(work):
    work.protect("enforced", "restrictions", users=["someone"])

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  classic branch protection on main in owner/repo restricts who may push, and me is not one of them." in ran.err


def test_classic_protection_that_restricts_pushes_to_this_login_passes(work):
    work.protect("enforced", "restrictions", users=["someone", "me"])

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "me may push to main" in ran.out


def test_classic_protection_that_restricts_pushes_to_a_team_warns_and_passes(work):
    work.protect("enforced", "restrictions", teams=["builders"])

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "warn  classic branch protection on main in owner/repo lets teams push (builders)" in ran.out


def test_classic_protection_that_cannot_be_read_warns_and_passes(work):
    work.cannot_read_protection("gh: Must have admin rights to Repository. (HTTP 403)")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "warn  could not read the classic branch protection on main in owner/repo" in ran.out
    assert "may push to main" not in ran.out
    assert "label ready-for-agent" in ran.out


RULES = ("comments.md", "determinism.md", "file-placement.md", "words.md")


def rules(work, *names):
    folder = work.repo / "docs" / "skillworks" / "rules"
    folder.mkdir(parents=True)
    for name in names:
        (folder / name).write_text("# A rule\n", encoding="utf-8", newline="\n")


def claude_md(work, *lines):
    (work.repo / "CLAUDE.md").write_text("# Repo\n\n" + "\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def test_a_claude_md_that_imports_every_rule_passes(work):
    rules(work, *RULES)
    claude_md(work, *(f"@docs/skillworks/rules/{name}" for name in RULES))

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    CLAUDE.md imports every rule in docs/skillworks/rules" in ran.out


def test_a_rule_with_no_import_fails_naming_the_rule_and_the_line_to_add(work):
    rules(work, *RULES)
    claude_md(work, *(f"@docs/skillworks/rules/{name}" for name in RULES if name != "determinism.md"))

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  docs/skillworks/rules/determinism.md has no import in CLAUDE.md, so it does not load into a session. "
            "Add this line to CLAUDE.md: @docs/skillworks/rules/determinism.md") in ran.err
    assert "label ready-for-agent" not in ran.out


def test_an_import_inside_other_text_does_not_count(work):
    rules(work, "words.md")
    claude_md(work, "See @docs/skillworks/rules/words.md.old for history.")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "docs/skillworks/rules/words.md has no import in CLAUDE.md" in ran.err


def test_rules_with_no_claude_md_fail(work):
    rules(work, "words.md")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "Add this line to CLAUDE.md: @docs/skillworks/rules/words.md" in ran.err


def path_rule(top, name, paths):
    folder = top / "docs" / "skillworks" / "rules"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("---\npaths: {}\n---\n\n# A rule\n".format(paths), encoding="utf-8", newline="\n")


def tracked_file(work, name):
    path = work.repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("held\n", encoding="utf-8", newline="\n")
    git(work.repo, "add", name)


def warnings_about_rules(ran):
    return [line for line in ran.out.splitlines() if line.startswith("warn  docs/skillworks/rules/")]


def test_a_path_rule_with_no_import_passes_with_no_warning(work):
    rules(work, "words.md")
    claude_md(work, "@docs/skillworks/rules/words.md")
    path_rule(work.repo, "api.md", "src/**/*.cs")
    tracked_file(work, "src/Orders/Café.cs")

    ran = preflight(work)

    assert (ran.status, warnings_about_rules(ran)) == (0, []), said(ran)
    assert "ok    CLAUDE.md imports every rule with no paths: in docs/skillworks/rules" in ran.out


def test_a_rule_whose_frontmatter_is_broken_and_has_no_import_fails(work):
    path_rule(work.repo, "api.md", '"src/*.cs')

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  docs/skillworks/rules/api.md has no import in CLAUDE.md" in ran.err


def test_a_rule_with_both_paths_and_an_import_is_warned_of_and_stops_nothing(work):
    path_rule(work.repo, "api.md", "src/**")
    claude_md(work, "@docs/skillworks/rules/api.md")

    ran = preflight(work)

    assert (ran.status, warnings_about_rules(ran)) == (0, [
        "warn  docs/skillworks/rules/api.md has both paths: and an import, so it loads at the start of every session. "
        "Delete either its import line or its paths:."]), said(ran)


def test_a_path_rule_that_matches_no_tracked_file_is_warned_of_and_stops_nothing(work):
    path_rule(work.repo, "api.md", "src/**, lib/*.cs")
    tracked_file(work, "docs/readme.md")
    (work.repo / "lib").mkdir()
    (work.repo / "lib" / "untracked.cs").write_text("held\n", encoding="utf-8")

    ran = preflight(work)

    assert (ran.status, warnings_about_rules(ran)) == (0, [
        "warn  docs/skillworks/rules/api.md matches no file that git tracks in the repo, so no file there loads it. "
        "Change its paths:, which now says: src/**, lib/*.cs"]), said(ran)


def path_rule_of_size(top, name, paths, size):
    path_rule(top, name, paths)
    path = top / "docs" / "skillworks" / "rules" / name
    held = path.read_text(encoding="utf-8")
    path.write_text(held + "x" * (size - len(held)), encoding="utf-8", newline="\n")


def test_a_path_rule_too_big_to_send_is_warned_of_with_its_size_and_its_fix_and_stops_nothing(work):
    path_rule_of_size(work.repo, "api.md", "src/*.cs", 12000)
    path_rule_of_size(work.repo, "small.md", "src/*.cs", 9000)
    tracked_file(work, "src/a.cs")

    ran = preflight(work)

    warned = warnings_about_rules(ran)
    assert (ran.status, len(warned)) == (0, 1), said(ran)
    assert warned[0].startswith("warn  docs/skillworks/rules/api.md is too big to send: it has 12000 characters, ")
    assert warned[0].endswith("Split the rule, or make it always load: delete its paths: and add this line to "
                              "CLAUDE.md: @docs/skillworks/rules/api.md")


@pytest.mark.parametrize("fitting, warnings", [(4, 0), (5, 1)])
def test_path_rules_that_do_not_all_fit_in_four_texts_are_warned_of_once_and_stop_nothing(work, fitting, warnings):
    for number in range(fitting):
        path_rule_of_size(work.repo, "rule-{}.md".format(number), "src/*.cs", 9000)
    tracked_file(work, "src/a.cs")

    ran = preflight(work)

    warned = [line for line in warnings_about_rules(ran) if "holds more Path rules than fit together: they need 5 texts" in line]
    assert (ran.status, len(warnings_about_rules(ran)), len(warned)) == (0, warnings, warnings), said(ran)


def test_a_rule_too_big_to_send_takes_room_for_its_path_in_the_count_of_texts(work):
    for number in range(4):
        path_rule_of_size(work.repo, "rule-{}.md".format(number), "src/*.cs", 9850)
    path_rule_of_size(work.repo, "big.md", "src/*.cs", 12000)
    tracked_file(work, "src/a.cs")

    warned = warnings_about_rules(preflight(work))

    assert ["too big to send" in line for line in warned] == [True, False], warned
    assert "holds more Path rules than fit together: they need 5 texts" in warned[1]


def test_a_path_rule_too_big_to_send_that_matches_no_file_brings_both_warnings(work):
    path_rule_of_size(work.repo, "api.md", "src/*.cs", 12000)

    warned = warnings_about_rules(preflight(work))

    assert [("matches no file" in line, "too big to send" in line) for line in warned] == [(True, False), (False, True)]


def test_a_big_rule_with_both_paths_and_an_import_is_not_warned_of_its_size(work):
    path_rule_of_size(work.repo, "api.md", "src/*.cs", 12000)
    claude_md(work, "@docs/skillworks/rules/api.md")

    assert ["too big to send" in line for line in warnings_about_rules(preflight(work))] == [False]


def test_a_path_rule_is_matched_from_the_top_of_the_repo_when_preflight_runs_below_it(work):
    path_rule(work.repo, "api.md", "src/*.cs")
    tracked_file(work, "src/a.cs")
    (work.repo / "docs" / "deep").mkdir()

    ran = preflight(work, where=work.repo / "docs" / "deep")

    assert (ran.status, warnings_about_rules(ran)) == (0, []), said(ran)


def test_a_repo_with_no_rules_folder_passes(work):
    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "import" not in said(ran)


GITLAB = "https://gitlab.example.com/team/repo.git"


def test_with_the_files_tracker_a_gitlab_remote_passes_without_gh(work):
    work.target("main", tracker="files")
    work.serve(GITLAB, "main")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    target-branch main" in ran.out
    assert "label ready-for-agent" not in ran.out
    assert work.runner.started("gh") == []


DETERMINISM = "docs/skillworks/rules/determinism.md"

DETERMINISM_IMPORT = "@" + DETERMINISM


def set_up(work):
    out, err = io.StringIO(), io.StringIO()
    answers = ["--tracker", "files", "--adr-folder", "docs/adr", "--contexts", "single"]
    assert seed_steering.main([work.repo.as_posix()], work.runner, out, err) == 0, err.getvalue()
    assert agent_skills.main(answers, work.runner, out, err, work.repo.as_posix()) == 0, err.getvalue()
    assert "Nothing was written" not in out.getvalue(), out.getvalue()


def given_a_repo_setup_has_not_seen(work):
    work.serve(GITLAB, "main")
    work.runner.hide("gh")
    for name in ("loop.json", "domain.md"):
        (work.repo / "docs" / "skillworks" / name).unlink()
    tracked_file(work, "src/a.cs")


def imports_in(path):
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("@")]


def test_a_first_setup_ships_the_determinism_rule_as_a_path_rule_that_preflight_passes(work):
    given_a_repo_setup_has_not_seen(work)

    set_up(work)
    work.target("main", tracker="files")
    ran = preflight(work, "--setup")

    assert (ran.status, warnings_about_rules(ran)) == (0, []), said(ran)
    assert imports_in(work.repo / "CLAUDE.md") == [
        "@docs/skillworks/rules/" + name for name in ("comments.md", "file-placement.md", "testing.md", "words.md")]


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def given_a_repo_an_older_setup_wrote(work):
    given_a_repo_setup_has_not_seen(work)
    set_up(work)
    for place in (DETERMINISM, "docs/skillworks/.seeds/determinism.md"):
        path = work.repo / place
        path.write_text("# Determinism\n" + path.read_text(encoding="utf-8").split("# Determinism\n", 1)[1],
                        encoding="utf-8", newline="\n")
    for place in ("CLAUDE.md", "docs/skillworks/.seeds/agent-skills.md"):
        edit(work.repo / place, "@docs/skillworks/rules/comments.md\n",
             "@docs/skillworks/rules/comments.md\n" + DETERMINISM_IMPORT + "\n")


def test_a_rerun_of_setup_makes_the_determinism_rule_a_path_rule_and_keeps_the_teams_edits(work):
    given_a_repo_an_older_setup_wrote(work)
    edit(work.repo / DETERMINISM, "clock: TimeProvider\n", "clock: Chronos\n")
    edit(work.repo / "CLAUDE.md", "The team owns them.", "The team owns them, and reads them each quarter.")

    set_up(work)
    work.target("main", tracker="files")
    ran = preflight(work, "--setup")

    assert (ran.status, warnings_about_rules(ran)) == (0, []), said(ran)
    assert DETERMINISM_IMPORT not in imports_in(work.repo / "CLAUDE.md")
    assert "clock: Chronos\n" in (work.repo / DETERMINISM).read_text(encoding="utf-8")
    assert "and reads them each quarter." in (work.repo / "CLAUDE.md").read_text(encoding="utf-8")


def test_with_the_files_tracker_a_bare_remote_on_a_shared_drive_passes(work):
    work.target("main", tracker="files")
    work.serve((work.root / "shared" / "repo.git").as_posix(), "main")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    target-branch main" in ran.out


def test_with_the_files_tracker_a_target_branch_missing_on_the_remote_fails_naming_it(work):
    work.target("master", tracker="files")
    work.serve(GITLAB, "main")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  the Target branch master in docs/skillworks/loop.json is not on origin." in ran.err


def test_with_the_files_tracker_in_pr_mode_the_default_branch_of_the_remote_passes(work):
    work.target("pr", tracker="files")
    work.serve(GITLAB, "main")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    target-branch pr, each reviewed into main" in ran.out


def test_with_the_files_tracker_in_pr_mode_a_remote_with_no_default_branch_fails(work):
    work.target("pr", tracker="files")
    work.serve(GITLAB, "main")
    git(work.root / "remote.git", "symbolic-ref", "HEAD", "refs/heads/gone")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  origin names no default branch" in ran.err


def test_with_the_files_tracker_check_only_passes_without_gh(work):
    work.target("main", tracker="files")
    work.serve(GITLAB, "main")
    work.runner.hide("gh")

    ran = preflight(work, "--check-only")

    assert ran.status == 0, said(ran)
    assert "label" not in ran.out


@pytest.mark.parametrize("tracker", ["github", "files"])
def test_a_repo_with_no_remote_fails_with_the_commands_that_add_a_bare_one(work, tracker):
    work.target("main", tracker=tracker)
    git(work.repo, "remote", "remove", "origin")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  no 'origin' remote." in ran.err
    assert "git init --bare" in ran.err
    assert "git remote add origin" in ran.err
    assert "git push origin main" in ran.err


def sidecar_steering(work, branch, tracker):
    steering = work.repo / "docs" / "skillworks"
    held = work.root / "work-skillworks" / "docs" / "skillworks"
    held.parent.mkdir(parents=True)
    shutil.move(steering, held)
    (held / "loop.json").write_text(json.dumps({"tracker": tracker, "target-branch": branch}) + "\n",
                                    encoding="utf-8", newline="\n")
    given_the_sidecars_rules_load(work.repo, work.config)
    given_the_team_plugin(work.root / "work-skillworks")
    work.plugins.append(team_install(work.root / "work-skillworks", work.repo))


def test_under_sidecar_steering_a_target_branch_that_is_not_pr_fails_and_says_why(work):
    work.serve(GITLAB, "main")
    sidecar_steering(work, "main", "files")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  the Sidecar holds docs/skillworks/loop.json, so Sidecar Steering is on, and it names the "
            "Target branch main. Under Sidecar Steering each spec's work goes to a branch of its own for the "
            "other team to review, so write \"target-branch\": \"pr\" in the Sidecar's "
            "docs/skillworks/loop.json.") in ran.err


def test_under_sidecar_steering_the_github_tracker_fails_and_says_why(work):
    work.serve(GITLAB, "main")
    sidecar_steering(work, "pr", "github")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  the Sidecar holds docs/skillworks/loop.json, so Sidecar Steering is on, and it names the "
            "tracker github. Under Sidecar Steering no issue may show the other team Skillworks, so write "
            "\"tracker\": \"files\" in the Sidecar's docs/skillworks/loop.json.") in ran.err


def test_under_sidecar_steering_pr_mode_with_the_files_tracker_passes_on_the_sidecars_steering(work):
    work.serve(GITLAB, "main")
    sidecar_steering(work, "pr", "files")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    target-branch pr, each reviewed into main" in ran.out


@pytest.mark.parametrize("held", [None, "# My own notes\n\nSee @../work-skillworks/CLAUDE.md for more.\n"])
@pytest.mark.parametrize("flag", [(), ("--setup",)])
def test_under_sidecar_steering_a_missing_import_fails_and_says_to_run_setup_again(work, held, flag):
    under_sidecar_steering(work)
    path = work.repo / "CLAUDE.local.md"
    if held is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(held, encoding="utf-8", newline="\n")

    ran = preflight(work, *flag)

    assert ran.status == 1, said(ran)
    assert ran.err == ("FAIL  {} has no import of the Sidecar's CLAUDE.md, so the team's rules do not load into a "
                       "session. Run /skillworks:skillworks-setup again to write the import.\n"
                       .format(path.as_posix()))


def not_approved(work, user_file):
    main = work.repo.as_posix()
    return ("the import of the Sidecar's CLAUDE.md in {0}/CLAUDE.local.md is not approved, so the team's rules do "
            "not load into a session. Start `claude` in {0} and approve the external import. After a refusal Claude "
            "Code does not ask again. Then, with Claude Code closed, set hasClaudeMdExternalIncludesApproved to true "
            "by hand in {1}, in the entry \"{0}\" under \"projects\".\n".format(main, user_file.as_posix()))


def test_under_sidecar_steering_a_refused_import_fails_and_says_how_to_approve_it(work):
    under_sidecar_steering(work)
    user_file = write_approval(work.config, work.repo, approved=False)

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ran.err == "FAIL  " + not_approved(work, user_file)


def project_entry(work, entry):
    return json.dumps({"projects": {work.repo.as_posix(): entry}})


@pytest.mark.parametrize("held", [
    lambda work: None,
    lambda work: "",
    lambda work: '{"projects": ',
    lambda work: "[]",
    lambda work: "{}",
    lambda work: '{"projects": []}',
    lambda work: '{"projects": {}}',
    lambda work: project_entry(work, None),
    lambda work: project_entry(work, {}),
    lambda work: project_entry(work, {"hasClaudeMdExternalIncludesApproved": "true"}),
    lambda work: b"\xff\xfe\x00",
], ids=["no file", "empty", "cut short", "a list", "no projects", "projects is a list", "no entry", "a null entry",
        "no key", "not a boolean", "not text"])
def test_under_sidecar_steering_a_user_file_that_shows_no_approval_fails_as_not_approved(work, held):
    under_sidecar_steering(work)
    user_file = work.config / ".claude.json"
    content = held(work)
    if content is None:
        user_file.unlink()
    else:
        user_file.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ran.err == "FAIL  " + not_approved(work, user_file)


def test_under_sidecar_steering_an_approved_import_passes(work):
    under_sidecar_steering(work)

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    CLAUDE.local.md imports the Sidecar's CLAUDE.md, and the import is approved" in ran.out


@pytest.mark.parametrize("approved", [True, False])
@pytest.mark.parametrize("flag", [(), ("--setup",)])
def test_under_sidecar_steering_the_user_file_stays_as_it_was(work, approved, flag):
    under_sidecar_steering(work)
    user_file = write_approval(work.config, work.repo, approved=approved)
    before = user_file.read_bytes()

    preflight(work, *flag)

    assert user_file.read_bytes() == before


def test_with_no_config_folder_named_the_approval_is_read_from_the_home_folder(work, monkeypatch):
    under_sidecar_steering(work)
    home = work.root / "home"
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    write_approval(home, work.repo)

    ran = preflight(work)

    assert ran.status == 0, said(ran)


def linked_worktree(work):
    tree = work.repo / ".claude" / "worktrees" / "side"
    git(work.repo, "worktree", "add", "--quiet", "-b", "side", tree.as_posix())
    return tree


def test_in_a_worktree_the_main_checkouts_import_and_approval_are_the_ones_read(work):
    under_sidecar_steering(work)

    ran = preflight(work, where=linked_worktree(work))

    assert ran.status == 0, said(ran)


def test_in_a_worktree_the_worktrees_own_import_does_not_count(work):
    under_sidecar_steering(work)
    tree = linked_worktree(work)
    shutil.move(work.repo / "CLAUDE.local.md", tree / "CLAUDE.local.md")

    ran = preflight(work, where=tree)

    assert ran.status == 1, said(ran)
    assert "FAIL  {}/CLAUDE.local.md has no import".format(work.repo.as_posix()) in ran.err


def test_in_a_worktree_an_approval_for_the_worktree_alone_fails_as_not_approved(work):
    under_sidecar_steering(work)
    tree = linked_worktree(work)
    user_file = write_approval(work.config, tree)

    ran = preflight(work, where=tree)

    assert ran.status == 1, said(ran)
    assert ran.err == "FAIL  " + not_approved(work, user_file)


def test_setups_own_preflight_goes_on_with_no_approval_and_reports_it_as_the_step_left(work):
    under_sidecar_steering(work)
    user_file = write_approval(work.config, work.repo, approved=False)

    ran = preflight(work, "--setup")

    assert ran.status == 0, said(ran)
    assert "warn  one step is left to take: " + not_approved(work, user_file) in ran.out


def test_steering_in_the_repo_is_not_checked_for_an_import_or_an_approval(work):
    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "CLAUDE.local.md" not in said(ran)


IN_BOTH = "both the repo and the Sidecar hold docs/skillworks/loop.json"


def test_a_loop_file_in_both_the_repo_and_the_sidecar_fails_naming_both_and_saying_to_remove_one(work):
    work.serve(GITLAB, "main")
    sidecar_steering(work, "pr", "files")
    work.target("main", "files")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  both the repo and the Sidecar hold docs/skillworks/loop.json, so neither may win: {} and {}. "
            "Remove one of the two.").format(
        (work.repo / "docs" / "skillworks" / "loop.json").as_posix(),
        (work.root / "work-skillworks" / "docs" / "skillworks" / "loop.json").as_posix()) in ran.err


def test_a_loop_file_in_the_sidecar_alone_passes_with_no_word_of_both(work):
    work.serve(GITLAB, "main")
    sidecar_steering(work, "pr", "files")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert IN_BOTH not in said(ran)


def test_a_loop_file_in_the_repo_alone_passes_with_no_word_of_both(work):
    work.serve(GITLAB, "main")
    work.target("main", "files")
    work.runner.hide("gh")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert IN_BOTH not in said(ran)


def sidecar_settings(work, text):
    folder = work.root / "work-skillworks" / ".claude"
    folder.mkdir(exist_ok=True)
    (folder / "settings.json").write_text(text, encoding="utf-8", newline="\n")
    return (folder / "settings.json").as_posix()


def under_sidecar_steering(work):
    work.serve(GITLAB, "main")
    sidecar_steering(work, "pr", "files")
    work.runner.hide("gh")


def test_under_sidecar_steering_a_path_rule_is_matched_against_the_repos_files_and_not_the_sidecars(work):
    under_sidecar_steering(work)
    sidecar = work.root / "work-skillworks"
    git(work.root, "init", "--quiet", sidecar.as_posix())
    (sidecar / "held.py").write_text("held\n", encoding="utf-8")
    git(sidecar, "add", "held.py")
    tracked_file(work, "src/a.cs")
    path_rule(sidecar, "api.md", "src/*.cs")
    path_rule(sidecar, "scripts.md", "*.py")

    ran = preflight(work)

    assert (ran.status, [line.split()[1] for line in warnings_about_rules(ran)]) == (
        0, ["docs/skillworks/rules/scripts.md"]), said(ran)


def test_under_sidecar_steering_memory_off_in_the_sidecars_settings_draws_no_warning(work):
    under_sidecar_steering(work)
    sidecar_settings(work, '{"autoMemoryEnabled": false}')

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "autoMemoryEnabled is not false" not in said(ran)


@pytest.mark.parametrize("text", ['{"autoMemoryEnabled": true}', '{"permissions": {"allow": []}}'])
def test_under_sidecar_steering_memory_not_off_in_the_sidecars_settings_warns_naming_that_file(work, text):
    under_sidecar_steering(work)
    work.settings('{"autoMemoryEnabled": false}')
    settings_path = sidecar_settings(work, text)

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert ("warn  autoMemoryEnabled is not false in {}, so each session loads memory files only this machine "
            "holds. Add \"autoMemoryEnabled\": false to that file.\n".format(settings_path)) in ran.out


PINNED = "1" * 40
MOVED = "2" * 40
OWN = "work-skillworks"


def marketplace(folder, sha, name=OWN):
    held = folder / ".claude-plugin"
    held.mkdir(parents=True, exist_ok=True)
    (held / "marketplace.json").write_text(json.dumps({
        "name": name,
        "owner": {"name": "Skillworks"},
        "plugins": [{"name": "skillworks", "source": {
            "source": "git-subdir", "url": "https://github.com/MalcolmMcNeely/skillworks.git",
            "path": "plugins/skillworks", "sha": sha}}],
    }), encoding="utf-8", newline="\n")


def turned_on(work, *plugins, folder=None, file="settings.json"):
    held = (folder or work.repo) / ".claude"
    held.mkdir(parents=True, exist_ok=True)
    (held / file).write_text(json.dumps({"enabledPlugins": {plugin: True for plugin in plugins}}),
                             encoding="utf-8", newline="\n")


def installed(work, sha, scope="project", name=OWN):
    work.plugins.append({"id": "skillworks@" + name, "scope": scope, "enabled": True,
                         "projectPath": str(work.repo), "installPath": str(work.root / "cache"),
                         "gitCommitSha": sha})


def test_an_installed_plugin_at_the_pinned_commit_passes(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)
    installed(work, PINNED)

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    skillworks@work-skillworks at 111111111111, the commit its Marketplace pins" in ran.out


def test_an_installed_plugin_listed_with_only_a_version_at_the_pinned_commit_passes(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)
    installed(work, PINNED)
    del work.plugins[-1]["gitCommitSha"]
    work.plugins[-1]["version"] = PINNED[:12] + "-27d04b00"

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    skillworks@work-skillworks at 111111111111, the commit its Marketplace pins" in ran.out


def test_an_installed_plugin_listed_with_only_a_version_at_another_commit_gives_the_update_command(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)
    installed(work, PINNED)
    del work.plugins[-1]["gitCommitSha"]
    work.plugins[-1]["version"] = MOVED[:12] + "-27d04b00"

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  skillworks@work-skillworks is installed at 222222222222, and its Marketplace pins "
            "111111111111. Run: claude plugin update skillworks@work-skillworks --scope project") in ran.err


def test_this_checkouts_install_counts_over_a_user_install_listed_before_it(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)
    installed(work, MOVED, scope="user")
    del work.plugins[-1]["projectPath"]
    installed(work, PINNED)

    ran = preflight(work)

    assert ran.status == 0, said(ran)


def test_one_preflight_reads_the_installed_plugins_once_for_the_pin_and_the_output_styles(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)
    installed(work, PINNED)

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert len(work.runner.built("claude plugin list --json")) == 1


def test_a_pin_installed_for_another_checkout_counts_as_not_installed_for_this_one(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)
    installed(work, PINNED)
    work.plugins[-1]["projectPath"] = str(work.root / "elsewhere")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  skillworks@work-skillworks is not installed for this checkout" in ran.err


@pytest.mark.parametrize("answer", [Ran(1, "", "boom\n"), Ran(0, "not json", ""), Ran(0, '{"id": "x"}', "")])
def test_a_plugin_list_that_cannot_be_read_stops_the_pin_check(work, answer):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)
    work.runner.reply("plugin list --json", answer.out, answer.status)

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  could not read which commit of skillworks@work-skillworks is installed, because claude "
            "plugin list --json gave nothing the preflight could read.") in ran.err


def test_an_installed_plugin_at_another_commit_stops_and_gives_the_project_update_command(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)
    installed(work, MOVED)

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  skillworks@work-skillworks is installed at 222222222222, and its Marketplace pins "
            "111111111111. Run: claude plugin update skillworks@work-skillworks --scope project") in ran.err


def test_under_sidecar_steering_the_sidecars_marketplace_is_read_and_the_update_is_local(work):
    under_sidecar_steering(work)
    sidecar = work.root / "work-skillworks"
    marketplace(sidecar, PINNED)
    marketplace(work.repo, MOVED)
    turned_on(work, "skillworks@" + OWN, folder=sidecar)
    turned_on(work, "skillworks@" + OWN, file="settings.local.json")
    installed(work, MOVED, scope="local")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  skillworks@work-skillworks is installed at 222222222222, and its Marketplace pins "
            "111111111111. Run: claude plugin update skillworks@work-skillworks --scope local") in ran.err


def test_a_plugin_not_installed_for_this_checkout_stops_and_gives_the_install_command(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  skillworks@work-skillworks is not installed for this checkout, and its Marketplace pins "
            "111111111111. Run: claude plugin install skillworks@work-skillworks --scope project") in ran.err


def test_a_marketplace_that_pins_no_commit_stops_naming_the_file(work):
    marketplace(work.repo, None)
    installed(work, PINNED)

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert ("FAIL  {} pins no commit of skillworks. Write all 40 characters of one in its sha.".format(
        (work.repo / ".claude-plugin" / "marketplace.json").as_posix())) in ran.err


OLD_LAYOUT = ("turns on skillworks@skillworks, and the repo has no Marketplace of its own. Run "
               "/skillworks:skillworks-setup again to move it over.")


def test_a_repo_on_the_old_layout_stops_and_says_to_run_setup_again(work):
    turned_on(work, "skillworks@skillworks")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  .claude/settings.json " + OLD_LAYOUT in ran.err


def test_setup_moves_a_repo_on_the_old_layout_so_its_preflight_is_not_stopped_by_it(work):
    turned_on(work, "skillworks@skillworks")

    ran = preflight(work, "--setup")

    assert ran.status == 0, said(ran)


def test_setup_installs_the_plugin_after_its_preflight_so_a_missing_install_does_not_stop_it(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@" + OWN)

    ran = preflight(work, "--setup")

    assert ran.status == 0, said(ran)


def test_under_sidecar_steering_old_layout_settings_in_the_main_checkout_stop(work):
    under_sidecar_steering(work)
    turned_on(work, "skillworks@skillworks", file="settings.local.json")

    ran = preflight(work)

    assert ran.status == 1, said(ran)
    assert "FAIL  .claude/settings.local.json " + OLD_LAYOUT in ran.err


def test_under_sidecar_steering_from_a_worktree_old_layout_settings_in_the_main_checkout_stop(work):
    under_sidecar_steering(work)
    turned_on(work, "skillworks@skillworks", file="settings.local.json")
    tree = work.root / "tree"
    git(work.repo, "worktree", "add", "--quiet", "-b", "side", tree.as_posix())

    ran = preflight(work, where=tree)

    assert ran.status == 1, said(ran)
    assert "FAIL  .claude/settings.local.json " + OLD_LAYOUT in ran.err


def test_the_skillworks_repo_on_the_old_layout_too_is_not_stopped(work):
    turned_on(work, "skillworks@skillworks-local", "skillworks@skillworks")

    ran = preflight(work)

    assert ran.status == 0, said(ran)


def test_the_skillworks_repo_is_not_held_to_a_pin(work):
    marketplace(work.repo, PINNED)
    turned_on(work, "skillworks@skillworks-local", "skillworks@" + OWN)
    installed(work, MOVED)

    ran = preflight(work)

    assert ran.status == 0, said(ran)


def test_a_repo_with_no_marketplace_and_no_old_layout_is_not_held_to_a_pin(work):
    turned_on(work, "some-other@market")

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "Marketplace" not in said(ran)


TEAM_ENTRY = {"name": "team", "source": "./plugins/team"}


@pytest.mark.parametrize("team_first", [True, False], ids=["team listed first", "team listed second"])
def test_a_marketplace_listing_team_beside_skillworks_passes_the_pin_check(work, team_first):
    marketplace(work.repo, PINNED)
    path = work.repo / ".claude-plugin" / "marketplace.json"
    held = json.loads(path.read_text(encoding="utf-8"))
    held["plugins"] = [TEAM_ENTRY] + held["plugins"] if team_first else held["plugins"] + [TEAM_ENTRY]
    path.write_text(json.dumps(held), encoding="utf-8", newline="\n")
    turned_on(work, "skillworks@" + OWN)
    installed(work, PINNED)

    ran = preflight(work)

    assert ran.status == 0, said(ran)
    assert "ok    skillworks@work-skillworks at 111111111111, the commit its Marketplace pins" in ran.out


def team_plugin_folder(work):
    return work.root / "work-skillworks" / "plugins" / "team"


def test_under_sidecar_steering_a_sidecar_with_no_team_plugin_fails_and_says_to_run_setup_again(work):
    under_sidecar_steering(work)
    shutil.rmtree(team_plugin_folder(work))

    ran = preflight(work)

    assert (ran.status, ran.err) == (1, (
        "FAIL  the Sidecar holds no Team plugin at {}/, so no Session of the run would have the team's skills. "
        "Run /skillworks:skillworks-setup again to make it.\n".format(team_plugin_folder(work).as_posix()))), said(ran)


def test_under_sidecar_steering_a_team_plugin_not_installed_fails_with_the_local_install_command(work):
    under_sidecar_steering(work)
    work.plugins = [entry for entry in work.plugins if not entry["id"].startswith("team@")]

    ran = preflight(work)

    assert (ran.status, ran.err) == (1, (
        "FAIL  team@work-skillworks is not installed on this machine, so no Session of the run would have the "
        "team's skills. Run: claude plugin install team@work-skillworks --scope local\n")), said(ran)


def test_under_sidecar_steering_a_plugin_list_that_cannot_be_read_fails_and_says_where_to_look(work):
    under_sidecar_steering(work)
    work.runner.reply("plugin list --json", "not json")

    ran = preflight(work)

    assert (ran.status, ran.err) == (1, (
        "FAIL  could not read whether team@work-skillworks is installed, because claude plugin list --json gave "
        "nothing the preflight could read. Run claude plugin list --json in {} and fix the fault it shows.\n".format(
            work.repo.as_posix()))), said(ran)


def test_under_sidecar_steering_the_team_plugin_is_named_for_the_sidecars_marketplace(work):
    under_sidecar_steering(work)
    sidecar = work.root / "work-skillworks"
    marketplace(sidecar, PINNED, name="shop-skillworks")
    work.plugins = [entry for entry in work.plugins if not entry["id"].startswith("team@")]
    installed(work, PINNED, scope="local", name="shop-skillworks")

    ran = preflight(work)

    assert "Run: claude plugin install team@shop-skillworks --scope local" in ran.err, said(ran)


def test_under_sidecar_steering_a_team_plugin_there_and_installed_passes(work):
    under_sidecar_steering(work)

    ran = preflight(work)

    assert (ran.status, "ok    team@work-skillworks installed, from {}/".format(
        team_plugin_folder(work).as_posix()) in ran.out) == (0, True), said(ran)


def test_setups_own_preflight_is_not_stopped_by_a_team_plugin_it_has_still_to_write(work):
    under_sidecar_steering(work)
    shutil.rmtree(team_plugin_folder(work))
    work.plugins = [entry for entry in work.plugins if not entry["id"].startswith("team@")]

    ran = preflight(work, "--setup")

    assert ran.status == 0, said(ran)


def in_team_plugin(work, files):
    for name, text in files.items():
        path = team_plugin_folder(work) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


TEAM_PART_STOPS = [
    ({"output-styles/terse.md": "---\nname: terse\n---\nSay little.\n"},
     "the Team plugin holds an output style at {team}/output-styles/, which never applies, because the Plugin "
     "forces its own. Put what the style says in a rule in the Sidecar's docs/skillworks/rules/ instead."),
    ({".claude-plugin/plugin.json": '{"name": "team", "outputStyles": "./styles/terse.md"}',
      "styles/terse.md": "Say little.\n"},
     "the Team plugin holds an output style at {team}/styles/terse.md, which never applies, because the Plugin "
     "forces its own. Put what the style says in a rule in the Sidecar's docs/skillworks/rules/ instead."),
    ({"settings.json": '{"agent": "reviewer"}'},
     "the Team plugin's settings file {team}/settings.json names the agent reviewer, which would take over every "
     "Session. Take the agent key out, and keep the agent in {team}/agents/ for a Session to call by name."),
    ({"workflows/release.md": "Ship it.\n"},
     "the Team plugin holds a workflow at {team}/workflows/, which never runs, because setup turns workflows off. "
     "Write its steps as a Team skill in {team}/skills/ instead."),
    ({"rules/sql.md": "Name every column.\n"},
     "the Team plugin holds rules at {team}/rules/, which Claude Code never reads from a plugin. Move them to the "
     "Sidecar's docs/skillworks/rules/ instead."),
]


@pytest.mark.parametrize("files, stop", TEAM_PART_STOPS,
                         ids=["output style", "output style in the manifest", "settings agent", "workflow", "rules"])
def test_under_sidecar_steering_a_team_plugin_part_that_cannot_work_fails_and_says_what_to_use(work, files, stop):
    under_sidecar_steering(work)
    in_team_plugin(work, files)

    ran = preflight(work)

    assert (ran.status, ran.err) == (1, "FAIL  " + stop.format(team=team_plugin_folder(work).as_posix()) + "\n"), \
        said(ran)


def test_under_sidecar_steering_a_team_bin_script_named_as_a_plugin_command_fails_and_names_both(work):
    under_sidecar_steering(work)
    in_team_plugin(work, {"bin/tracker-show": "#!/bin/sh\necho mine\n"})

    ran = preflight(work)

    assert (ran.status, ran.err) == (1, (
        "FAIL  the Team plugin's bin script {}/bin/tracker-show has the same name as the Plugin command "
        "tracker-show, so one of the two would run in place of the other. Rename the Team script.\n".format(
            team_plugin_folder(work).as_posix()))), said(ran)


def test_under_sidecar_steering_a_team_plugin_holding_every_part_that_works_passes(work):
    under_sidecar_steering(work)
    in_team_plugin(work, {
        "skills/review-sql/SKILL.md": "---\nname: review-sql\ndescription: Review SQL.\n---\nRead it.\n",
        "commands/standup.md": "Say what changed.\n",
        "agents/reviewer.md": "---\nname: reviewer\ndescription: Reviews.\n---\nReview.\n",
        "bin/team-report": "#!/bin/sh\necho report\n",
        "hooks/hooks.json": '{"hooks": {}}',
        ".mcp.json": '{"mcpServers": {}}',
        ".lsp.json": "{}",
        "mods/band.mjs": "export default {};\n",
        "settings.json": '{"env": {}}',
    })

    ran = preflight(work)

    assert ran.status == 0, said(ran)


def team_warnings(ran):
    return [line for line in ran.out.splitlines() if line.startswith("warn  the Team plugin")]


SQL_SERVER = '{"mcpServers": {"sql": {"command": "sql-mcp"}}}'


@pytest.mark.parametrize("allowed", [[], ["mcp__plugin_team"], ["mcp__plugin_team_sqlite"]],
                         ids=["no rule", "a rule naming only the plugin", "a rule naming another server"])
def test_under_sidecar_steering_a_team_mcp_server_with_no_rule_of_its_own_warns_naming_the_rule_and_goes_on(
        work, allowed):
    under_sidecar_steering(work)
    in_team_plugin(work, {".mcp.json": SQL_SERVER})
    settings = sidecar_settings(work, json.dumps({"permissions": {"allow": allowed}}))

    ran = preflight(work)

    assert (ran.status, team_warnings(ran)) == (0, [
        "warn  the Team plugin's MCP server sql has no allow rule in {}, so a loop Session is denied its tools. "
        "If the loop should use it, add mcp__plugin_team_sql to permissions.allow there.".format(settings)]), \
        said(ran)


def test_under_sidecar_steering_a_team_mcp_server_named_in_the_manifest_with_no_rule_warns(work):
    under_sidecar_steering(work)
    in_team_plugin(work, {".claude-plugin/plugin.json": '{"name": "team", "mcpServers": ' + json.dumps(
        json.loads(SQL_SERVER)["mcpServers"]) + "}"})
    sidecar_settings(work, "{}")

    ran = preflight(work)

    assert ["MCP server sql has no allow rule" in line for line in team_warnings(ran)] == [True], said(ran)


@pytest.mark.parametrize("rule", ["mcp__plugin_team_sql", "mcp__plugin_team_sql__query"])
def test_under_sidecar_steering_a_team_mcp_server_with_its_rule_passes_with_no_warning(work, rule):
    under_sidecar_steering(work)
    in_team_plugin(work, {".mcp.json": SQL_SERVER})
    sidecar_settings(work, json.dumps({"permissions": {"allow": [rule]}}))

    ran = preflight(work)

    assert (ran.status, team_warnings(ran)) == (0, []), said(ran)


@pytest.mark.parametrize("allowed", [[], ["Bash(team-reports:*)"]], ids=["no rule", "a rule for a longer name"])
def test_under_sidecar_steering_a_team_bin_script_with_no_bash_rule_warns_naming_the_rule_and_goes_on(work, allowed):
    under_sidecar_steering(work)
    in_team_plugin(work, {"bin/team-report": "#!/bin/sh\necho report\n"})
    settings = sidecar_settings(work, json.dumps({"permissions": {"allow": allowed}}))

    ran = preflight(work)

    assert (ran.status, team_warnings(ran)) == (0, [
        "warn  the Team plugin's bin script {}/bin/team-report has no Bash allow rule in {}, so a loop Session is "
        "denied it. If the loop should run it, add Bash(team-report:*) to permissions.allow there.".format(
            team_plugin_folder(work).as_posix(), settings)]), said(ran)


@pytest.mark.parametrize("rule", ["Bash(team-report:*)", "Bash(team-report *)", "Bash(team-report)"])
def test_under_sidecar_steering_a_team_bin_script_with_its_bash_rule_passes_with_no_warning(work, rule):
    under_sidecar_steering(work)
    in_team_plugin(work, {"bin/team-report": "#!/bin/sh\necho report\n"})
    sidecar_settings(work, json.dumps({"permissions": {"allow": [rule]}}))

    ran = preflight(work)

    assert (ran.status, team_warnings(ran)) == (0, []), said(ran)


def hooks(*extra_keys):
    return json.dumps({"hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [
        {"type": "command", "command": "lint-it", **keys} for keys in extra_keys]}]}})


def test_under_sidecar_steering_a_team_hook_with_no_timeout_warns_and_goes_on(work):
    under_sidecar_steering(work)
    in_team_plugin(work, {"hooks/hooks.json": hooks({})})

    ran = preflight(work)

    assert (ran.status, team_warnings(ran)) == (0, [
        "warn  the Team plugin's PostToolUse hook lint-it in {}/hooks/hooks.json has no timeout, so one slow run of "
        "it holds up every step it fires on. Set \"timeout\" on it, in seconds.".format(
            team_plugin_folder(work).as_posix())]), said(ran)


def test_under_sidecar_steering_a_team_hook_named_in_the_manifest_with_no_timeout_warns(work):
    under_sidecar_steering(work)
    in_team_plugin(work, {".claude-plugin/plugin.json": '{"name": "team", "hooks": ' + hooks({}) + "}"})

    ran = preflight(work)

    assert (ran.status, team_warnings(ran)) == (0, [
        "warn  the Team plugin's PostToolUse hook lint-it in {}/.claude-plugin/plugin.json has no timeout, so one "
        "slow run of it holds up every step it fires on. Set \"timeout\" on it, in seconds.".format(
            team_plugin_folder(work).as_posix())]), said(ran)


def test_under_sidecar_steering_a_team_hook_with_a_timeout_passes_with_no_warning(work):
    under_sidecar_steering(work)
    in_team_plugin(work, {"hooks/hooks.json": hooks({"timeout": 10})})

    ran = preflight(work)

    assert (ran.status, team_warnings(ran)) == (0, []), said(ran)


def test_steering_in_the_repo_is_never_stopped_for_a_team_plugin(work):
    ran = preflight(work)

    assert (ran.status, "Team plugin" in said(ran), "team@" in said(ran)) == (0, False, False), said(ran)


def test_the_preflight_command_fails_with_the_install_link_when_uv_is_missing(tmp_path):
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join(folder for folder in env["PATH"].split(os.pathsep)
                                  if not shutil.which("uv", path=folder))

    ran = launch("skillworks-preflight", where=tmp_path, env=env)

    assert ran.status == 1, said(ran)
    assert ran.err == ("FAIL  uv is not on PATH. The loop's scripts are Python and run under it. "
                       "https://docs.astral.sh/uv\n")


def test_the_preflight_command_names_itself_in_its_usage(tmp_path):
    ran = launch("skillworks-preflight", "--no-such-flag", where=tmp_path)

    assert ran.status == 64, said(ran)
    assert ran.err == "usage: skillworks-preflight [--check-only] [--setup]\n"
