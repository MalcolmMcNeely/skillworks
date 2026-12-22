# Land one finished ticket on its Target branch.
#
#   land-ticket <worktree> <ticket-number> [session-id] [--spec <spec-number>]
#   land-ticket --plan
#
# In PR mode a landing run by hand names its spec, which names the Target branch.
#
# Exits 0 once the ticket's commit is on the remote's Target branch. Exits non-zero with
# the reason on stderr, having pushed nothing.
#
# `--plan` prints the steps and their checks, tab separated, and does none of them.
#
# Another loop lands its own work while a ticket is built, so a moved base is
# rebased onto, and the suite is asked again before the push.
#
# The session that built the ticket wrote one side of any conflict, so it is the
# one asked to resolve it.
#
# A landing that lost a race keeps the Turn, so no loop beats it while its suite runs.
#
# Env:
#   SPEC_LOOP_PERMISSION_MODE   passed to `claude -p` (default: acceptEdits)
#
# A script of its own, so the risky part can be proved against a throwaway
# repository without running a session.

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import NamedTuple

from filelock import FileLock, Timeout

from fetch_origin import ATTEMPTS as FETCH_ATTEMPTS
from fetch_origin import fetch_origin
from output.streams import speaking_any_character
from reuse_map.change_file import CHANGE_FILE, read_changes
from reuse_map.waiting import Waiting
from runner import Subprocess
from session.start import start_session
from sidecar.landed import Landed
from sidecar.locator import main_checkout_of
from steering.steering_file import sidecar_steering
from steering.target_branch import in_pr_mode, target_branch_for, tracker_for
from stop import Stop, is_a_number, misuse, refusal
from suite import Suite
from tracker.reading import listed

USAGE = (
    "usage: land-ticket <worktree> <ticket-number> [session-id] [--spec <spec-number>]\n"
    "       land-ticket --plan\n"
)

SPEC_FLAG = "--spec"

# Another loop pushing is expected, so a lost race is tried again with no cap.
LOST_RACE = ("(fetch first)", "(non-fast-forward)")

# These stay in the order the steps happen, or the plan lies about the run.
PLAN = (
    ("verify",
     "the worktree, its tree and the trailer on its commit",
     "is-a-worktree tree-clean ticket-named"),
    ("fetch",
     "git fetch origin (up to {} attempts)".format(FETCH_ATTEMPTS),
     "origin-has-target something-to-land"),
    ("rebase",
     "git rebase origin/<target>, when the base has moved",
     "commits-kept files-kept"),
    ("resolve",
     "the build session, when the rebase conflicts",
     "session-named no-refusal none-left-conflicting no-marker-staged rebase-carried-on"),
    ("suite",
     "the whole suite, when the base has moved",
     "suite-can-run suite-green"),
    ("push",
     "git push origin HEAD:<target>, again after each lost race",
     "pushed"),
    ("tell",
     "gh issue comment naming the commits that reached <target>, when the rebase replaced them",
     "commented"),
)

# A refusal is what the session declares, whatever it went on to leave in the index.
REFUSAL = re.compile(r"^[ \t]*REFUSED[ \t]*([0-9]+)", re.MULTILINE)

# A blob committed with CRLF ends its marker line in a carriage return.
MARKER = r"^(<<<<<<< |=======[[:space:]]*$|>>>>>>> )"


# No size limit is imposed, so this measure is what lets one be set from real numbers.
class Conflict(NamedTuple):
    files: int
    hunks: int
    lines: int

    def size(self):
        return "files={} hunks={} lines={}".format(self.files, self.hunks, self.lines)


# The shared git folder, so every worktree of one clone meets the same Turn for one branch.
class Turn:
    def __init__(self, folder, target, holder):
        # A digest, because a branch name may hold a slash, and Windows folds the case of a name.
        named = "skillworks-turn-" + hashlib.sha256(target.encode("utf-8")).hexdigest()
        self.lock = FileLock(Path(folder) / named)
        self.holder_path = Path(folder) / (named + "-holder")
        self.holder = holder

    @staticmethod
    def of(runner, worktree, target, holder):
        said = runner.run(["git", "-C", worktree, "rev-parse", "--path-format=absolute",
                           "--git-common-dir"])
        return Turn(said.out.strip(), target, holder)

    def take(self, waiting):
        try:
            self.lock.acquire(blocking=False)
        except Timeout:
            waiting(self.held_by())
            self.lock.acquire()
        self.holder_path.write_text(self.holder, encoding="utf-8")

    def held_by(self):
        try:
            return self.holder_path.read_text(encoding="utf-8").strip()
        except OSError:
            return ""

    def let_go(self):
        self.lock.release()


# The result as JSON carries the Denials, and only its text is what the session said.
def result_text(out):
    try:
        held = json.loads(out)
    except ValueError:
        return out
    return str(held.get("result", "")) if isinstance(held, dict) else out


class Landing:
    def __init__(self, runner, worktree, ticket, session, out, err, wait, permission_mode,
                 target=None, spec=None, tracker=None, flaked=None, resolved=None):
        self.runner = runner
        self.flaked = flaked or self.note_flake
        self.resolved = resolved or (lambda ran, failed: None)
        self.tracker = tracker
        self.spec = spec
        self.worktree = Path(worktree).as_posix()
        self.ticket = ticket
        self.session = session
        self.out = out
        self.err = err
        self.wait = wait
        self.permission_mode = permission_mode
        # None when no conflict is in hand, so a stop can tell whether it has one to record.
        self.conflict = None
        self.target = target
        # Set under Sidecar Steering alone, where it stands in for the trailer.
        self.landed = None
        self.sidecar_steering = None

    @property
    def upstream(self):
        return "origin/" + self.target

    # A landing run by hand reads its Tracker in verify, so a stop before then has none to ask.
    @property
    def named(self):
        return self.tracker.named(self.ticket) if self.tracker else "ticket " + self.ticket

    def say(self, said):
        self.out.write("ok    " + said + "\n")

    # A stop with a conflict in hand is the driver's, because a refusal records itself first.
    def die(self, said):
        if self.conflict is not None:
            self.conflict_ended("caught")
        return refusal(said)

    def conflict_ended(self, outcome):
        self.out.write("note  conflict {} {} outcome={}\n".format(
            self.named, self.conflict.size(), outcome))
        self.conflict = None

    def git(self, *args, env=None):
        return self.runner.run(["git", "-C", self.worktree] + [str(a) for a in args], env=env)

    def read(self, said, *args):
        ran = self.git(*args)
        if ran.status != 0:
            raise self.die("{} {}. Nothing was pushed.".format(self.named, said))
        return ran.out

    def measure(self, conflicted):
        files = 0
        hunks = 0
        counted = 0
        for name in conflicted:
            files += 1
            # A modify/delete conflict leaves a file with no marker in it, and so does a binary one.
            path = Path(self.worktree) / name
            if not path.is_file():
                continue
            with path.open(encoding="utf-8", errors="replace", newline="") as file:
                text = file.read()
            in_hunk = False
            # The base section is not a side, so the count is the same in any conflict style.
            side = False
            for line in text.split("\n"):
                line = line.rstrip("\r")
                if line.startswith("<<<<<<< "):
                    in_hunk = True
                    side = True
                    hunks += 1
                elif not in_hunk:
                    continue
                elif line.startswith("|||||||"):
                    side = False
                elif line == "=======":
                    side = True
                elif line.startswith(">>>>>>> "):
                    in_hunk = False
                elif side:
                    counted += 1
        return Conflict(files, hunks, counted)

    def unmerged(self):
        return listed(self.git("diff", "--name-only", "--diff-filter=U").out)

    # The suite says a great deal, and only a failure is worth reading.
    def run_suite(self):
        outcome = Suite(self.runner, self.worktree).run()
        # A suite that never started says nothing about the ticket, so it is named apart.
        if not outcome.ready:
            raise self.die(
                "{} could not be proved on the new base, because the suite could not start. "
                "Nothing was pushed. The reason was: {}".format(self.named, outcome.said))
        for flake in outcome.flakes:
            self.flaked(flake)
        if not outcome.passed:
            raise self.die(
                "{} passed on its own and then failed the suite on the new base. Nothing was "
                "pushed. The suite said:\n{}".format(self.named, outcome.said))

    def note_flake(self, flake):
        self.out.write("note  {} met a Flake on the new base: {} went red and then passed\n".format(
            self.named, flake.check))

    # Read from the message, so a commit reaches its ticket with no tracker call.
    def trailer_of(self, commit):
        said = self.git("log", "-1", commit, "--format=%(trailers:key=Ticket,valueonly)").out
        return "".join(c for c in said.split("\n")[0] if not c.isspace())

    # A worktree is cut from its Target branch, so the fork point is where its own commits begin.
    def ticket_commits(self):
        # A checkout with no such ref is one the fetch step turns down by name a moment later.
        base = self.git("merge-base", "HEAD", self.upstream)
        if base.status != 0:
            return listed(self.git("rev-parse", "--short", "HEAD").out)
        return listed(self.read("has commits git would not list against its base",
                                "log", "--reverse", "--format=%h", base.out.strip() + "..HEAD"))

    # A tracker that will not answer says so, so the session is not left guessing.
    def closing_note(self, trailer):
        body = self.tracker.closing_note(trailer)
        if body is None:
            return ("(The tracker would not answer for {}, so its Closing note is "
                    "missing.)".format(trailer))
        return body if body else "({} was closed with no comment.)".format(trailer)

    # The session may only refuse for want of a ticket once it has had them all.
    def other_side(self, base):
        commits = self.git("log", "--reverse", "--format=%H %h %s", base + ".." + self.upstream)
        if commits.status != 0:
            return None
        landed = self.listed_on_target()
        said = ""
        for line in listed(commits.out):
            full, _, line = line.partition(" ")
            sha, _, subject = line.partition(" ")
            ticket = landed.get(full, "") if self.landed is not None else self.trailer_of(sha)
            if not ticket:
                said += ("### {} {}\n\nThis commit names no ticket. Read it with: "
                         "git show {}\n\n").format(sha, subject, sha)
                continue
            said += "### {} {}, from ticket {}\n\nHow {} was closed:\n\n{}\n\n".format(
                sha, subject, ticket, ticket, self.closing_note(ticket))
        return said

    def resolve_prompt(self, base, conflicted):
        rest = self.other_side(base)
        if rest is None:
            return None
        return (
            "/skillworks:resolve-conflict\n\n"
            "Ticket {t} was rebased onto the newest {u} and stopped on a conflict.\n"
            "Its worktree is {w}, and the rebase is open in it.\n\n"
            "## The conflicting files\n\n{f}\n\n"
            "## The other side\n\nThese landed on {b} while {t} was being built.\n\n{r}"
        ).format(t=self.named, u=self.upstream, b=self.target, w=self.worktree,
                 f="\n".join(conflicted), r=rest)

    def resolve_call(self, prompt):
        return start_session(
            self.runner, self.worktree, prompt, self.session, resumed=True,
            permission_mode=self.permission_mode, trailer=self.tracker.commit_ticket(self.ticket),
            sidecar_steering=self.sidecar_steering)

    def resolve_conflict(self, base, refused):
        conflicted = self.unmerged()
        if not conflicted:
            raise self.die(
                "{t} stopped its rebase in {w} with no conflicting file in it, so there is "
                "nothing to resolve. Nothing was pushed.\ngit said:\n{g}".format(
                    t=self.named, w=self.worktree, g=refused))

        # Measured before the session is asked, so a conflict that goes nowhere is still counted.
        self.conflict = self.measure(conflicted)

        if not self.session:
            raise self.die(
                "{t} conflicts with what landed on {b} while it was being built, and no session "
                "was named to resolve it. The rebase is still open in {w}, and nothing was pushed. "
                "Put it back with: git -C {w} rebase --abort\ngit said:\n{g}".format(
                    t=self.named, b=self.target, w=self.worktree, g=refused))

        self.say("{} conflicts with the other side. Session {} wrote its side, so it resolves it."
                 .format(self.named, self.session))

        prompt = self.resolve_prompt(base, conflicted)
        if prompt is None:
            raise self.die("{} could not gather the other side to hand over. Nothing was pushed."
                           .format(self.named))

        ran = self.resolve_call(prompt)
        failed, stopped = None, None
        # Handed over before the stop is raised, so a caller keeps a result that stopped the landing.
        try:
            failed, stopped = self.judge_resolution(ran, conflicted)
        finally:
            self.resolved(ran, failed)
        if stopped is not None:
            raise stopped
        self.say("{} resolved its conflict in session {}".format(self.named, self.session))

    # Handed back and not raised, so the check that failed is named beside its stop.
    def judge_resolution(self, ran, conflicted):
        said = (result_text(ran.out) + ran.err).rstrip("\n")
        if ran.status != 0:
            return None, self.die(
                "{t} handed its conflict to session {s}, which exited non-zero. The rebase is "
                "still open in {w}, and nothing was pushed. It said:\n{m}".format(
                    t=self.named, s=self.session, w=self.worktree, m=said))

        rule = REFUSAL.search(said)
        if rule:
            self.conflict_ended("refused")
            return ["no-refusal"], self.die(
                "{t} came back from session {s}, which refused under rule {r}. The rebase is "
                "still open in {w}, and nothing was pushed. The session said:\n{m}".format(
                    t=self.named, s=self.session, r=rule.group(1), w=self.worktree, m=said))

        # Leaving the conflict standing is a refusal too, and one that named no rule may be broken.
        left = self.unmerged()
        if left:
            self.conflict_ended("refused")
            return ["none-left-conflicting"], self.die(
                "{t} came back from session {s}, which named no rule, with these files still "
                "conflicting:\n{l}\nThe rebase is still open in {w}, and nothing was pushed. The "
                "session said:\n{m}".format(
                    t=self.named, s=self.session, l="\n".join(left), w=self.worktree, m=said))

        # A commit is made of the index, so the index is what is read here.
        for name in conflicted:
            # A hunk can be settled by removing the file, and then there is nothing to read.
            if self.git("cat-file", "-e", ":" + name).status != 0:
                continue
            if self.git("grep", "--cached", "-q", "-E", MARKER, "--", name).status == 0:
                return ["no-marker-staged"], self.die(
                    "{t} staged {f} with a conflict marker still in it, so the resolution is "
                    "half finished. The rebase is still open in {w}, and nothing was pushed. The "
                    "session said:\n{m}".format(t=self.named, f=name, w=self.worktree, m=said))

        carried = self.git("rebase", "--continue", env={"GIT_EDITOR": "true"})
        if carried.status != 0:
            # One call resolves one commit, so a ticket whose next commit conflicts stops here.
            later = self.unmerged()
            if later:
                # The run stopped before anything could say the first resolution was any good.
                self.conflict_ended("caught")
                self.conflict = self.measure(later)
                return ["rebase-carried-on"], self.die(
                    "{t} resolved its first conflict and a later commit of its own conflicted as "
                    "well. Only the first is handed over, so the rebase is still open in {w}, and "
                    "nothing was pushed. Put it back with: git -C {w} rebase --abort".format(
                        t=self.named, w=self.worktree))
            return ["rebase-carried-on"], self.die(
                "{t} resolved its conflicting files and the rebase would not carry on. The "
                "rebase is still open in {w}, and nothing was pushed. git said:\n{g}".format(
                    t=self.named, w=self.worktree, g=(carried.out + carried.err).rstrip("\n")))
        return [], None

    # A rebase that quietly dropped the work would otherwise push an empty success.
    def survived(self, mine, before, last_commit):
        landed = self.read("has commits git would not count against the new base",
                           "rev-list", "--count", self.upstream + "..HEAD").strip()
        # Git leaves out a commit whose whole change the new base holds, so a fall alone does not prove a loss.
        fell = int(landed) < int(mine)

        # A resolution that takes the other side wholesale keeps the commit and loses the file.
        here = listed(self.read("has files git would not list against the new base",
                                "diff", "--name-only", self.upstream, "HEAD"))
        lost = [name for name in before if name not in here]
        # The other side may have made the same change, so only a replay can tell a loss from it.
        if lost or fell:
            changes = self.replay_changes(last_commit)
            lost = [name for name in lost if name in changes]
        # A placement rule can make a resolution move a file, so a move is followed, not lost.
        if lost:
            moved = self.renames(last_commit)
            for name in lost:
                if name in moved:
                    self.out.write("note  {} moved {} to {}\n".format(self.named, name, moved[name]))
            lost = [name for name in lost if name not in moved]
        if lost:
            # A reset would throw away the resolution and get back nothing, so the hint only reads.
            now = self.git("rev-parse", "--short", "HEAD").out.strip()
            then = self.git("rev-parse", "--short", last_commit).out.strip()
            raise self.die(
                "{t} held its change in these files before the rebase, and holds none of it in "
                "them on the new base:{f}\nThe rebase dropped work, and nothing was pushed.\n"
                "The worktree holds {n} now, and that commit is still in the worktree.\n"
                "The ticket before the rebase is {b}.\nSee what was dropped with: "
                "git -C {w} diff {n} {b} -- {l}".format(
                    t=self.named, f="".join("\n  " + name for name in lost), n=now, b=then,
                    w=self.worktree, l=" ".join(lost)))
        # What remains is less than the ticket built, so a person decides whether that is the ticket.
        if fell:
            raise self.die(
                "{t} had {m} commit(s) before the rebase and has {l} on the new base. The new base "
                "already holds the change of each commit that is gone, so nothing was lost. "
                "Nothing was pushed, and the commits that remain did not Land. A person decides "
                "what happens to {t}.".format(t=self.named, m=mine, l=landed))

    # Only options git 2.38 knows, because the image the script tests run in holds git 2.39.
    def replay_changes(self, last_commit):
        said = self.git("merge-tree", "--write-tree", "--name-only", self.upstream, last_commit)
        lines = said.out.split("\n")
        tree = lines[0].strip()
        if said.status not in (0, 1) or not tree:
            raise self.die(
                "{t} could not tell lost work from work the new base already holds, because git "
                "would not replay the ticket on the new base. That needs git 2.38 or later. "
                "Nothing was pushed. git said:\n{g}".format(
                    t=self.named, g=(said.out + said.err).rstrip("\n")))
        conflicted = []
        if said.status == 1:
            for line in lines[1:]:
                if not line:
                    break
                conflicted.append(line)
        differs = listed(self.read("has files git would not list against the replay",
                                   "diff", "--name-only", self.upstream, tree))
        return set(differs) | set(conflicted)

    def renames(self, last_commit):
        said = self.read("has files git would not pair against the ticket before the rebase",
                         "diff", "-M", "--name-status", "-z", "--diff-filter=R", last_commit, "HEAD")
        fields = said.split("\0")
        return {fields[i + 1]: fields[i + 2] for i in range(0, len(fields) - 2, 3)}

    def rebase_onto_target(self, base):
        mine = self.read("has commits git would not count against its base",
                         "rev-list", "--count", base + "..HEAD").strip()
        mine_files = listed(self.read("has files git would not list against its base",
                                      "diff", "--name-only", base, "HEAD"))
        last_commit = self.read("has no commit git would name", "rev-parse", "HEAD").strip()

        said = self.git("rebase", self.upstream)
        if said.status != 0:
            self.resolve_conflict(base, (said.out + said.err).rstrip("\n"))

        self.survived(mine, mine_files, last_commit)

        commit = self.git("rev-parse", "--short", "HEAD").out.strip()
        self.say("{} rebased onto {} as {}".format(
            self.named, self.git("rev-parse", "--short", self.upstream).out.strip(), commit))

        # A merge that resolves with no conflict can still break the program.
        self.run_suite()
        self.say("{} passed the suite on the new base".format(self.named))

        # Every check the resolution had to pass is behind it, so the outcome is settled.
        if self.conflict is not None:
            self.conflict_ended("resolved")
        return commit

    def verify(self):
        if self.git("rev-parse", "--git-dir").status != 0:
            raise self.die(self.worktree + " is not a git worktree. Nothing was pushed.")

        # The worktree script read the main checkout's settings, so a landing handed none reads the same ones.
        # The Tracker is read before the push, so a landing never pushes and then finds it has none.
        top = self.main_checkout()
        self.sidecar_steering = sidecar_steering(top)
        if self.sidecar_steering:
            self.landed = Landed(self.runner, top)
        if not self.target or self.tracker is None:
            self.tracker = self.tracker or tracker_for(self.runner, top, self.spec)
        if not self.target:
            if self.spec is None and in_pr_mode(top):
                raise self.die(
                    "{t} cannot be landed, because in PR mode each spec names its own Target "
                    "branch and no spec was given. Nothing was pushed. Name the spec with: "
                    "land-ticket {w} {n} [session-id] --spec <spec-number>".format(
                        t=self.named, n=self.ticket, w=self.worktree))
            self.target = target_branch_for(self.runner, top, self.spec, self.tracker)

        # A commit does not carry unfinished work, so pushing would leave it behind.
        if self.git("status", "--porcelain").out.strip():
            raise self.die("{} has uncommitted changes in {}. Nothing was pushed.".format(
                self.named, self.worktree))

        # Under Sidecar Steering the list traces each commit back once it Lands, so no trailer is needed.
        if self.landed is not None:
            return
        # A commit with no trailer can never be traced back, and a ticket can make more than one.
        mine = self.tracker.commit_ticket(self.ticket)
        for sha in self.ticket_commits():
            named = self.trailer_of(sha)
            if not named:
                raise self.die(
                    "commit {} carries no 'Ticket: {}' trailer, so it could never be traced "
                    "back. Nothing was pushed.".format(sha, mine))
            if named != mine:
                raise self.die("commit {} names ticket {}, and this is {}. Nothing was pushed."
                               .format(sha, named, mine))

    def main_checkout(self):
        return main_checkout_of(self.runner, self.worktree).as_posix()

    # A waiter names the holder, so a hung suite can be found and its loop killed.
    def holder(self):
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD").out.strip()
        spec = re.match(r"spec-loop/([0-9]+)/", branch)
        mine = "ticket " + self.named
        return "spec {} {}".format(self.tracker.spec_named(spec.group(1)), mine) if spec else mine

    def take(self, turn):
        def waiting(holder):
            self.out.write("note  {} waits for the Turn, which {} holds\n".format(
                self.named, holder or "another landing"))
            self.out.flush()
        turn.take(waiting)

    def land(self):
        self.verify()
        turn = Turn.of(self.runner, self.worktree, self.target, self.holder())
        try:
            self.land_on(turn)
        finally:
            turn.let_go()

    # Read just after a fetch, so a branch rewritten under the list stops the landing before it moves anything.
    def listed_on_target(self):
        if self.landed is None:
            return {}
        try:
            return self.landed.on(self.target, self.worktree)
        except Stop as stop:
            raise self.die(stop.said.removeprefix("FAIL  ").rstrip("\n") + " Nothing was pushed.")

    # Still inside the Turn, so no other landing on the branch can write between the push and the list.
    def list_landed(self, landing):
        try:
            self.landed.add(self.target, self.tracker.commit_ticket(self.ticket), landing)
        except Stop as stop:
            raise refusal("{} landed on {}, and the Sidecar would not list its commits, so no check "
                          "will count them as {}'s. List them by hand in {}, one line each as "
                          "<branch><TAB><commit><TAB>{}:\n{}\nThe Sidecar said: {}".format(
                              self.named, self.target, self.named, self.landed.path.as_posix(),
                              self.tracker.commit_ticket(self.ticket), "\n".join(landing),
                              stop.said.strip()))
        self.say("{} listed {} in the Sidecar".format(
            self.named, "its commit" if len(landing) == 1 else "its {} commits".format(len(landing))))

    # The push is done and cannot be taken back, so a change that cannot be kept warns and stops nothing.
    def keep_map_changes(self):
        path = Path(self.worktree) / CHANGE_FILE
        if not path.is_file():
            return
        try:
            changes, faults = read_changes(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as failed:
            changes, faults = [], [str(failed)]
        for fault in faults:
            self.warn_of_a_lost_change("{} cannot be read: {}".format(CHANGE_FILE, fault))
        if not changes:
            return
        try:
            Waiting(self.runner, self.worktree).add(
                self.spec or "", self.tracker.commit_ticket(self.ticket), self.target, changes)
        except (OSError, ValueError, Stop) as failed:
            self.warn_of_a_lost_change("the Sidecar would not keep it: {}".format(
                failed.said.strip() if isinstance(failed, Stop) else failed))

    def warn_of_a_lost_change(self, why):
        self.out.write("WARN  {} landed, and a change it owes the Reuse map does not wait in the Sidecar, because "
                       "{}. Once {} is merged, run /skillworks:update-reuse-map to bring the map in step\n".format(
                           self.named, why, self.target))

    # The finishing step closed the ticket naming the commits it made, which a rebase replaces.
    def name_the_rebased(self, built):
        landed = listed(self.git("log", "--reverse", "--format=%h",
                                 "-{}".format(len(built)), "HEAD").out)
        pairs = "".join("\n- {} replaces {}".format(new, old) for old, new in zip(built, landed))
        body = ("{t} was rebased onto the newest {b} before it landed, so the commits named when "
                "it was closed are on no branch. The commits that reached {b}:\n{p}").format(
                    t=self.named, b=self.target, p=pairs)
        if not self.tracker.comment(self.ticket, body):
            # The push is done and cannot be taken back, so a lost comment is reported, not fatal.
            self.out.write("note  {} landed, and the tracker would not take the comment that "
                           "names its new commits:{}\n".format(self.named, pairs))
            return
        self.say("{} was told the commits that reached {}".format(self.named, self.target))

    def land_on(self, turn):
        commit = self.git("rev-parse", "--short", "HEAD").out.strip()
        built = self.ticket_commits()
        rebased = False

        tries = 1
        kept = False
        while True:
            if not fetch_origin(self.runner, self.worktree, self.target, self.err, self.wait):
                raise self.die("{} could not fetch {} from origin. Nothing was pushed."
                               .format(self.named, self.target))
            if self.git("rev-parse", "--verify", "--quiet", self.upstream).status != 0:
                raise self.die("origin has no {} branch. Nothing was pushed.".format(self.target))
            self.listed_on_target()

            # A ticket already on its Target branch would push nothing and call that a success.
            if not self.git("rev-list", "-1", self.upstream + "..HEAD").out.strip():
                raise self.die("{} is already on {} and has nothing left to land. Nothing was "
                               "pushed.".format(self.named, self.target))

            # An unmoved base is one the finishing step's own test run still answers for.
            base = self.git("merge-base", "HEAD", self.upstream).out.strip()
            if base != self.git("rev-parse", self.upstream).out.strip():
                commit = self.rebase_onto_target(base)
                rebased = True

            if not kept:
                self.take(turn)
            # Read before the push, because a push moves the ref the range starts from.
            landing = listed(self.git("rev-list", "--reverse", self.upstream + "..HEAD").out)
            pushed = self.git("push", "--quiet", "origin", "HEAD:" + self.target)
            if pushed.status == 0:
                self.say("{} landed on {} as {} in {} {}, holding the Turn {}".format(
                    self.named, self.target, commit, tries, "try" if tries == 1 else "tries",
                    "from fetch to push" if kept else "for its push"))
                if self.landed is not None:
                    self.list_landed(landing)
                    self.keep_map_changes()
                if rebased and self.tracker.close_names_commits:
                    self.name_the_rebased(built)
                return

            said = (pushed.out + pushed.err).rstrip("\n")
            if not any(mark in said for mark in LOST_RACE):
                raise self.die("{} could not be pushed. Nothing was pushed. git said:\n{}".format(
                    self.named, said))
            tries += 1
            if not kept:
                turn.let_go()
                self.out.write("note  {} lost a race to {}, so it takes the Turn and keeps it "
                               "until the landing ends\n".format(self.named, self.target))
                self.out.flush()
                self.take(turn)
                kept = True


def spec_named(argv):
    if SPEC_FLAG not in argv:
        return argv, None
    at = argv.index(SPEC_FLAG)
    spec = argv[at + 1] if len(argv) > at + 1 else ""
    if not is_a_number(spec):
        raise misuse(USAGE)
    return argv[:at] + argv[at + 2:], spec


def permission_mode_set():
    return os.environ.get("SPEC_LOOP_PERMISSION_MODE", "acceptEdits")


# The driver hands in the mode of its run, so the resolving Session never falls back to the default.
# It hands in the Target branch too, since in PR mode only the driver has read the spec.
# A Flake goes to the driver when it asks, so the loop keeps the red output a hand run only notes.
# The resolving Session's result goes to the driver too, which keeps every Session result.
def main(argv, runner, out, err, wait, permission_mode=None, target=None, tracker=None,
         flaked=None, resolved=None):
    if permission_mode is None:
        permission_mode = permission_mode_set()
    try:
        argv, spec = spec_named(argv)
        worktree = argv[0] if len(argv) > 0 else ""
        ticket = argv[1] if len(argv) > 1 else ""
        session = argv[2] if len(argv) > 2 else ""

        if worktree == "--plan":
            for step in PLAN:
                out.write("\t".join(step) + "\n")
            return 0
        if not worktree or not is_a_number(ticket) or len(argv) > 3:
            raise misuse(USAGE)

        Landing(runner, worktree, ticket, session, out, err, wait, permission_mode,
                target, spec, tracker, flaked, resolved).land()
        return 0
    except Stop as stop:
        err.write(stop.said)
        return stop.status


if __name__ == "__main__":
    speaking_any_character(sys.stdout)
    speaking_any_character(sys.stderr)
    sys.exit(main(sys.argv[1:], Subprocess(), sys.stdout, sys.stderr, time.sleep))
