# A skill reads each Steering file through this script, so what to do about a missing one is said here and in no skill.

import json
import os
import sys
from pathlib import Path

from layers.layers import LOOP_FILE, RULES_FOLDER, STEERING_FOLDER, repo_steering_of
from output.streams import speaking_any_character
from runner import Subprocess
from session.loop_session import in_a_loop_session
from stop import Stop, misuse, refusal

USAGE = "usage: steering-file <path>\n"

SEEDS = Path(__file__).resolve().parents[2] / "skills" / "skillworks-setup" / "seeds"

SETUP_WRITES = ("{0} is missing, and /skillworks:skillworks-setup writes it. When the skill you follow says what to do "
                "without this file, do that. Otherwise stop: do no more of the work and change nothing. Say that {0} is "
                "missing, that /skillworks:skillworks-setup writes it, and what was not done.")

# The driver reads BLOCKED only on the first line, and a Session that goes on without the file never writes it.
IN_THE_LOOP = (" The spec loop started this session, and work with no such file is work you cannot do. So when you stop, "
               "begin your last message with this line:\n"
               "BLOCKED {0} is missing. Run /skillworks:skillworks-setup to write it.")


def sidecar_steering(top):
    sidecar = repo_steering_of(top).sidecar
    return sidecar.root if sidecar else None


def steering_root(top):
    return repo_steering_of(top).steering.root


# For a key with a default, so a missing or torn file never stops a run.
def loop_setting(top, key):
    try:
        held = json.loads((steering_root(top) / LOOP_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return held.get(key) if isinstance(held, dict) else None


def top(runner, where):
    found = runner.run(["git", "-C", where, "rev-parse", "--show-toplevel"])
    if found.status != 0:
        raise refusal("{} is not in a git repository.".format(where))
    return found.out.strip()


def folder_files(root, path):
    return sorted(entry.name for entry in Path(root, path).iterdir() if entry.is_file())


def listing(path, names):
    return "".join("{}/{}\n".format(path.rstrip("/"), name) for name in names)


def setup_writes(path):
    folder, _, name = path.rstrip("/").rpartition("/")
    return path.rstrip("/") == RULES_FOLDER or (folder in (STEERING_FOLDER, RULES_FOLDER) and (SEEDS / name).is_file())


def said_of_missing(path):
    if not setup_writes(path):
        return "{} is missing.".format(path)
    return (SETUP_WRITES + (IN_THE_LOOP if in_a_loop_session() else "")).format(path)


def main(argv, runner, out, err, where=None):
    where = where or os.getcwd()
    try:
        if len(argv) != 1:
            raise misuse(USAGE)
        path = argv[0]
        root = steering_root(top(runner, where))
        on_disk = Path(root, path)
        if on_disk.is_file():
            out.write(on_disk.read_bytes().decode("utf-8"))
        elif on_disk.is_dir():
            out.write(listing(path, folder_files(root, path)))
        else:
            raise refusal(said_of_missing(path))
        return 0
    except Stop as stop:
        err.write(stop.said)
        return stop.status


if __name__ == "__main__":
    speaking_any_character(sys.stdout)
    speaking_any_character(sys.stderr)
    # python -m runs from the scripts folder, so the caller's folder is handed in first.
    sys.exit(main(sys.argv[2:], Subprocess(), sys.stdout, sys.stderr, sys.argv[1]))
