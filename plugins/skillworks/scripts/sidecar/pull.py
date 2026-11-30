import json
from pathlib import Path

from runner import PAST_LIMIT
from sidecar.sidecar_git import pull, reason_in

PULL_SECONDS_KEY = "steering-pull-seconds"

DEFAULT_PULL_SECONDS = 30

# The Plugin's hooks file gives the SessionStart hook 300 seconds, and the pull must stop well inside it.
MOST_PULL_SECONDS = 240


# Read from the copy on disk before the pull, because the pull may never come back.
def pull_seconds(loop_file):
    try:
        held = json.loads(Path(loop_file).read_text(encoding="utf-8")).get(PULL_SECONDS_KEY)
    except (OSError, ValueError, AttributeError):
        return DEFAULT_PULL_SECONDS
    return held if is_pull_limit(held) else DEFAULT_PULL_SECONDS


def is_pull_limit(held):
    return not isinstance(held, bool) and isinstance(held, int) and 1 <= held <= MOST_PULL_SECONDS


# One warning and never a stop, because a network fault must not keep a run from its work.
def pull_steering(runner, sidecar, loop_file):
    seconds = pull_seconds(loop_file)
    pulled = pull(runner, sidecar, seconds)
    if pulled is None or pulled.status == 0:
        return None
    if pulled.status == PAST_LIMIT:
        reason = "ran past its limit of {} {}".format(seconds, "second" if seconds == 1 else "seconds")
    else:
        reason = "failed: " + reason_in(pulled.out + pulled.err)
    return "the pull of the Steering repo into the Sidecar {}. The Steering files on disk are read.".format(reason)
