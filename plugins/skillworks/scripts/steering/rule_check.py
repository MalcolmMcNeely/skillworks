# One check, so setup's preflight and the loop can never disagree on which rules load.

from typing import NamedTuple

from steering.rules.rule_files import ALWAYS, BOTH, PATH_RULE, steering_rules
from steering.steering_file import STEERING_FOLDER, steering_root
from stop import refusal

RULES_FOLDER = STEERING_FOLDER + "/rules"


class CheckedRules(NamedTuple):
    missing: str | None
    warnings: list
    has_path_rules: bool


def check_rules(runner, top):
    root = steering_root(top)
    if not (root / RULES_FOLDER).is_dir():
        return CheckedRules(None, [], False)
    # Under Sidecar Steering the rules sit in the Sidecar, and the files they name are still the repo's.
    rules = steering_rules(runner, root, tracked_files(runner, top))
    return CheckedRules(missing_import(root, rules), [said for rule in rules for said in warnings_about(rule)],
                        any(rule.kind == PATH_RULE for rule in rules))


def tracked_files(runner, top):
    # Without -z git writes a name that is not ASCII as escapes, and no glob would match it.
    listed = runner.run(["git", "-C", top, "ls-files", "-z"])
    if listed.status != 0:
        raise refusal("git could not list the repo's files: {}".format(listed.err.strip()))
    return [name for name in listed.out.split("\0") if name]


# A rule with no paths: loads only through its @ import in CLAUDE.md, so a deleted line turns it off in silence.
def missing_import(root, rules):
    try:
        imports = {line.strip() for line in (root / "CLAUDE.md").read_text(encoding="utf-8").splitlines()}
    except OSError:
        imports = set()
    for rule in rules:
        line = "@{}/{}".format(RULES_FOLDER, rule.name)
        if rule.kind == ALWAYS and line not in imports:
            return ("{}/{} has no import in CLAUDE.md, so it does not load into a session. "
                    "Add this line to CLAUDE.md: {}".format(RULES_FOLDER, rule.name, line))
    return None


def warnings_about(rule):
    named = "{}/{}".format(RULES_FOLDER, rule.name)
    if rule.kind == BOTH:
        yield ("{} has both paths: and an import, so it loads at the start of every session. "
               "Delete either its import line or its paths:.".format(named))
    if rule.kind == PATH_RULE and not rule.matches:
        yield ("{} matches no file that git tracks in the repo, so no file there loads it. "
               "Change its paths:, which now says: {}".format(named, ", ".join(rule.globs)))
    if rule.size_warning:
        yield rule.size_warning
