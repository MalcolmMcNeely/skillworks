import io
import json

from claude_code.real_claude import the_real_claude, the_stand_in_answers
from runner import Subprocess
from steering import show_steering
from steering.rule_imports import RULES_FOLDER

CLAUDE_RULES = ".claude/rules"


def mark_of(rule):
    return "This is the {} rule.".format(rule)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_the_same_rules_in_both(project, paths_by_rule):
    for folder in (CLAUDE_RULES, RULES_FOLDER):
        for rule, paths in paths_by_rule.items():
            write(project / folder / (rule + ".md"), "---\npaths: {}\n---\n\n{}\n".format(paths, mark_of(rule)))


def loaded_by_claude_code(project, file, rules, folder, monkeypatch):
    with the_stand_in_answers(folder, folder / "config", monkeypatch) as api:
        api.reads_next((project / file).as_posix())
        ran = the_real_claude(Subprocess()).run(["claude", "-p", "--output-format", "json"], project.as_posix(),
                                                stdin="Read the file.")
        assert ran.status == 0, "claude did not end well:\n" + ran.out + ran.err
        before, after = [json.dumps(request["messages"]) for request in api.requests if request.get("tools")]
    # A rule that came at the start came for no file, so it says nothing of its globs.
    assert not [rule for rule in rules if mark_of(rule) in before]
    return {rule for rule in rules if mark_of(rule) in after}


def matched_in_the_steering(project, file, rules, home):
    out, err = io.StringIO(), io.StringIO()
    status = show_steering.main(["gate", "--path", file], Subprocess(), out, err, str(project), home)
    assert status == 0, err.getvalue()
    return {rule for rule in rules if "==> [repo] {}/{}.md <==".format(RULES_FOLDER, rule) in out.getvalue()}
