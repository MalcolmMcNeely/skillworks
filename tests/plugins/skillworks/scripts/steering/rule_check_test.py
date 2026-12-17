from conftest import sidecar_steering
from layers.layers import repo_steering_of
from steering.rule_check import RULES_FOLDER, check_rules


def rules(top, *names):
    folder = top / RULES_FOLDER
    folder.mkdir(parents=True)
    for name in names:
        (folder / name).write_text("# A rule\n", encoding="utf-8", newline="\n")


def claude_md(top, *lines):
    (top / "CLAUDE.md").write_text("# Repo\n\n" + "\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def test_a_repo_where_every_rule_has_its_import_passes_with_no_warning(repo, runner):
    rules(repo.work, "comments.md", "words.md")
    claude_md(repo.work, "@docs/skillworks/rules/comments.md", "@docs/skillworks/rules/words.md")

    assert check_rules(runner, repo_steering_of(repo.work)) == (None, [], False)


def test_a_rule_with_no_import_names_the_rule_and_the_line_to_add(repo, runner):
    rules(repo.work, "comments.md", "words.md")
    claude_md(repo.work, "@docs/skillworks/rules/comments.md")

    assert check_rules(runner, repo_steering_of(repo.work)).missing == (
        "docs/skillworks/rules/words.md has no import in CLAUDE.md, so it does not load into a session. "
        "Add this line to CLAUDE.md: @docs/skillworks/rules/words.md")


def test_a_rule_whose_import_sits_inside_a_code_fence_has_no_import(repo, runner):
    rules(repo.work, "words.md")
    claude_md(repo.work, "```", "@docs/skillworks/rules/words.md", "```")

    assert check_rules(runner, repo_steering_of(repo.work)).missing == (
        "docs/skillworks/rules/words.md has no import in CLAUDE.md, so it does not load into a session. "
        "Add this line to CLAUDE.md: @docs/skillworks/rules/words.md")


def test_a_rule_that_loads_through_a_file_claude_md_imports_passes(repo, runner):
    rules(repo.work, "words.md")
    claude_md(repo.work, "@docs/team.md")
    (repo.work / "docs" / "team.md").write_text("Read @skillworks/rules/words.md first.\n", encoding="utf-8",
                                                newline="\n")

    assert check_rules(runner, repo_steering_of(repo.work)) == (None, [], False)


def test_a_sidecars_rule_too_deep_to_load_through_claude_local_md_has_no_import(repo, runner):
    sidecar = sidecar_steering(repo)
    rules(sidecar, "words.md")
    claude_md(sidecar, "@l1.md")
    for name, line in (("l1", "@l2.md\n"), ("l2", "@l3.md\n"), ("l3", "@docs/skillworks/rules/words.md\n")):
        (sidecar / (name + ".md")).write_text(line, encoding="utf-8", newline="\n")

    assert check_rules(runner, repo_steering_of(repo.work)).missing == (
        "docs/skillworks/rules/words.md has no import in CLAUDE.md, so it does not load into a session. "
        "Add this line to CLAUDE.md: @docs/skillworks/rules/words.md")


def test_a_repo_with_no_rules_folder_passes(repo, runner):
    assert check_rules(runner, repo_steering_of(repo.work)) == (None, [], False)
