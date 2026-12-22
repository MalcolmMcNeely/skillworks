from pathlib import Path, PurePosixPath
from typing import NamedTuple

from reuse_map.map_readers import steering_reader
from reuse_map.reuse_map import INDEX_FILE, named, read_index, read_rows


class Checked(NamedTuple):
    filled: bool
    bad: list
    # Set when git would not list the branch, so no row was judged and none may be called bad.
    fault: str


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
