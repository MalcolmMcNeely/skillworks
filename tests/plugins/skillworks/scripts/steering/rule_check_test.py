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

    assert check_rules(runner, repo.work) == (None, [], False)


def test_a_rule_with_no_import_names_the_rule_and_the_line_to_add(repo, runner):
    rules(repo.work, "comments.md", "words.md")
    claude_md(repo.work, "@docs/skillworks/rules/comments.md")

    assert check_rules(runner, repo.work).missing == (
        "docs/skillworks/rules/words.md has no import in CLAUDE.md, so it does not load into a session. "
        "Add this line to CLAUDE.md: @docs/skillworks/rules/words.md")


def test_a_repo_with_no_rules_folder_passes(repo, runner):
    assert check_rules(runner, repo.work) == (None, [], False)
