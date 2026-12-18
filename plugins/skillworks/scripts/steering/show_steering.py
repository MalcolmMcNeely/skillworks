import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from configuration.team_plugin_parts import team_plugin_section
from layers.layers import Layer, repo_steering_of
from output.streams import speaking_any_character
from runner import Subprocess
from steering.rule_check import RULES_FOLDER
from steering.rules.loads import ALWAYS, PATH_RULE, ROOT_FILE, RuleFile, claude_code_loads, steering_loads
from steering.steering_file import folder_files, top
from stop import Stop, misuse

STEPS_FILE = Path(__file__).with_name("steps.json")

HOW_TO = "Name a step to see the Steering it reads: show-steering <step>\n"

STEP_MAP = "https://github.com/MalcolmMcNeely/skillworks/blob/main/docs/usage/the-loop/step-map.md"

ON_DEMAND = "on demand"

USER = "user"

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


def shown_path(path, layer, home):
    for root, prefix in ((layer.root, layer.prefix), (Path(home), "~/")):
        try:
            return prefix + Path(path).relative_to(root).as_posix()
        except ValueError:
            pass
    return Path(path).as_posix()


def labelled_file(file, layer, home):
    if file.from_home:
        layer = Layer(Path(home), "~/", USER)
    return Section(ALWAYS, layer.label, shown_path(file.path, layer, home), read(Path(file.path)))


def rules(rule_files, layer, folder):
    found = []
    for rule in rule_files:
        path = "{}/{}".format(folder, rule.name)
        file = layer.root / path
        found.append(Rule(layer.label, layer.prefix + path, file, read(file), rule))
    return [rule for rule in found if rule.text is not None]


def layers_loaded(runner, repo_steering, home, path):
    user, repo, steering = Layer(Path(home, ".claude"), "~/.claude/", USER), repo_steering.repo, repo_steering.steering
    files = [] if path is None else [path]
    of_user = claude_code_loads(runner, user.root / "rules", user.root / ROOT_FILE, home, files)
    of_repo = claude_code_loads(runner, repo.root / CLAUDE_CODE_RULES, repo.root / ROOT_FILE, home, files)
    of_steering = steering_loads(runner, steering.root, home, files, in_sidecar=repo_steering.sidecar is not None)
    # A rule of the Steering with no paths loads through its import alone, so the walk of the imports finds it.
    with_paths = [rule for rule in of_steering.rules if rule.kind != ALWAYS]
    all_rules = (rules(of_user.rules, user, "rules")
                 + rules(of_repo.rules, repo, CLAUDE_CODE_RULES)
                 + rules(with_paths, steering, RULES_FOLDER))
    walks = [(user, of_user.files), (repo, of_repo.files)]
    if repo_steering.sidecar:
        walks.append((repo_steering.sidecar, of_steering.files))
    return walks, all_rules


def key_of(path):
    return os.path.normcase(os.path.normpath(path))


# One file can load in two Layers.
def always(walks, home, all_rules):
    found = {}
    for layer, files in walks:
        for file in files:
            found.setdefault(key_of(file.path), labelled_file(file, layer, home))
        for rule in all_rules:
            if rule.label == layer.label and rule.rule_file.kind != PATH_RULE and not rule.rule_file.imported:
                found.setdefault(key_of(rule.file), Section(ALWAYS, layer.label, rule.path, rule.text))
    return list(found.values())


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
        walks, all_rules = layers_loaded(runner, repo_steering, home, path)
        sections = always(walks, home, all_rules) + on_demand(step["on-demand"], repo_steering.steering)
        out.write(shown(step["name"], sections))
        if repo_steering.sidecar:
            out.write(team_plugin_section(repo_steering.sidecar.root))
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
