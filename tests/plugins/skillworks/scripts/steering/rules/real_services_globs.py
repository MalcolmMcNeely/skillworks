import io

from marked_files import mark_of, sent_by_claude_code, write
from runner import Subprocess
from steering import show_steering
from steering.rule_check import RULES_FOLDER

CLAUDE_RULES = ".claude/rules"


def write_the_same_rules_in_both(project, paths_by_rule):
    for folder in (CLAUDE_RULES, RULES_FOLDER):
        for rule, paths in paths_by_rule.items():
            write(project / folder / (rule + ".md"), "---\npaths: {}\n---\n\n{}\n".format(paths, mark_of(rule)))


def loaded_by_claude_code(project, file, rules, folder, monkeypatch):
    before, after = sent_by_claude_code(project, folder, monkeypatch, reads=file)
    # A rule that came at the start came for no file, so it says nothing of its globs.
    assert not [rule for rule in rules if mark_of(rule) in before]
    return {rule for rule in rules if mark_of(rule) in after}


def matched_in_the_steering(project, file, rules, home):
    out, err = io.StringIO(), io.StringIO()
    status = show_steering.main(["gate", "--path", file], Subprocess(), out, err, str(project), home)
    assert status == 0, err.getvalue()
    return {rule for rule in rules if "==> [repo] {}/{}.md <==".format(RULES_FOLDER, rule) in out.getvalue()}
