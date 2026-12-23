# Apart from start.py, whose imports read the Steering, so what reads the Steering can ask this too.

import os

# The Plugin's SessionStart hook reads it, and pulls no Steering, because the run holds one commit to its end.
LOOP_SESSION_VARIABLE = "SKILLWORKS_LOOP_SESSION"


def in_a_loop_session():
    return bool(os.environ.get(LOOP_SESSION_VARIABLE))
