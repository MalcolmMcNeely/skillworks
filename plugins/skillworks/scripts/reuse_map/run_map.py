from output.how_many import how_many
from reuse_map.bad_rows import check_reuse_map
from reuse_map.changed_rows import rows_changed_between
from reuse_map.reuse_map import AREAS_FOLDER, INDEX_FILE
from reuse_map.waiting import Waiting, said_of_waiting
from reuse_map.write_changes import write_ready_changes
from sidecar.sidecar_git import has_remote, holds_uncommitted
from steering.steering_file import sidecar_steering
from stop import Stop

UPDATE_REUSE_MAP = "/skillworks:update-reuse-map"


def said_as_list(heading, lines):
    return "LIST  " + heading + "".join("\n      " + said for said in lines)


class RunMap:
    def __init__(self, runner, wait, clock):
        self.runner = runner
        self.wait = wait
        self.clock = clock
        self.top = None
        self.sidecar = None
        self.written = []
        # None until the run has read it, so a run that stopped before then says nothing of the map.
        self.checked = None

    @property
    def bad_rows(self):
        return self.checked.bad if self.checked else []

    # Written before the rows are checked, so the check and the Cut both see the map as the merged code left it.
    def bring_up_to_date(self, top, target):
        self.top = top
        self.sidecar = sidecar_steering(top)
        ready = write_ready_changes(self.runner, top.as_posix(), self.wait, self.clock)
        self.written += ready.rows
        self.checked = check_reuse_map(self.runner, top, target)
        warnings = ["WARN  " + said for said in ready.warnings]
        if self.checked.fault:
            warnings.append("WARN  the paths of the Reuse map were not checked, because git would not list "
                            "origin/{}: {}".format(target, self.checked.fault))
        return warnings

    # Counted back from what landed, because a rebase puts other people's rows between the old base and it.
    def note_landed(self, ticket, worktree, commit_count):
        if self.sidecar is not None:
            return
        self.written += ["{} {}".format(ticket, said) for said in rows_changed_between(
            self.runner, worktree, "HEAD~" + commit_count, "HEAD")]

    def lines_at_the_end(self):
        if self.checked is None:
            return []
        return (self.written_said() + self.waiting_said() + self.push_said() + self.bad_rows_said()
                + self.not_filled_said())

    def written_said(self):
        if not self.written:
            return []
        return [said_as_list("this run wrote {} to the Reuse map".format(
            how_many(len(self.written), "change", "changes")), self.written)]

    # Every spec's and not this run's alone, since a change can wait long after the run that left it.
    def waiting_said(self):
        if self.sidecar is None:
            return []
        # Read as the run ends, so a list that cannot be read must not take the place of why it ended.
        try:
            waiting = Waiting(self.runner, self.top, self.clock).entries()
        except (OSError, ValueError, Stop) as failed:
            return ["WARN  the changes waiting for the Reuse map could not be read, {}: {}".format(
                type(failed).__name__, str(failed).strip())]
        if not waiting:
            return []
        return [said_as_list("{} to the Reuse map {} branch to merge".format(
            how_many(len(waiting), "change", "changes"),
            "waits for its" if len(waiting) == 1 else "wait for their"), map(said_of_waiting, waiting))]

    # No script commits or pushes the map, so a teammate gets a row only once a person does.
    def push_said(self):
        if (self.sidecar is None or not has_remote(self.runner, self.sidecar)
                or not holds_uncommitted(self.runner, self.sidecar, INDEX_FILE, AREAS_FOLDER)):
            return []
        return ["LIST  the Reuse map holds changes nobody has committed. Check them, then commit and push "
                "them in {}".format(self.sidecar.as_posix())]

    def bad_rows_said(self):
        bad = self.bad_rows
        if not bad:
            return []
        return [said_as_list("the Reuse map has {}. Run {} to mend {}".format(
            how_many(len(bad), "bad row", "bad rows"), UPDATE_REUSE_MAP, "it" if len(bad) == 1 else "them"), bad)]

    def not_filled_said(self):
        if self.checked.filled:
            return []
        return ["LIST  the Reuse map is not filled, so nobody has searched the code for Reusables yet. "
                "Run {} to fill it".format(UPDATE_REUSE_MAP)]
