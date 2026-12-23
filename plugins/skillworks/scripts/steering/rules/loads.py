# What a rule file is and what CLAUDE.md imports belong to the Node modules beside this one, so nothing here reads either.

import json
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from stop import refusal

LIST_LOADS = Path(__file__).with_name("list-loads.mjs")

ROOT_FILE = "CLAUDE.md"

ALWAYS = "always"

BOTH = "both"

PATH_RULE = "path"


@dataclass(frozen=True)
class RuleFile:
    name: str
    kind: str
    globs: list
    imported: bool
    matches: bool
    size_warning: str | None


@dataclass(frozen=True)
class LoadedFile:
    path: str
    from_home: bool


class Loads(NamedTuple):
    files: list
    rules: list
    too_many_warning: str | None


def loads_from_node(runner, files, whose, folder, claude_md, home):
    # A repo's whole list of files is longer than a Windows command line may be, so it goes in as input.
    ran = runner.run(["node", LIST_LOADS.as_posix(), whose, *(Path(path).as_posix() for path in (folder, claude_md, home))],
                     stdin="\0".join(files))
    if ran.status != 0:
        raise refusal("node could not read the rules: {}".format(ran.err.strip()))
    held = json.loads(ran.out)
    return Loads([LoadedFile(**file) for file in held["files"]], [RuleFile(**rule) for rule in held["rules"]],
                 held["too_many_warning"])


def steering_loads(runner, root, home, files=(), in_sidecar=False):
    return loads_from_node(runner, files, "sidecar" if in_sidecar else "steering", root, Path(root, ROOT_FILE), home)


def claude_code_loads(runner, folder, claude_md, home, files=()):
    return loads_from_node(runner, files, "claude-code", folder, claude_md, home)


def steering_rules(runner, root, files=(), in_sidecar=False):
    return steering_loads(runner, root, Path.home(), files, in_sidecar).rules
