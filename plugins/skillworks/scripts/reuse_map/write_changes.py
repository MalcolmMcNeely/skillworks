import io
import os
import sys
import time
from pathlib import Path
from typing import NamedTuple

from branches.default_branch import named_by_origin
from fetch_origin import fetch_origin
from output.streams import speaking_any_character
from reuse_map.change_file import said_of
from reuse_map.changed_rows import changed_rows
from reuse_map.map_readers import paths_on
from reuse_map.ready import chains_of, net_change, ready_part
from reuse_map.reuse_map import CannotWrite, map_with
from reuse_map.waiting import Waiting, said_of_waiting
from runner import Subprocess
from sidecar.sidecar_git import reason_in
from steering.steering_file import sidecar_steering
from stop import Stop, misuse, refusal

CLEAR_DROPPED = "--clear-dropped"

USAGE = "usage: write-map-changes [{}]\n".format(CLEAR_DROPPED)


class Written(NamedTuple):
    rows: list
    cleared: list
    waiting: list
    warnings: list


def reason_of(failed):
    return failed.said.removeprefix("FAIL  ").strip() if isinstance(failed, Stop) else str(failed)


# Asked and fetched each time, because this clone's own copy can be older than the merge a change waits for.
def paths_on_the_default_branch(runner, where, wait):
    branch, said = named_by_origin(runner, where)
    if branch is None:
        raise refusal("origin could not be read, or it names no default branch: " + reason_in(said))
    err = io.StringIO()
    if not fetch_origin(runner, where, branch, err, wait):
        raise refusal("origin could not be read: " + reason_in(err.getvalue()))
    paths, fault = paths_on(runner, where, branch)
    if fault:
        raise refusal("git would not list origin/{}: {}".format(branch, fault))
    return paths


# Origin itself is asked, because this clone keeps its own copy of a branch long after origin dropped it.
def branches_on_origin(runner, where):
    asked = runner.run(["git", "-C", where, "ls-remote", "--heads", "origin"])
    if asked.status != 0:
        raise refusal("origin could not be read: " + reason_in(asked.err))
    return {line.split("\t", 1)[1].removeprefix("refs/heads/") for line in asked.out.splitlines() if "\t" in line}


# Bytes both ways, so no line ending the team chose is changed.
def reader_of(folder):
    def read(path):
        try:
            return (folder / path).read_bytes().decode("utf-8")
        except FileNotFoundError:
            return None
    return read


def write_texts(folder, texts):
    for path in texts:
        if not (folder / path).resolve().is_relative_to(folder.resolve()):
            raise CannotWrite("{} is outside the Sidecar".format(path))
    for path, text in texts.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(text.encode("utf-8"))


def tickets_of(chain):
    return ", ".join(dict.fromkeys(entry["ticket"] for entry in chain))


def write_chain(folder, chain):
    read = reader_of(folder)
    texts = map_with(read, net_change(chain))
    said = changed_rows(read, lambda path: texts[path] if path in texts else read(path))
    write_texts(folder, texts)
    return ["{} {}".format(tickets_of(chain), each) for each in said]


# A fault becomes a warning and is never raised, so the run that asks for this goes on whatever it meets.
def write_ready_changes(runner, where, wait, clock=None, clear_dropped=False):
    rows, dropped, cleared, warnings = [], [], [], []
    entries = []
    if sidecar_steering(where) is None:
        return Written(rows, cleared, entries, warnings)

    # A ticket that Lands after origin was asked pushes a branch the answer lacks, so only a change seen before counts.
    def is_dropped(entry):
        return clear_dropped and entry in entries and entry["branch"] not in branches

    def settle(folder, held):
        done = []
        for chain in chains_of(held):
            ready = ready_part(chain, paths)
            dropped.extend(entry for entry in chain[len(ready):] if is_dropped(entry))
            if not ready:
                continue
            try:
                rows.extend(write_chain(folder, ready))
                done += ready
            except (CannotWrite, OSError, ValueError) as failed:
                warnings.append("{} {}: it could not be written to the Reuse map, so it keeps waiting: {}".format(
                    tickets_of(ready), "; ".join(said_of(entry["change"]) for entry in ready), failed))
        return done + dropped

    try:
        waiting = Waiting(runner, where, clock)
        entries = waiting.entries()
        if entries:
            # Asked before the fetch, or a branch merged and deleted between the two would read as dropped.
            branches = branches_on_origin(runner, where) if clear_dropped else set()
            paths = paths_on_the_default_branch(runner, where, wait)
            waiting.take_out(settle)
            cleared = dropped
            entries = waiting.entries()
    except (OSError, ValueError, Stop) as failed:
        warnings.append("{} waiting change was written to the Reuse map{}, because {}".format(
            "not every" if rows else "no", " and none was cleared" if clear_dropped and not cleared else "",
            reason_of(failed)))
    return Written(rows, cleared, entries, warnings)


def main(argv, runner, out, err, wait, where=None):
    where = where or os.getcwd()
    try:
        if argv not in ([], [CLEAR_DROPPED]):
            raise misuse(USAGE)
        if sidecar_steering(where) is None:
            out.write("the Steering sits in the repo, so each ticket changes the Reuse map itself and no change waits\n")
            return 0
        written = write_ready_changes(runner, Path(where).as_posix(), wait, clear_dropped=CLEAR_DROPPED in argv)
        for said in written.rows:
            out.write("ok    {}\n".format(said))
        for entry in written.cleared:
            out.write("clear {} {}, because {} is gone from origin\n".format(
                entry["ticket"], said_of(entry["change"]), entry["branch"]))
        for entry in written.waiting:
            out.write("wait  {}\n".format(said_of_waiting(entry)))
        for said in written.warnings:
            err.write("WARN  {}\n".format(said))
        if not any(written):
            out.write("no change was written to the Reuse map, and none waits\n")
        return 0
    except Stop as stop:
        err.write(stop.said)
        return stop.status


if __name__ == "__main__":
    speaking_any_character(sys.stdout)
    speaking_any_character(sys.stderr)
    # python -m runs from the scripts folder, so the caller's folder is handed in first.
    sys.exit(main(sys.argv[2:], Subprocess(), sys.stdout, sys.stderr, time.sleep, sys.argv[1]))
