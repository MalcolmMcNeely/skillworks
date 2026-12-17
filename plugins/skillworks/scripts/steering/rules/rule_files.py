# What a rule file is belongs to the Node module beside this one, so nothing here reads a rule.

import json
from dataclasses import dataclass
from pathlib import Path

from stop import refusal

LIST_RULES = Path(__file__).with_name("list-rules.mjs")

ALWAYS = "always"

PATH_RULE = "path"


@dataclass(frozen=True)
class RuleFile:
    name: str
    kind: str
    globs: list
    matches: bool


def rules_from_node(runner, file,*asked):
    ran = runner.run(["node", LIST_RULES.as_posix(), *asked, *([] if file is None else [file])])
    if ran.status != 0:
        raise refusal("node could not read the rules, so the Steering cannot be shown: {}".format(ran.err.strip()))
    return [RuleFile(**rule) for rule in json.loads(ran.out)]


def steering_rules(runner, root, file=None):
    return rules_from_node(runner, file,"steering", Path(root).as_posix())


def claude_code_rules(runner, folder, claude_md, file=None):
    return rules_from_node(runner, file,"claude-code", Path(folder).as_posix(), Path(claude_md).as_posix())
