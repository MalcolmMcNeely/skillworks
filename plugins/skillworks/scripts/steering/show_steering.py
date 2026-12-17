import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from layers.layers import Layer, repo_steering_of
from output.streams import speaking_any_character
from runner import Subprocess
from steering.rule_check import RULES_FOLDER
from steering.rules.rule_files import ALWAYS, PATH_RULE, RuleFile, claude_code_rules, steering_rules
from steering.steering_file import folder_files, top
from stop import Stop, misuse

STEPS_FILE = Path(__file__).with_name("steps.json")

HOW_TO = "Name a step to see the Steering it reads: show-steering <step>\n"

STEP_MAP = "https://github.com/MalcolmMcNeely/skillworks/blob/main/docs/usage/the-loop/step-map.md"

# Claude Code follows imports this many hops deep, so a file nested past it reaches no step.
IMPORT_HOPS = 5

# Claude Code reads an import with this pattern, so the two agree on what loads.
IMPORT = re.compile(r"(?:^|(?<=\s))@((?:[^\s\\]|\\ )+)", re.MULTILINE)

FENCE_OPEN = re.compile(r"^\s*(`{3,}|~{3,})")

CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1", re.DOTALL)

ON_DEMAND = "on demand"

ROOT_FILE = "CLAUDE.md"

CLAUDE_CODE_RULES = ".claude/rules"


@dataclass(frozen=True)
class Section:
    when: str
    label: str
    path: str
    text: str | None


@dataclass(frozen=True)
class Rule:
    label: str
    path: str
    file: Path
    text: str | None
    rule_file: RuleFile


def steps():
    return json.loads(STEPS_FILE.read_text(encoding="utf-8"))["steps"]


def step_list(all_steps):
    width = max(len(step["name"]) for step in all_steps) + 2
    lines = [HOW_TO]
    stage = None
    for step in all_steps:
        if step["stage"] != stage:
            stage = step["stage"]
            lines.append("\n{}\n".format(stage[0].upper() + stage[1:]))
        lines.append("  {}{}\n".format(step["name"].ljust(width), step["description"]))
    lines.append("\nThe step map: {}\n".format(STEP_MAP))
    return "".join(lines)


def read(path):
    try:
        return path.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return None


def outside_code(text):
    kept, fence = [], None
    for line in text.splitlines():
        opened = FENCE_OPEN.match(line)
        if fence is None and opened:
            fence = opened.group(1)
        elif fence is not None and line.strip().startswith(fence[0] * len(fence)):
            fence = None
        elif fence is None:
            kept.append(line)
    return CODE_SPAN.sub(" ", "\n".join(kept))


def imports_of(text):
    return [name.replace("\\ ", " ").split("#")[0] for name in IMPORT.findall(outside_code(text))]


def shown_path(path, layer, home):
    for root, prefix in ((layer.root, layer.prefix), (Path(home), "~/")):
        try:
            return prefix + Path(path).relative_to(root).as_posix()
        except ValueError:
            pass
    return Path(path).as_posix()


# Claude Code resolves an import from the folder of the file that holds it, and ~/ from the home folder.
def resolved(name, holder, layer, home):
    if name.startswith("~/"):
        path = Path(os.path.normpath(Path(home, name[2:])))
        return path, shown_path(path, Layer(Path(home), "~/", "user"), home), "user"
    path = Path(os.path.normpath(Path(holder.parent, name)))
    return path, shown_path(path, layer, home), layer.label


def walked(path, shown_as, label, layer, home, hops, seen):
    key = key_of(path)
    if key in seen:
        return []
    seen.add(key)
    text = read(path)
    found = [Section(ALWAYS, label, shown_as, text)]
    if text is None or hops == 0:
        return found
    for name in imports_of(text):
        found += walked(*resolved(name, path, layer, home), layer, home, hops - 1, seen)
    return found


def rules(rule_files, folder, prefix, label):
    found = [Rule(label, prefix + rule.name, Path(folder, rule.name), read(Path(folder, rule.name)), rule)
             for rule in rule_files]
    return [rule for rule in found if rule.text is not None]


def all_rules_of(runner, repo_steering, home, path):
    user, repo, steering = Path(home, ".claude"), repo_steering.repo, repo_steering.steering
    files = [] if path is None else [path]
    # A rule of the Steering with no paths loads through its import alone, so the walk of the imports finds it.
    with_paths = [rule for rule in steering_rules(runner, steering.root, files) if rule.kind != ALWAYS]
    return (rules(claude_code_rules(runner, user / "rules", user / ROOT_FILE, files),
                  user / "rules", "~/.claude/rules/", "user")
            + rules(claude_code_rules(runner, repo.root / CLAUDE_CODE_RULES, repo.root / ROOT_FILE, files),
                    repo.root / CLAUDE_CODE_RULES, CLAUDE_CODE_RULES + "/", repo.label)
            + rules(with_paths, steering.root / RULES_FOLDER, steering.prefix + RULES_FOLDER + "/", steering.label))


def key_of(path):
    return os.path.normcase(os.path.normpath(path))


def always(repo_steering, home, all_rules):
    seen = set()
    found = []
    for layer in [Layer(Path(home, ".claude"), "~/.claude/", "user")] + repo_steering.layers():
        found += walked(Path(layer.root, ROOT_FILE), layer.prefix + ROOT_FILE, layer.label, layer, home,
                        IMPORT_HOPS, seen)
        for rule in all_rules:
            if rule.label == layer.label and rule.rule_file.kind != PATH_RULE and key_of(rule.file) not in seen:
                seen.add(key_of(rule.file))
                found.append(Section(ALWAYS, layer.label, rule.path, rule.text))
    return found


def may_load(all_rules):
    listed = [rule for rule in all_rules if rule.rule_file.kind == PATH_RULE]
    if not listed:
        return ""
    return "\nMay load:\n\n" + "".join("  {:<9}  {}  {}\n".format(
        "[{}]".format(rule.label), rule.path, ", ".join(rule.rule_file.globs)) for rule in listed)


def loaded_by(all_rules, path):
    loaded = [rule for rule in all_rules if rule.rule_file.kind == PATH_RULE and rule.rule_file.matches]
    if not loaded:
        return "\nNo path rule matches {}.\n".format(path)
    return "\nA read of {} loads:\n".format(path) + "".join(
        with_header(Section(ALWAYS, rule.label, rule.path, rule.text)) for rule in loaded)


def part(path, layer):
    return Section(ON_DEMAND, layer.label, path, read(Path(layer.root, path)))


def on_demand(paths, layer):
    found = []
    for path in paths:
        if path.endswith("/") and Path(layer.root, path).is_dir():
            found += [part(path + name, layer) for name in folder_files(layer.root, path)]
        else:
            found.append(part(path, layer))
    return found


def labelled(section):
    text = section.text if section.text.endswith("\n") or not section.text else section.text + "\n"
    lines = text.splitlines(keepends=True)
    return "".join(
        "[{}]\n{}".format(section.label, line) if line.startswith("## ") else line for line in lines)


def with_header(section):
    return "\n==> [{}] {} <==\n{}".format(section.label, section.path, labelled(section))


def shown(step, sections):
    lines = ["The Steering the {} step reads:\n\n".format(step)]
    for section in sections:
        lines.append("  {:<9}  {:<9}  {}{}\n".format(
            section.when, "[{}]".format(section.label), section.path,
            "  missing" if section.text is None else ""))
    for section in sections:
        if section.text is not None:
            lines.append(with_header(section))
    return "".join(lines)


def without_path(argv):
    if "--path" not in argv:
        return argv, None
    at = argv.index("--path")
    if at + 1 >= len(argv) or at == 0:
        raise misuse("Usage: show-steering <step> --path <file>\n")
    return argv[:at] + argv[at + 2:], argv[at + 1].replace("\\", "/").removeprefix("./")


def main(argv, runner, out, err, where=None, home=None):
    where = where or os.getcwd()
    home = home or Path.home()
    try:
        repo = top(runner, where)
        all_steps = steps()
        if not argv:
            out.write(step_list(all_steps))
            return 0
        argv, path = without_path(argv)
        step = next((step for step in all_steps if step["name"] == argv[0]), None)
        if step is None:
            out.write("{} is not a step.\n\n".format(argv[0]) + step_list(all_steps))
            return 1
        repo_steering = repo_steering_of(repo)
        all_rules = all_rules_of(runner, repo_steering, home, path)
        sections = always(repo_steering, home, all_rules) + on_demand(step["on-demand"], repo_steering.steering)
        out.write(shown(step["name"], sections))
        out.write(may_load(all_rules) if path is None else loaded_by(all_rules, path))
        return 0
    except Stop as stop:
        err.write(stop.said)
        return stop.status


if __name__ == "__main__":
    speaking_any_character(sys.stdout)
    speaking_any_character(sys.stderr)
    # python -m runs from the scripts folder, so the caller's folder is handed in first.
    sys.exit(main(sys.argv[2:], Subprocess(), sys.stdout, sys.stderr, sys.argv[1], Path.home()))
