# What a rule file is belongs to the Node module beside this one, so nothing here reads a rule.

import json
from dataclasses import dataclass
from pathlib import Path

from stop import refusal

LIST_RULES = Path(__file__).with_name("list-rules.mjs")

ALWAYS = "always"

BOTH = "both"

PATH_RULE = "path"


@dataclass(frozen=True)
class RuleFile:
    name: str
    kind: str
    globs: list
    matches: bool
    size_warning: str | None


def rules_from_node(runner, files, *asked):
    # A repo's whole list of files is longer than a Windows command line may be, so it goes in as input.
    ran = runner.run(["node", LIST_RULES.as_posix(), *asked], stdin="\0".join(files))
    if ran.status != 0:
        raise refusal("node could not read the rules: {}".format(ran.err.strip()))
    return [RuleFile(**rule) for rule in json.loads(ran.out)]


def steering_rules(runner, root, files=()):
    return rules_from_node(runner, files, "steering", Path(root).as_posix())


def claude_code_rules(runner, folder, claude_md, files=()):
    return rules_from_node(runner, files, "claude-code", Path(folder).as_posix(), Path(claude_md).as_posix())
