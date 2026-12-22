# Read as chains, because a row added and then moved before the merge has a first path no default branch ever holds.

from reuse_map.change_file import ADDED, REMOVED
from reuse_map.reuse_map import Added, NetChange, name_key


def name_before(change):
    if change["kind"] == ADDED:
        return None
    if change["kind"] == REMOVED:
        return change["use"], change["path"]
    return change["old-use"], change["old-path"]


def name_after(change):
    return None if change["kind"] == REMOVED else (change["use"], change["path"])


def carries_on(chain, change):
    before, last = name_before(change), name_after(chain[-1]["change"])
    return before is not None and last is not None and name_key(*before) == name_key(*last)


def chains_of(entries):
    chains = []
    for entry in entries:
        chain = next((each for each in reversed(chains) if carries_on(each, entry["change"])), None)
        if chain is None:
            chains.append([entry])
        else:
            chain.append(entry)
    return chains


def names_in(chain):
    names = [name_before(chain[0]["change"])] + [name_after(entry["change"]) for entry in chain]
    return tuple(name for name in names if name is not None)


# A removal waits for every path the Reusable had, because a branch not merged yet leaves the oldest one in place.
def is_ready(chain, on_branch):
    held = [name_key(*name)[1] in on_branch for name in names_in(chain)]
    return not any(held) if chain[-1]["change"]["kind"] == REMOVED else held[-1]


# The longest part that is ready, so a later change that still waits holds back none of the ones before it.
def ready_part(chain, on_branch):
    return next((chain[:size] for size in range(len(chain), 0, -1) if is_ready(chain[:size], on_branch)), [])


def net_change(chain):
    first = chain[0]["change"]
    added = Added(first["area"], first.get("covers", ""), first["need"], first.get("trap", "")) \
        if first["kind"] == ADDED else None
    return NetChange(names_in(chain), added, chain[-1]["change"]["kind"] == REMOVED)
