from typing import NamedTuple

from reuse_map.map_readers import map_at
from reuse_map.reuse_map import INDEX_FILE, Row, named, read_index, read_rows

# In this order, because a row that kept its name is the same Reusable wherever the code moved.
SAME_REUSABLE = ("use", "path", "need")


class Placed(NamedTuple):
    file: str
    row: Row


def placed_rows(read):
    return [Placed(area.file, row) for area in read_index(read(INDEX_FILE) or "").areas if area.file
            for row in read_rows(read(area.file) or "")]


# A row that only moved to another area says the same as before, so it is no change.
def missing_from(placed, others):
    held = {other.row for other in others}
    return [each for each in placed if each.row not in held]


def paired(gone, new):
    pairs = []
    for key in SAME_REUSABLE:
        for old in list(gone):
            same = next((each for each in new if getattr(each.row, key)
                         and getattr(each.row, key) == getattr(old.row, key)), None)
            if same:
                pairs.append((old, same))
                gone.remove(old)
                new.remove(same)
    return pairs


def said_of_change(old, new):
    renamed = " to " + named(new.row) if named(new.row) != named(old.row) else ""
    moved = ", now at " + new.row.path if new.row.path != old.row.path else ""
    return "changed {}{} in {}{}".format(named(old.row), renamed, new.file, moved)


def changed_rows(before, after):
    rows_before, rows_after = placed_rows(before), placed_rows(after)
    gone, new = missing_from(rows_before, rows_after), missing_from(rows_after, rows_before)
    pairs = paired(gone, new)
    return (["added {} to {}, at {}".format(named(row), file, row.path) for file, row in new]
            + [said_of_change(old, same) for old, same in pairs]
            + ["removed {} from {}".format(named(row), file) for file, row in gone])


def rows_changed_between(runner, top, base, head):
    return changed_rows(map_at(runner, top, base), map_at(runner, top, head))
