# Under Sidecar Steering the map never names code the default branch lacks, so a Landed ticket's changes wait here.

import json

from clock.clock import Clock
from reuse_map.change_file import fault_in, said_of
from sidecar.sidecar import Sidecar

LIST = "waiting-map-changes.jsonl"

NAMED = ("spec", "ticket", "branch")


def entry_in(line):
    try:
        held = json.loads(line)
    except ValueError:
        return None
    if not isinstance(held, dict) or not all(isinstance(held.get(key), str) for key in NAMED):
        return None
    return None if fault_in(held.get("change")) else held


def lines_in(folder):
    if not (folder / LIST).is_file():
        return []
    # Not splitlines, which also breaks on marks JSON leaves bare in a string, and would lose that change.
    return (folder / LIST).read_text(encoding="utf-8").split("\n")


def entries_in(folder):
    return [entry for entry in map(entry_in, lines_in(folder)) if entry is not None]


def said_of_waiting(entry):
    return "{} {}, waiting for {}".format(entry["ticket"], said_of(entry["change"]), entry["branch"])


class Waiting:
    def __init__(self, runner, where, clock=None):
        self.sidecar = Sidecar.of(runner, where, clock or Clock())

    def entries(self):
        return self.sidecar.read(entries_in, [])

    # Read and written under one lock, so a ticket that Lands twice adds each change once.
    def add(self, spec, ticket, branch, changes):
        def append(folder):
            held = entries_in(folder)
            with (folder / LIST).open("a", encoding="utf-8", newline="\n") as kept:
                for change in changes:
                    entry = {"spec": spec, "ticket": ticket, "branch": branch, "change": change}
                    if entry not in held:
                        held.append(entry)
                        kept.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self.sidecar.write(append)

    # `settle` writes the map under this same lock, and an unreadable line stays, because a person may still mend it.
    def take_out(self, settle):
        def rewrite(folder):
            done = settle(folder, entries_in(folder))
            if done:
                kept = [line for line in lines_in(folder) if entry_in(line) not in done]
                (folder / LIST).write_text("\n".join(kept), encoding="utf-8", newline="\n")
        self.sidecar.write(rewrite)
