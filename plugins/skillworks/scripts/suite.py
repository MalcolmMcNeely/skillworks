#
# The whole suite, as the repo's Suite file names it.
#
# Three callers share one stop rule: the landing, the driver and `skillworks-suite`.
#
# The repo owns the list, so nothing here names a command, a folder or a tool of any one repo.
# A machine short of what the checks need is not a red suite, so readiness is proved first.
# Readiness runs one command at a time, because two checks can share one install.
# The checks then run together, so the Suite takes as long as its slowest check.
# A check that passed keeps a Proof of its inputs, so it never runs again on the same ones.
# A check names what it ignores, not what it reads, so a path left off costs a run, never a red pass.
# A command is an argument list and never a shell line, so it reads the same on every machine.
# An `unless` path that exists skips its readiness command, so an install is not done twice.
# Some repos have tests that flake, and only the repo knows, so its file says how often red runs.
# A check red and then green is a Flake, and it is always reported, so a second run never hides it.
# A check can name an image, for tests that start processes an OS is slow to start.
# Fresh mode trusts no Proof and no image, so a Proof gone stale outside the repo is caught.
# Only the driver keeps a red, in memory and for one ticket, so a red the machine caused never sticks.
# A Trial runs part of a check, so it keeps no Proof and reads none: a part never stands for the whole.

import hashlib
import json
import os
import posixpath
import re
import shutil
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from dotnet.build_helpers import build_helper_changes
from output.streams import speaking_any_character
from runner import Ran, Subprocess
from steering.steering_file import STEERING_FOLDER, steering_root
from stop import Stop, misuse, refusal

USAGE = "usage: skillworks-suite [--fresh [--base <commit>] | --image <Dockerfile> -- <command>]\n"
SUITE_FILE = STEERING_FOLDER + "/suite.json"
REPO_IN_IMAGE = "/repo"
PROOFS = "skillworks/proofs"
# Apart from the repo's own names, so a Sidecar file never reads as the repo file of the same path.
SIDECAR_MARK = "sidecar:"
SIDECAR_CLAUDE_MD = "CLAUDE.md"
# Only these make a check what it is, so an edit to another check leaves this one's Proofs standing.
KEYED = ("command", "folder", "image", "ignores", "ready")
# The check comes last, and a record made before it was kept still reads as a Proof.
RECORD = re.compile(r"([0-9a-f]{64}) (\d{4}-\d\d-\d\d \d\d:\d\d UTC)(?: ([0-9a-f]{64}))?")
NO_WHEN = ("a check carries `when`, which the Suite no longer reads. Replace it with `ignores`: the "
           "paths, as git pathspecs from the repo root, that the check cannot be changed by. A check "
           "reads every file git does not ignore, less its `ignores`, and runs again only when one "
           "of them changes")
RERUN_IN_IMAGE = ("a check names both `rerun` and `image`. A check that runs in an image runs on a "
                  "copy of the files, so its Rerun cannot read what the first run left")
PREBUILD_IN_IMAGE = ("a check names both `prebuild` and `image`. A check that runs in an image runs "
                     "on a copy of the files, apart from what the Prebuild built")


class CheckSaid(NamedTuple):
    check: str
    said: str
    red: bool


class Outcome(NamedTuple):
    passed: bool
    said: str
    # False when the checks never started, so nothing at all was proved about the work.
    ready: bool = True
    each_said: tuple = ()
    flakes: tuple = ()
    # None when every check was in play, so a caller can tell a Suite that skipped none from one that touched none.
    touched: tuple = None
    checks: int = 0

    @property
    def red(self):
        return tuple(each.check for each in self.each_said if each.red)


class Flake(NamedTuple):
    check: str
    said: str


class Ready(NamedTuple):
    command: list
    message: str
    unless: str


class Prebuild(NamedTuple):
    name: str
    command: list
    folder: Path
    # As the file wrote it, so the key holds no worktree's path and every worktree shares the Proofs.
    entry: dict


class Check(NamedTuple):
    command: list
    folder: Path
    ready: Ready
    image: str = None
    ignores: list = ()
    keyed: str = ""
    rerun: list = None
    prebuild: Prebuild = None
    # A Check maker that made nothing, so its red stands in the place of the checks it would have made.
    failed: Ran = None
    # Shared by every check one capped entry made, so its command and its Rerun hold one place each.
    cap: threading.Semaphore = None

    # The image holds the check's own program, so the host needs only docker.
    def programs(self):
        command = ["docker"] if self.image else [self.command[0]]
        return (command + ([self.ready.command[0]] if self.ready else [])
                + ([self.prebuild.command[0]] if self.prebuild else []))

    # Every Proof of this entry carries it, so a red fresh run can find them all.
    def named(self):
        return hashlib.sha256(self.keyed.encode("utf-8")).hexdigest()


class Proof(NamedTuple):
    key: str
    made: str


class Proofs:
    # One record is one write to a file opened for append, so two loops at once cannot mix records.
    def __init__(self, path):
        self.path = path

    # The last piece has no newline after it, so it is empty or a record torn mid-write.
    def lines(self):
        if self.path is None or not self.path.is_file():
            return []
        return self.path.read_text(encoding="utf-8", errors="replace").split("\n")[:-1]

    def of(self, key):
        for line in self.lines():
            record = RECORD.fullmatch(line)
            if record and record.group(1) == key:
                return Proof(key, record.group(2))
        return None

    def keep(self, key, made, check):
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        written = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(written, "{} {} {}\n".format(key, made, check).encode("utf-8"))
        finally:
            os.close(written)

    # Swapped in whole, so no reader meets a torn store; a racing append lost costs a run, not a pass.
    def forget(self, checks, keys):
        lines = self.lines()
        kept = []
        for line in lines:
            record = RECORD.fullmatch(line)
            if record and (record.group(1) in keys or record.group(3) in checks):
                continue
            kept.append(line)
        if len(kept) == len(lines):
            return
        held, swapped = tempfile.mkstemp(dir=self.path.parent)
        with os.fdopen(held, "w", encoding="utf-8", newline="\n") as file:
            file.write("".join(line + "\n" for line in kept))
        os.replace(swapped, self.path)


class Unreadable(Exception):
    pass


def is_list_of_words(value):
    return isinstance(value, list) and bool(value) and all(
        isinstance(word, str) and word for word in value)


def command_of(entry):
    command = entry.get("command") if isinstance(entry, dict) else None
    if not is_list_of_words(command):
        raise Unreadable("a command that is not a list of words")
    return command


def ignores_of(entry):
    if "when" in entry:
        raise Unreadable(NO_WHEN)
    if "ignores" not in entry:
        return []
    if not is_list_of_words(entry["ignores"]):
        raise Unreadable("an ignores that is not a list of paths")
    return entry["ignores"]


def rerun_of(entry):
    if "rerun" not in entry:
        return None
    if not is_list_of_words(entry["rerun"]):
        raise Unreadable("a rerun that is not a list of words")
    if "image" in entry:
        raise Unreadable(RERUN_IN_IMAGE)
    return entry["rerun"]


BASELINE_FIELDS = ("command", "folder", "image")


def folder_of(entry):
    folder = entry.get("folder", ".")
    if not isinstance(folder, str) or not folder:
        raise Unreadable("a folder that is not a path")
    return folder


def keyed_entry(entry, prebuild=None):
    keyed = {field: entry.get(field) for field in KEYED}
    # Only when named, so a check with no Rerun keeps the key, and the Proofs, it had before Reruns.
    if "rerun" in entry:
        keyed["rerun"] = entry["rerun"]
    if prebuild is not None:
        keyed["prebuild"] = {"name": prebuild.name, "entry": prebuild.entry}
    return json.dumps(keyed, sort_keys=True)


def prebuild_of(entry, prebuilds):
    if "prebuild" not in entry:
        return None
    name = entry["prebuild"]
    if not isinstance(name, str) or name not in prebuilds:
        raise Unreadable("a check names the Prebuild `{}`, and the file holds no Prebuild of that "
                         "name".format(name))
    if "image" in entry:
        raise Unreadable(PREBUILD_IN_IMAGE)
    return prebuilds[name]


def maker_command_of(entry):
    if "command" in entry:
        raise Unreadable("an entry names both `command` and `checks-from`, and takes one of them")
    command = entry["checks-from"]
    if not is_list_of_words(command):
        raise Unreadable("a checks-from that is not a list of words")
    # Read before the Check maker runs, so a fault in the file is never read as a red Check maker.
    ignores_of(entry)
    if "ready" in entry:
        command_of(entry["ready"])
    max_parallel_of(entry)
    return command


def max_parallel_of(entry):
    if "max-parallel" not in entry:
        return None
    cap = entry["max-parallel"]
    # Python counts a JSON true as an int, and a cap of true means nothing.
    if not isinstance(cap, int) or isinstance(cap, bool) or cap < 1:
        raise Unreadable("max-parallel is not a count of 1 or more")
    return cap


# The entry speaks for every check it made, so the team says once what all of them need.
def given_beside(made, entry):
    if not isinstance(made, dict):
        raise Unreadable("it printed a check that is not an entry")
    given = dict(made)
    if "ready" in entry:
        given["ready"] = entry["ready"]
    if "ignores" in entry:
        given["ignores"] = list(ignores_of(made)) + list(ignores_of(entry))
    return given


def failed_maker(command, folder, ran, why):
    said = ("The Check maker {} made no checks, because {}. What it said:\n{}").format(
        " ".join(command), why, ran.out + ran.err)
    return Check(command, folder, None, failed=Ran(ran.status or 1, said, ""))


def image_of(entry, held):
    if "image" not in entry:
        return None
    image = entry["image"]
    if not isinstance(image, str) or not image or not held(image):
        raise Unreadable("an image that is not a Dockerfile in the repo")
    return image


class KeptRed(NamedTuple):
    said: str


def did_not_run(check, proof):
    return "{} did not run, because Proof {}, made {}, holds its inputs\n".format(
        " ".join(check.command), proof.key[:12], proof.made)


def red_again(check, kept):
    return ("{} did not run, because it went red on the same inputs at this ticket's Suite step "
            "before. What it said then:\n{}").format(" ".join(check.command), kept.said)


def prebuild_failed(check, failed):
    return ("{} did not run, because its Prebuild {}, {}, went red. What the Prebuild said:\n{}"
            ).format(" ".join(check.command), check.prebuild.name,
                     " ".join(check.prebuild.command), failed.out + failed.err)


def said_by(check, held, each):
    if each is not None:
        return each.out + each.err
    if isinstance(held, Proof):
        return did_not_run(check, held)
    if isinstance(held, KeptRed):
        return red_again(check, held)
    return held.out + held.err


FULL_RUNS = ("all", "touched")


def full_run_of(parsed):
    full_run = parsed.get("full-run", "all")
    if full_run not in FULL_RUNS:
        raise Unreadable("full-run is not {}".format(" or ".join('"{}"'.format(each) for each in FULL_RUNS)))
    return full_run


def unreadable(fault):
    return "the Suite file {} cannot be run, because {}\n".format(SUITE_FILE, fault)


def inputs_of(check):
    return [":(top)", *(":(top,exclude)" + path for path in check.ignores)]


def same_path(one, other):
    return posixpath.normpath(one.replace("\\", "/")) == posixpath.normpath(other.replace("\\", "/"))


def utc_now():
    return datetime.now(timezone.utc)


class Suite:
    # The driver hands in its kept reds, and every other caller none, so only a ticket's own red sticks.
    def __init__(self, runner, worktree, now=utc_now, fresh=False, kept_reds=None, base=None):
        self.runner = runner
        self.tree = Path(worktree)
        self.now = now
        self.fresh = fresh
        self.base = base
        self.kept_reds = kept_reds
        self.steering = steering_root(self.tree)
        self.host_changes = build_helper_changes(self.tree)

    # A command in an image does not come here, because its container takes its Build helpers with it.
    def run_on_host(self, command, folder):
        return self.runner.run(command, folder.as_posix(), env=self.host_changes)

    def steering_holds(self, path):
        return (self.steering / path).is_file()

    def suite_text(self):
        path = self.steering / SUITE_FILE
        if not path.is_file():
            raise Unreadable("no such file")
        return path.read_text(encoding="utf-8")

    def parsed(self):
        try:
            parsed = json.loads(self.suite_text())
        except ValueError as fault:
            raise Unreadable("it is not JSON: {}".format(fault))
        if not isinstance(parsed, dict):
            raise Unreadable("it names no checks")
        return parsed

    # Read with the checks, so a baseline no driver could run makes the whole file unreadable.
    def baseline_of(self, parsed):
        if "baseline" not in parsed:
            return None
        entry = parsed["baseline"]
        if not isinstance(entry, dict):
            raise Unreadable("a baseline that is not an entry")
        others = sorted(set(entry) - set(BASELINE_FIELDS))
        if others:
            raise Unreadable("a baseline that carries {}, and a baseline takes only {}".format(
                ", ".join(others), ", ".join(BASELINE_FIELDS)))
        return Check(command_of(entry), self.tree / folder_of(entry), None,
                     image_of(entry, self.steering_holds))

    def baseline(self):
        parsed = self.parsed()
        self.read()
        return self.baseline_of(parsed)

    def read(self):
        parsed = self.parsed()
        self.baseline_of(parsed)
        runs = parsed.get("runs", 1)
        # Python counts a JSON true as an int, and a Suite run true times means nothing.
        if not isinstance(runs, int) or isinstance(runs, bool) or runs < 1:
            raise Unreadable("runs is not a count of 1 or more")
        full_run_of(parsed)
        entries = parsed.get("checks")
        if not isinstance(entries, list) or not entries:
            raise Unreadable("it names no checks")

        prebuilds = self.prebuilds_of(parsed)
        wanted = []
        for entry in entries:
            if isinstance(entry, dict) and "checks-from" in entry:
                wanted.extend(self.made_by(entry))
            else:
                wanted.append(self.check_of(entry, prebuilds))
        return wanted, runs

    def check_of(self, entry, prebuilds, keyed=None):
        # A cap on one check means nothing, and a key that does nothing looks as if it works.
        if isinstance(entry, dict) and "max-parallel" in entry:
            raise Unreadable("an entry names both `command` and `max-parallel`, and only an entry "
                             "that holds `checks-from` takes `max-parallel`")
        ready = entry.get("ready") if isinstance(entry, dict) else None
        if ready is not None:
            ready = Ready(command_of(ready), str(ready.get("message", "")), ready.get("unless"))
        # Read in fresh mode too, so a Suite file that names a missing image is never green.
        image = image_of(entry, self.steering_holds)
        prebuild = prebuild_of(entry, prebuilds)
        own = keyed_entry(entry, prebuild)
        return Check(command_of(entry), self.tree / entry.get("folder", "."), ready,
                     None if self.fresh else image, ignores_of(entry),
                     own if keyed is None else keyed(own), rerun_of(entry), prebuild)

    # Run at each read, so a check the repo gained since the last run is in this one.
    def made_by(self, entry):
        command = maker_command_of(entry)
        folder = self.tree / folder_of(entry)
        ran = self.run_on_host(command, folder)
        if ran.status != 0:
            return [failed_maker(command, folder, ran, "it went red")]
        try:
            printed = json.loads(ran.out)
            made = printed.get("checks") if isinstance(printed, dict) else None
            if not isinstance(made, list):
                raise Unreadable("it printed no checks")
            prebuilds = self.prebuilds_of(printed)
            # The entry as the file wrote it, so an edit to it runs every check it made again.
            beside = json.dumps(entry, sort_keys=True)
            limit = max_parallel_of(entry)
            cap = threading.Semaphore(limit) if limit else None
            keyed = lambda own: json.dumps({"checks-from": beside, "check": own})
            checks = [self.check_of(given_beside(each, entry), prebuilds, keyed) for each in made]
            return [each._replace(cap=cap) for each in checks]
        except (ValueError, Unreadable) as fault:
            return [failed_maker(command, folder, ran, "the Suite cannot read what it printed: {}"
                                 .format(fault))]

    def prebuilds_of(self, parsed):
        named = parsed.get("prebuilds", {})
        if not isinstance(named, dict):
            raise Unreadable("a prebuilds that is not a set of named entries")
        return {name: Prebuild(name, command_of(entry), self.tree / folder_of(entry), entry)
                for name, entry in named.items()}

    # In the common git directory, so every worktree of the clone shares them and nothing pushes them.
    def proofs(self):
        tree = self.tree.as_posix()
        asked = self.runner.run(
            ["git", "-C", tree, "rev-parse", "--path-format=absolute", "--git-common-dir"], tree)
        common = asked.out.strip()
        return Proofs(Path(common) / PROOFS if asked.status == 0 and common else None)

    # Read from the worktree as it is, so uncommitted work is proved as well as committed work.
    def listed_inputs(self, check):
        tree = self.tree.as_posix()
        return self.runner.run(
            ["git", "-C", tree, "ls-files", "--cached", "--others", "--exclude-standard", "-z",
             "--", *inputs_of(check)], tree)

    def base_unreadable(self):
        tree = self.tree.as_posix()
        asked = self.runner.run(
            ["git", "-C", tree, "rev-parse", "--verify", "--quiet", self.base + "^{commit}"], tree)
        if asked.status == 0:
            return ""
        return ("the base commit {} is not a commit git can read in {}, so the Suite cannot tell "
                "which checks are touched.\n").format(self.base, tree)

    # A rename is read as a delete and an add, so a check that read the old path is touched too.
    # A git that cannot answer counts as a change, so a fault costs a run and never a skipped check.
    def touches(self, check):
        tree = self.tree.as_posix()
        for asked in (["diff", "--name-only", "--no-renames", "-z", self.base],
                      ["ls-files", "--others", "--exclude-standard", "-z"]):
            listed = self.runner.run(["git", "-C", tree, *asked, "--", *inputs_of(check)], tree)
            if listed.status != 0 or listed.out.strip("\0"):
                return True
        return False

    def key_of(self, check, digests):
        listed = self.listed_inputs(check)
        if listed.status != 0:
            return None
        key = hashlib.sha256(check.keyed.encode("utf-8"))
        for name in sorted({name for name in listed.out.split("\0") if name}):
            path = self.tree / name
            # A tracked file the worktree deleted is still listed, and it is no input.
            if not path.is_file():
                continue
            if name not in digests:
                digests[name] = hashlib.sha256(path.read_bytes()).hexdigest()
            key.update("\0{}\0{}".format(name, digests[name]).encode("utf-8"))
        for name in self.sidecar_inputs(check):
            marked = SIDECAR_MARK + name
            if marked not in digests:
                digests[marked] = hashlib.sha256((self.steering / name).read_bytes()).hexdigest()
            key.update("\0{}\0{}".format(marked, digests[marked]).encode("utf-8"))
        return key.hexdigest()

    # Only the Steering, because the Tracker writes the rest of the Sidecar on every close and no check reads it.
    def sidecar_inputs(self, check):
        if self.steering == self.tree:
            return []
        steering = self.steering / STEERING_FOLDER
        names = {path.relative_to(self.steering).as_posix()
                 for path in steering.rglob("*") if path.is_file()} if steering.is_dir() else set()
        for name in (SIDECAR_CLAUDE_MD, check.image):
            if name and (self.steering / name).is_file():
                names.add(posixpath.normpath(name.replace("\\", "/")))
        return sorted(names)

    def keys_of(self, wanted, proofs):
        if proofs.path is None:
            return [None] * len(wanted)
        digests = {}
        # A failed Check maker proved nothing, so it has no key a Proof could hold.
        return [None if check.failed else self.key_of(check, digests) for check in wanted]

    # Fresh mode still reads the keys, because a red check's Proof on these inputs is the stale one.
    def proved(self, wanted, proofs):
        keys = self.keys_of(wanted, proofs)
        if self.fresh:
            return keys, [None] * len(wanted)
        found = [proofs.of(key) if key else None for key in keys]
        kept = self.kept_reds or {}
        return keys, [KeptRed(kept[key]) if held is None and key in kept else held
                      for key, held in zip(keys, found)]

    def keep_reds(self, keys, reds):
        if self.kept_reds is None:
            return
        for index, said in reds.items():
            if keys[index]:
                self.kept_reds[keys[index]] = said

    # Read as facts, never out of a runner's output, which is reworded with every version.
    def short_of(self, wanted):
        for check in wanted:
            for program in check.programs():
                if not self.runner.found(program):
                    return ("{} is not on PATH, and the Suite file names it. Install it and run "
                            "this again.\n").format(program)

        for check in wanted:
            ready = check.ready
            if ready is None or (ready.unless and (self.tree / ready.unless).exists()):
                continue
            asked = self.run_on_host(ready.command, check.folder)
            if asked.status != 0:
                return "{}\n{} said:\n{}".format(
                    ready.message.rstrip("\n"), " ".join(ready.command), asked.out + asked.err)

        imaged = [check for check in wanted if check.image]
        return self.docker_short_of(imaged[0]) if imaged else ""

    # Every check, and no Proof: a Proof says the work once passed, and not that this machine is ready now.
    def readiness(self):
        wanted, _ = self.read()
        return self.short_of(wanted)

    def docker_short_of(self, check):
        asked = self.runner.run(["docker", "info"], self.tree.as_posix())
        if asked.status == 0:
            return ""
        return ("Docker does not answer, and {} runs in the image {}. Start Docker and run this "
                "again.\ndocker info said:\n{}").format(
            " ".join(check.command), check.image, asked.out + asked.err)

    def run(self, heard=None):
        try:
            wanted, runs = self.read()
        # A suite that ran nothing cannot pass, so a file that names nothing is never green.
        except Unreadable as fault:
            return Outcome(False, unreadable(fault), ready=False)

        reach = None
        if self.base is not None and full_run_of(self.parsed()) == "touched":
            short = self.base_unreadable()
            if short:
                return Outcome(False, short, ready=False)
            every = len(wanted)
            wanted = [check for check in wanted if self.touches(check)]
            reach = dict(touched=tuple(" ".join(check.command) for check in wanted), checks=every)
            if not wanted:
                return Outcome(True, "", **reach)
        outcome = self.run_wanted(wanted, runs, heard)
        return outcome._replace(**reach) if reach else outcome

    def run_wanted(self, wanted, runs, heard):
        proofs = self.proofs()
        keys, found = self.proved(wanted, proofs)
        short = self.short_of([check for check, proof in zip(wanted, found) if proof is None])
        if short:
            return Outcome(False, short, ready=False)

        said_red = {}
        reds = {}
        built = {}
        for at in range(1, runs + 1):
            # A check that went green in the run before is proved now, so only red runs again.
            # Fresh mode keeps no Proof, so it carries the earlier pass itself.
            if at > 1 and not self.fresh:
                keys, found = self.proved(wanted, proofs)
            ran_any = None in found
            self.prebuild([check for check, held in zip(wanted, found) if held is None], built)
            outcome, found, reds = self.run_checks(wanted, proofs, keys, found, set(reds), built)
            said_red.update(reds)
            if heard is not None:
                heard(outcome, at)
            # A run that ran nothing would only report the same kept reds again.
            if outcome.passed or not ran_any:
                break
        self.keep_reds(keys, reds)
        flakes = tuple(Flake(" ".join(wanted[index].command), said)
                       for index, said in sorted(said_red.items()) if found[index] is not None)
        return outcome._replace(flakes=flakes)

    def prebuild(self, running, built):
        for check in running:
            prebuild = check.prebuild
            if prebuild is not None and prebuild.name not in built:
                built[prebuild.name] = self.run_on_host(prebuild.command, prebuild.folder)

    # A red check lets the others finish, so the one fix circuit reads every failure, not the first.
    # A Proof is a real pass on the same inputs, so a Suite whose every check is proved passes.
    def run_checks(self, wanted, proofs, keys, found, red_before, built):
        with ThreadPoolExecutor(max_workers=len(wanted)) as pool:
            running = [pool.submit(self.run_check, check, index in red_before, built)
                       if held is None else None
                       for index, (check, held) in enumerate(zip(wanted, found))]
            ran = [each.result() if each else None for each in running]
        each_said = tuple(
            CheckSaid(" ".join(check.command), said_by(check, held, each),
                      each.status != 0 if each else isinstance(held, KeptRed))
            for check, held, each in zip(wanted, found, ran))
        if self.fresh:
            went_red = [(check, key) for check, key, each in zip(wanted, keys, each_said) if each.red]
            proofs.forget({check.named() for check, _ in went_red},
                          {key for _, key in went_red if key})
        else:
            made = self.now().strftime("%Y-%m-%d %H:%M UTC")
            for check, key, each in zip(wanted, keys, ran):
                if key and each and each.status == 0:
                    proofs.keep(key, made, check.named())
        passed = [(None if isinstance(held, KeptRed) else held) if each is None
                  else each if each.status == 0 else None
                  for held, each in zip(found, ran)]
        reds = {index: each.out + each.err for index, each in enumerate(ran)
                if each and each.status != 0}
        outcome = Outcome(not any(each.red for each in each_said),
                          "".join(each.said for each in each_said), each_said=each_said)
        return outcome, passed, reds

    # The Suite reads no output, so the team's Rerun finds what went red itself, such as in a results file.
    def run_check(self, check, red_before=False, built=None):
        if check.failed is not None:
            return check.failed
        failed = (built or {}).get(check.prebuild.name) if check.prebuild else None
        if failed is not None and failed.status != 0:
            return Ran(failed.status, prebuild_failed(check, failed), "")
        with check.cap or nullcontext():
            if check.image is None:
                command = check.rerun if red_before and check.rerun else check.command
                return self.run_on_host(command, check.folder)
            return self.run_in_image(check)

    def run_in_image(self, check):
        return self.contained([check], check.command, self.in_image(check.folder))[1]

    def in_image(self, folder):
        return posixpath.normpath(posixpath.join(
            REPO_IN_IMAGE, folder.relative_to(self.tree).as_posix()))

    # A Trial takes its image from the Suite file, so it never runs tests where no check runs them.
    def trial(self, image, command, here):
        try:
            wanted, _ = self.read()
        except Unreadable as fault:
            raise refusal(unreadable(fault).rstrip("\n"))
        named = [check for check in wanted if check.image and same_path(check.image, image)]
        if not named:
            raise refusal("no check in the Suite file {} names the image {}, so a Trial cannot "
                          "run in it.".format(SUITE_FILE, image))
        try:
            workdir = self.in_image(self.tree / Path(here).resolve().relative_to(self.tree.resolve()))
        except ValueError:
            raise refusal("{} is outside the repo {}, so a Trial has no folder in the image to "
                          "run from.".format(Path(here).as_posix(), self.tree.as_posix()))
        short = self.docker_short_of(named[0])
        if short:
            raise refusal(short.rstrip("\n"))
        failed, ran = self.contained(named, command, workdir)
        if failed:
            raise refusal("the Trial could not {} for the image {}, so the command never ran.\n"
                          "docker said:\n{}".format(failed, image, ran.out + ran.err).rstrip("\n"))
        return ran

    def build(self, dockerfile):
        return self.runner.run(["docker", "build", "--quiet", "--file", dockerfile.as_posix(),
                                dockerfile.parent.as_posix()], self.tree.as_posix())

    # Every check here names one image, and a file any of them reads is copied, so none misses it.
    def contained(self, checks, command, workdir):
        tree = self.tree.as_posix()
        built = self.build(self.steering / checks[0].image)
        if built.status != 0:
            return "build the image", built
        # The copy is the Proof's inputs and no more, so what was proved is what was tested.
        names = set()
        for check in checks:
            listed = self.listed_inputs(check)
            if listed.status != 0:
                return "list the files to copy", listed
            names.update(name for name in listed.out.split("\0") if name)

        with tempfile.TemporaryDirectory() as stage:
            # A tracked file the worktree deleted is still listed, and the check must not see it.
            for name in names:
                if (self.tree / name).is_file():
                    (Path(stage) / name).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(self.tree / name, Path(stage) / name)
            created = self.runner.run(["docker", "create", "--workdir", workdir,
                                       built.out.split()[-1], *command], tree)
            if created.status != 0:
                return "create the container", created
            container = created.out.split()[-1]
            try:
                # Run from the copy itself, because docker reads a drive letter's colon as a container.
                copied = self.runner.run(["docker", "cp", "./.", container + ":" + REPO_IN_IMAGE], stage)
                if copied.status != 0:
                    return "copy the files into the container", copied
                return "", self.runner.run(["docker", "start", "--attach", container], tree)
            finally:
                self.runner.run(["docker", "rm", "--force", container], tree)


def touched_said(outcome, base):
    if not outcome.touched:
        return "0 of {} checks are touched after the base commit {}, so none ran\n".format(
            outcome.checks, base)
    return "{} of {} checks are touched after the base commit {}, and these ran:\n{}".format(
        len(outcome.touched), outcome.checks, base,
        "".join("  {}\n".format(name) for name in outcome.touched))


def printed(out):
    def heard(outcome, at):
        out.write("--- suite run {}\n{}".format(at, outcome.said))
        out.flush()
    return heard


# The driver reads the Proofs this keeps, so its Suite step never repeats a Session's own run.
def main(argv, runner, out, err):
    try:
        trying = argv[:1] == ["--image"]
        based = len(argv) == 3 and argv[:2] == ["--fresh", "--base"] and bool(argv[2])
        if not trying and not based and argv not in ([], ["--fresh"]):
            raise misuse(USAGE)
        if trying and (len(argv) < 4 or argv[1] == "--" or argv[2] != "--"):
            raise misuse(USAGE)
        found = runner.run(["git", "rev-parse", "--show-toplevel"])
        if found.status != 0:
            raise refusal("{} is not in a git repository, so it has no Suite file.".format(
                Path.cwd().as_posix()))
        if trying:
            ran = Suite(runner, found.out.strip()).trial(argv[1], argv[3:], Path.cwd())
            out.write(ran.out)
            err.write(ran.err)
            return ran.status
        outcome = Suite(runner, found.out.strip(), fresh=argv[:1] == ["--fresh"],
                        base=argv[2] if based else None).run(printed(out))
        if not outcome.ready:
            raise refusal(outcome.said.rstrip("\n"))
        for flake in outcome.flakes:
            out.write("FLAKE {} went red and then passed. What it said when red is above.\n".format(
                flake.check))
        if outcome.touched is not None:
            out.write(touched_said(outcome, argv[2]))
        if not outcome.passed:
            raise refusal("the Suite went red. What each check said is above.")
        out.write("ok    the Suite passed\n")
        return 0
    except Stop as stop:
        err.write(stop.said)
        return stop.status


if __name__ == "__main__":
    speaking_any_character(sys.stdout)
    speaking_any_character(sys.stderr)
    sys.exit(main(sys.argv[1:], Subprocess(), sys.stdout, sys.stderr))
