# Read as the hook reads it, so the Keep and the hook never disagree on one repo: anything but hide is show.

from steering.steering_file import loop_setting

KEY = "session-trailer"


def session_trailer(top):
    return "hide" if loop_setting(top, KEY) == "hide" else "show"
