# Anything but keep is close, so a team that already runs the loop gets its memory back with no edit.

import json

from steering.steering_file import LOOP_FILE, steering_root

KEY = "build-helpers"

# The first stops MSBuild's own and the second the compiler's, and each alone leaves the other open.
CLOSING = {"MSBUILDDISABLENODEREUSE": "1", "UseSharedCompilation": "false"}


def keeps_build_helpers(top):
    try:
        held = json.loads((steering_root(top) / LOOP_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(held, dict) and held.get(KEY) == "keep"


def build_helper_changes(top):
    return {} if keeps_build_helpers(top) else dict(CLOSING)
