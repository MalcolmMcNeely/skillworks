#
# The one way a driver reaches another program.
#
#   ran = Subprocess().run(["git", "-C", checkout, "status", "--porcelain"])
#   ran.status, ran.out, ran.err
#
# A Runner is handed to a driver rather than reached for, the way a Clock is, so a
# test can supply one that records the command a driver built and answers for it
# without starting anything. The mechanism it replaces wrote an extensionless shell
# file onto PATH, which a native Windows host ignores: Windows reads PATHEXT and
# pays no attention to a shebang.
#
# Only an entry point names the real one. Anything further in is handed the Runner
# it uses, or the seam a test needs is already past.
#
# `where` is the folder the program runs in. `env` changes the environment it gets:
# a name set to None is taken away, and any other value is put in. `stdin` is text the
# program reads as its input.

import contextlib
import os
import shutil
import signal
import subprocess
from pathlib import Path
from typing import NamedTuple


class Ran(NamedTuple):
    status: int
    out: str
    err: str


# What a shell answers for a name it could not find, so a caller reads one number either way.
NOT_FOUND = 127

# What coreutils' timeout answers for a program it stopped, so a caller reads a familiar number.
PAST_LIMIT = 124

PARENT_KEY = "skillworks.parent.session.id"

# Under `claude -p` a background command dies with the Session, so the slowest check must fit in the foreground.
BASH_LIMIT_MS = str(45 * 60 * 1000)

# The Plugin's commit hook reads it, and adds its value to each commit as the Ticket trailer.
TICKET_VARIABLE = "SKILLWORKS_TICKET"

# The Plugin's SessionStart hook reads it, and pulls no Steering, because the run holds one commit to its end.
LOOP_SESSION_VARIABLE = "SKILLWORKS_LOOP_SESSION"


PLUGIN_FOLDER = Path(__file__).resolve().parents[1]


# Claude Code reads a rule's path from the root as //, and a Windows drive as its first folder.
def read_rule(folder):
    drive = folder.drive.rstrip(":").lower()
    below = "/".join(folder.parts[1:])
    return "Read(//{}/**)".format("/".join(part for part in (drive, below) if part))


# The allow rule matches steering-file alone, so a status check written after it is a Denial.
GIVEN_EVERY_SESSION = [
    "--append-system-prompt",
    "Run `steering-file` on its own, with no `echo`, no `$?` and no `$LASTEXITCODE` after it. "
    "It says when a file is missing.",
]


SIDECAR_SETTINGS = ".claude/settings.json"


# On Windows the local settings file does not reach a worktree, so the Sidecar's is named outright.
def session_arguments(sidecar_steering=None, may_read=()):
    # These folders sit outside the worktree, and `--add-dir` would let the Session write there too.
    given = ["--allowedTools", *(read_rule(folder) for folder in (PLUGIN_FOLDER, *may_read)),
             *GIVEN_EVERY_SESSION]
    if sidecar_steering is None:
        return given
    given += ["--add-dir", Path(sidecar_steering).as_posix()]
    settings = Path(sidecar_steering) / SIDECAR_SETTINGS
    if settings.is_file():
        given += ["--settings", settings.as_posix()]
    return given


# Here and not in the driver, because the driver imports the landing script and it starts a Session too.
# Only a Session sets this ID and a Child inherits the attribute, so all below name the first Parent.
# The Build helper changes are handed in, because the module that reads them imports this one.
def session_changes(trailer=None, sidecar_steering=None, build_helper_changes=None):
    # Claude Code sets this, and the session must not read as nested in this one.
    changes = {
        **(build_helper_changes or {}),
        "CLAUDECODE": None,
        "BASH_DEFAULT_TIMEOUT_MS": BASH_LIMIT_MS,
        "BASH_MAX_TIMEOUT_MS": BASH_LIMIT_MS,
        # Taken away when there is none, so a Session not started for a ticket never inherits one.
        # Under Sidecar Steering no commit carries a trailer, so no Session is handed a ticket.
        TICKET_VARIABLE: None if sidecar_steering is not None else trailer,
        LOOP_SESSION_VARIABLE: "1",
    }
    parent = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not parent:
        return changes
    # Appended, because the attributes a developer set still have to arrive.
    held = os.environ.get("OTEL_RESOURCE_ATTRIBUTES", "")
    named = "{}={}".format(PARENT_KEY, parent)
    changes["OTEL_RESOURCE_ATTRIBUTES"] = held + "," + named if held else named
    return changes


# Named rather than taken from the machine, so the same bytes read the same way anywhere. The line
# endings fold to "\n" as a text pipe folded them, because the callers split output on "\n".
def read(output):
    return output.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


class Subprocess:
    # On the class, because a subclass with an __init__ of its own never sets it.
    windows = os.name == "nt"

    def __init__(self, windows=None):
        if windows is not None:
            self.windows = windows

    # Finding a program is the first half of reaching one, so a test answers for this too.
    def found(self, name):
        return self.started_as(name) is not None

    # The Plugin's commands are bash files with no extension, which Windows neither finds nor starts.
    def started_as(self, name):
        # Windows reads PATHEXT and CreateProcess does not, so npm, which is npm.CMD, is lost.
        found = shutil.which(name)
        if not self.windows or (found and Path(found).suffix):
            return [found] if found else None
        if Path(name).suffix:
            return None
        script = found or self.bare_file_on_path(name)
        if script is None:
            return None
        return [shutil.which("bash") or "bash", Path(script).as_posix()]

    def bare_file_on_path(self, name):
        for folder in os.environ.get("PATH", "").split(os.pathsep):
            if folder and (Path(folder) / name).is_file():
                return str(Path(folder) / name)
        return None

    def run(self, args, where=None, env=None, stdin=None, limit=None):
        args = [str(a) for a in args]
        started = self.started_as(args[0])
        if started is None:
            return Ran(NOT_FOUND, "", args[0] + ": not found\n")
        if limit is not None:
            return self.run_held_to(limit, started + args[1:], where, env, stdin)

        # A wait short enough to catch a wedged session is short enough to kill an honest hour-long one.
        # Bytes, because a text pipe on Windows writes each "\n" as "\r\n", and a Session would then
        # read its command's arguments with a "\r" the driver never wrote.
        done = subprocess.run(
            started + args[1:],
            cwd=where,
            env=self.environment(env),
            input=None if stdin is None else stdin.encode("utf-8"),
            capture_output=True,
        )
        return Ran(done.returncode, read(done.stdout), read(done.stderr))

    # A program can hand its work to children of its own, and a child left alive holds the pipes open.
    def run_held_to(self, seconds, command, where, env, stdin):
        child = subprocess.Popen(
            command,
            cwd=where,
            env=self.environment(env),
            stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=not self.windows,
        )
        try:
            out, err = child.communicate(None if stdin is None else stdin.encode("utf-8"), timeout=seconds)
        except subprocess.TimeoutExpired:
            self.stop_all(child)
            out, err = child.communicate()
            return Ran(PAST_LIMIT, read(out), read(err))
        return Ran(child.returncode, read(out), read(err))

    def stop_all(self, child):
        if self.windows:
            subprocess.run(["taskkill", "/pid", str(child.pid), "/t", "/f"], capture_output=True)
        else:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)
        with contextlib.suppress(ProcessLookupError):
            child.kill()

    def environment(self, env):
        if not env:
            return None
        changed = dict(os.environ)
        for name, value in env.items():
            for held in self.spellings(name, changed):
                del changed[held]
            if value is not None:
                changed[name] = value
        return changed

    # Python lists Windows names in capitals, and a program handed two spellings may read the old value.
    def spellings(self, name, held):
        if not self.windows:
            return [name] if name in held else []
        return [each for each in held if each.upper() == name.upper()]
