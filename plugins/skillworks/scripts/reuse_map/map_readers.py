from pathlib import Path

from steering.steering_file import sidecar_steering


def map_at(runner, top, commit):
    def read(path):
        ran = runner.run(["git", "-C", Path(top).as_posix(), "cat-file", "blob", "{}:{}".format(commit, path)])
        return ran.out if ran.status == 0 else None
    return read


def paths_on(runner, top, branch):
    # NUL between the names, because git quotes a name with a letter outside ASCII when it ends lines.
    listed = runner.run(["git", "-C", Path(top).as_posix(), "ls-tree", "-r", "-t", "-z", "--name-only",
                         "--full-tree", "origin/" + branch])
    if listed.status != 0:
        # Never empty, or a branch git would not list would read as one that holds no path at all.
        return set(), listed.err.strip() or "git gave no reason"
    return set(listed.out.split("\0")), ""


# Under repo Steering a Session reads the map in a worktree cut from origin, so a checkout left behind would mislead.
def steering_reader(runner, top, branch):
    sidecar = sidecar_steering(top)

    def from_sidecar(path):
        try:
            return (sidecar / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    return from_sidecar if sidecar else map_at(runner, top, "origin/" + branch)
