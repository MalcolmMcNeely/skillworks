from typing import NamedTuple

from reuse_map.map_readers import paths_on, steering_reader
from reuse_map.reuse_map import INDEX_FILE, named, path_in_git, read_index, read_rows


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
            elif path_in_git(row.path) not in on_branch:
                fault = "its path {} is not on {}".format(row.path, branch)
            else:
                continue
            bad.append("{} in {}: {}".format(named(row), area.file, fault))
    return bad


def check_reuse_map(runner, top, branch):
    read = steering_reader(runner, top, branch)
    index = read_index(read(INDEX_FILE) or "")
    paths, fault = paths_on(runner, top, branch)
    if fault:
        return Checked(index.filled, [], fault)
    return Checked(index.filled, bad_rows(index.areas, read, paths, branch), "")
