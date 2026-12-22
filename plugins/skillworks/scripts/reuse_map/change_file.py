# Pure, so each way a Session can write its changes wrong is proved on a string and never on a run.

import json
from typing import NamedTuple

CHANGE_FILE = ".spec-loop/reuse-map-changes.json"

ADDED = "added"
MOVED = "moved"
REMOVED = "removed"

OWED = {
    ADDED: ("area", "need", "use", "path"),
    MOVED: ("old-use", "old-path", "use", "path"),
    REMOVED: ("use", "path"),
}
OPTIONAL = {ADDED: ("covers", "trap"), MOVED: (), REMOVED: ()}


class ChangesRead(NamedTuple):
    changes: list
    faults: list


def fault_in(change):
    if not isinstance(change, dict):
        return "it is not an object"
    kind = change.get("kind")
    if not isinstance(kind, str) or kind not in OWED:
        return "its kind is not {}, {} or {}".format(ADDED, MOVED, REMOVED)
    for key in OWED[kind]:
        if not isinstance(change.get(key), str) or not change[key].strip():
            return 'it names no "{}"'.format(key)
    for key in OPTIONAL[kind]:
        if not isinstance(change.get(key, ""), str):
            return 'its "{}" is not text'.format(key)
    return None


def as_kept(change):
    kind = change["kind"]
    held = {key: change[key].strip() for key in OWED[kind] + OPTIONAL[kind] if key in change}
    return {"kind": kind, **held}


# One bad change is left out alone, so it never costs the ticket its good ones.
def read_changes(text):
    try:
        held = json.loads(text)
    except ValueError as failed:
        return ChangesRead([], ["it is not JSON: {}".format(failed)])
    listed = held.get("changes") if isinstance(held, dict) else None
    if not isinstance(listed, list):
        return ChangesRead([], ['it holds no "changes" list'])
    changes, faults = [], []
    for at, change in enumerate(listed, 1):
        fault = fault_in(change)
        if fault:
            faults.append("change {}: {}".format(at, fault))
        else:
            changes.append(as_kept(change))
    return ChangesRead(changes, faults)


def said_of(change):
    if change["kind"] == ADDED:
        return "added `{}` to the area {}, at {}".format(change["use"], change["area"], change["path"])
    if change["kind"] == REMOVED:
        return "removed `{}`, which was at {}".format(change["use"], change["path"])
    renamed = " to `{}`".format(change["use"]) if change["use"] != change["old-use"] else ""
    moved = ", now at " + change["path"] if change["path"] != change["old-path"] else ""
    return "changed `{}`{}{}".format(change["old-use"], renamed, moved)
