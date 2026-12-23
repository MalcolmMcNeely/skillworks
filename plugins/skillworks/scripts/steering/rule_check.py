# One check, so setup's preflight and the loop can never disagree on which rules load.

from pathlib import Path
from typing import NamedTuple

from layers.layers import STEERING_FOLDER
from steering.rules.loads import ALWAYS, BOTH, PATH_RULE, steering_loads
from stop import refusal

RULES_FOLDER = STEERING_FOLDER + "/rules"


class CheckedRules(NamedTuple):
    missing: str | None
    warnings: list
    has_path_rules: bool


def check_rules(runner, repo_steering):
    root = repo_steering.steering.root
    if not (root / RULES_FOLDER).is_dir():
        return CheckedRules(None, [], False)
    # Under Sidecar Steering the rules sit in the Sidecar, and the files they name are still the repo's.
    tracked = tracked_files(runner, repo_steering.repo.root)
    loads = steering_loads(runner, root, Path.home(), tracked, in_sidecar=repo_steering.sidecar is not None)
    warnings = [said for rule in loads.rules for said in warnings_about(rule)]
    if loads.too_many_warning:
        warnings.append(loads.too_many_warning)
    return CheckedRules(missing_import(loads.rules), warnings, any(rule.kind == PATH_RULE for rule in loads.rules))


def tracked_files(runner, top):
    # Without -z git writes a name that is not ASCII as escapes, and no glob would match it.
    listed = runner.run(["git", "-C", top, "ls-files", "-z"])
    if listed.status != 0:
        raise refusal("git could not list the repo's files: {}".format(listed.err.strip()))
    return [name for name in listed.out.split("\0") if name]


# A rule with no paths: loads only through its @ import in CLAUDE.md, so a deleted line turns it off in silence.
def missing_import(rules):
    for rule in rules:
        if rule.kind == ALWAYS and not rule.imported:
            named = "{}/{}".format(RULES_FOLDER, rule.name)
            return ("{} has no import in CLAUDE.md, so it does not load into a session. "
                    "Add this line to CLAUDE.md: @{}".format(named, named))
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
