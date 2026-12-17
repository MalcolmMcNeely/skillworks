# Apart from the driver, which imports the landing script, because both of them start Sessions.

import os
from pathlib import Path

from dotnet.build_helpers import build_helper_changes

PARENT_KEY = "skillworks.parent.session.id"

# Under `claude -p` a background command dies with the Session, so the slowest check must fit in the foreground.
BASH_LIMIT_MS = str(45 * 60 * 1000)

# The Plugin's commit hook reads it, and adds its value to each commit as the Ticket trailer.
TICKET_VARIABLE = "SKILLWORKS_TICKET"

# The Plugin's SessionStart hook reads it, and pulls no Steering, because the run holds one commit to its end.
LOOP_SESSION_VARIABLE = "SKILLWORKS_LOOP_SESSION"

PLUGIN_FOLDER = Path(__file__).resolve().parents[2]

# The allow rule matches steering-file alone, so a status check written after it is a Denial.
GIVEN_EVERY_SESSION = [
    "--append-system-prompt",
    "Run `steering-file` on its own, with no `echo`, no `$?` and no `$LASTEXITCODE` after it. "
    "It says when a file is missing.",
]

SIDECAR_SETTINGS = ".claude/settings.json"


# The prompt goes on stdin, because Windows ends a command line at 32,767 characters.
def start_session(runner, worktree, prompt, session, *, resumed, permission_mode, trailer=None,
                  sidecar_steering=None, may_read=()):
    return runner.run(
        ["claude", "-p", "--resume" if resumed else "--session-id", session,
         "--permission-mode", permission_mode, "--output-format", "json",
         *access_arguments(sidecar_steering, may_read), *GIVEN_EVERY_SESSION],
        worktree,
        {**build_helper_changes(worktree),
         **session_changes(),
         # Under Sidecar Steering no commit carries a trailer, so no Session is handed a ticket.
         TICKET_VARIABLE: None if sidecar_steering is not None else trailer},
        stdin=prompt)


# Claude Code reads a rule's path from the root as //, and a Windows drive as its first folder.
def read_rule(folder):
    drive = folder.drive.rstrip(":").lower()
    below = "/".join(folder.parts[1:])
    return "Read(//{}/**)".format("/".join(part for part in (drive, below) if part))


# On Windows the local settings file does not reach a worktree, so the Sidecar's is named outright.
def access_arguments(sidecar_steering, may_read):
    # These folders sit outside the worktree, and `--add-dir` would let the Session write there too.
    given = ["--allowedTools", *(read_rule(folder) for folder in (PLUGIN_FOLDER, *may_read))]
    if sidecar_steering is None:
        return given
    given += ["--add-dir", Path(sidecar_steering).as_posix()]
    settings = Path(sidecar_steering) / SIDECAR_SETTINGS
    if settings.is_file():
        given += ["--settings", settings.as_posix()]
    return given


# Apart from the start, because the eval harness gives its own Sessions other arguments and this environment.
def session_changes():
    changes = {
        # Claude Code sets this, and the session must not read as nested in this one.
        "CLAUDECODE": None,
        "BASH_DEFAULT_TIMEOUT_MS": BASH_LIMIT_MS,
        "BASH_MAX_TIMEOUT_MS": BASH_LIMIT_MS,
        # Taken away, so a Session not started for a ticket never inherits one.
        TICKET_VARIABLE: None,
        LOOP_SESSION_VARIABLE: "1",
    }
    # Only a Session sets this ID and a Child inherits the attribute, so all below name the first Parent.
    parent = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not parent:
        return changes
    # Appended, because the attributes a developer set still have to arrive.
    held = os.environ.get("OTEL_RESOURCE_ATTRIBUTES", "")
    named = "{}={}".format(PARENT_KEY, parent)
    changes["OTEL_RESOURCE_ATTRIBUTES"] = held + "," + named if held else named
    return changes
