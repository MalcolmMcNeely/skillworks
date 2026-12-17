# Anything but keep is close, so a team that already runs the loop gets its memory back with no edit.

from steering.steering_file import loop_setting

KEY = "build-helpers"

# The first stops MSBuild's own and the second the compiler's, and each alone leaves the other open.
CLOSING = {"MSBUILDDISABLENODEREUSE": "1", "UseSharedCompilation": "false"}


def keeps_build_helpers(top):
    return loop_setting(top, KEY) == "keep"


def build_helper_changes(top):
    return {} if keeps_build_helpers(top) else dict(CLOSING)
