from pathlib import Path, PurePosixPath
from typing import NamedTuple

from steering.steering_file import sidecar_steering

from reuse_map.reuse_map import INDEX_FILE, read_index, read_rows


class Checked(NamedTuple):
    filled: bool
    bad: list
    # Set when git would not list the branch, so no row was judged and none may be called bad.
    fault: str


# Under repo Steering a Session reads the map in a worktree cut from origin, so a checkout left behind would mislead.
def steering_reader(runner, top, branch):
    sidecar = sidecar_steering(top)

    def from_sidecar(path):
        try:
            return (sidecar / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None

    def from_branch(path):
        ran = runner.run(["git", "-C", Path(top).as_posix(), "cat-file", "blob", "origin/{}:{}".format(branch, path)])
        return ran.out if ran.status == 0 else None
    return from_sidecar if sidecar else from_branch


def named(row):
    if row.use:
        return "`{}`".format(row.use)
    return 'the row for "{}"'.format(row.need) if row.need else "a row with no name"


def bad_rows(areas, read, on_branch, branch):
    bad = []
    for area in areas:
        text = read(area.file) if area.file else None
        if text is None:
            bad.append("the area {}: {}".format(
                area.name, "its file {} is missing".format(area.file) if area.file else "it names no file"))
            continue
        for row in read_rows(text):
            if not row.path:
                fault = "it names no path"
            # A folder is written with a slash at its end as often as without one, and git lists it without.
            elif PurePosixPath(row.path).as_posix() not in on_branch:
                fault = "its path {} is not on {}".format(row.path, branch)
            else:
                continue
            bad.append("{} in {}: {}".format(named(row), area.file, fault))
    return bad


def check_reuse_map(runner, top, branch):
    read = steering_reader(runner, top, branch)
    index = read_index(read(INDEX_FILE) or "")
    # NUL between the names, because git quotes a name with a letter outside ASCII when it ends lines.
    listed = runner.run(["git", "-C", Path(top).as_posix(), "ls-tree", "-r", "-t", "-z", "--name-only",
                         "--full-tree", "origin/" + branch])
    if listed.status != 0:
        return Checked(index.filled, [], listed.err.strip())
    return Checked(index.filled, bad_rows(index.areas, read, set(listed.out.split("\0")), branch), "")
