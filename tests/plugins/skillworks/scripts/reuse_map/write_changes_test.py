# The command runs against a real origin in a temporary folder, because what git lists on a branch is what decides.

import contextlib
import io
import json

import pytest

from conftest import Ran, git, launch, sidecar_steering, write_steering
from reuse_map import write_changes

BRANCH = "feature/forms"

FORMS_FILE = "docs/skillworks/reuse/forms.md"

HEADER = "| Need | Use | Path | Trap |\n|---|---|---|---|\n"

FORM_ROW = "| Lay out a form | `Form` | `src/form.py` | It holds no state. |\n"

LAYOUT_ROW = "| Lay out a page | `Layout` | `src/layout.py` | |\n"

ADDED = {"kind": "added", "area": "Forms", "need": "Lay out a page", "use": "Layout", "path": "src/layout.py"}

MOVED = {"kind": "moved", "old-use": "Form", "old-path": "src/form.py", "use": "Sheet", "path": "src/sheet.py"}

REMOVED = {"kind": "removed", "use": "Form", "path": "src/form.py"}

SAID_OF_LAYOUT = "7/1 added `Layout` to {}, at src/layout.py".format(FORMS_FILE)


class Team:
    def __init__(self, repo, runner):
        self.repo = repo
        self.runner = runner
        (repo.work / "src").mkdir()
        repo.write_commit(repo.work, "src/form.py", "form = 1", "A form")
        git(repo.work, "push", "--quiet", "origin", "main")
        self.sidecar = sidecar_steering(repo)
        write_steering(self.sidecar)
        self.index = self.sidecar / "docs" / "skillworks" / "reuse.md"
        self.forms = self.sidecar / FORMS_FILE
        add_the_forms_area(self.index)
        write(self.forms, HEADER + FORM_ROW)
        self.list = self.sidecar / "waiting-map-changes.jsonl"

    def waits(self, *changes, ticket="7/1"):
        with self.list.open("a", encoding="utf-8", newline="\n") as held:
            for change in changes:
                held.write(json.dumps({"spec": "7", "ticket": ticket, "branch": BRANCH, "change": change}) + "\n")

    def waiting(self):
        return [json.loads(line)["change"] for line in read(self.list).splitlines()]

    def on_the_branch(self, *steps):
        git(self.repo.work, "checkout", "--quiet", "-B", BRANCH)
        for step in steps:
            step()
        git(self.repo.work, "push", "--quiet", "origin", BRANCH)
        git(self.repo.work, "checkout", "--quiet", "main")

    def adds(self, name):
        return lambda: self.repo.write_commit(self.repo.work, name, name, "Add " + name)

    def renames(self, old, new):
        def rename():
            git(self.repo.work, "mv", old, new)
            git(self.repo.work, "commit", "--quiet", "-m", "Rename " + old)
        return rename

    def removes(self, name):
        def remove():
            git(self.repo.work, "rm", "--quiet", name)
            git(self.repo.work, "commit", "--quiet", "-m", "Remove " + name)
        return remove

    # In a checkout of its own, as the team's host merges, so this clone knows nothing of it until it asks origin.
    def merged(self, *how):
        host = self.repo.other_checkout()
        git(host, "merge", "--quiet", *how, "origin/" + BRANCH)
        if "--squash" in how:
            git(host, "commit", "--quiet", "-m", "Forms")
        git(host, "push", "--quiet", "origin", "HEAD")

    def drops_the_branch(self):
        git(self.repo.work, "push", "--quiet", "origin", "--delete", BRANCH)

    def run(self, *argv, runner=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.repo.work):
            status = write_changes.main(list(argv), runner or self.runner, out, err, lambda seconds: None)
        return Ran(status, out.getvalue(), err.getvalue())


def read(path):
    return path.read_bytes().decode("utf-8")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def add_the_forms_area(index):
    ruled = "| Area | What it covers | File |\n|---|---|---|\n"
    write(index, read(index).replace(ruled, ruled + "| Forms | Laying out a form | `{}` |\n".format(FORMS_FILE)))


@pytest.fixture
def team(repo, runner):
    return Team(repo, runner)


def test_a_change_whose_branch_is_not_merged_yet_keeps_waiting(team):
    team.waits(ADDED, MOVED, REMOVED)
    team.on_the_branch(team.adds("src/layout.py"), team.renames("src/form.py", "src/sheet.py"))

    ran = team.run()

    assert (ran.status, read(team.forms), team.waiting()) == (
        0, HEADER + FORM_ROW, [ADDED, MOVED, REMOVED]), ran
    assert "wait  7/1 added `Layout` to the area Forms, at src/layout.py, waiting for " + BRANCH in ran.out


@pytest.mark.parametrize("how", [("--no-ff", "--no-edit"), ("--squash",)])
def test_an_added_row_is_written_and_stops_waiting_once_its_branch_is_merged(team, how):
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))
    team.repo.advance_origin("other")
    team.merged(*how)

    ran = team.run()

    assert (ran.status, read(team.forms), team.waiting()) == (0, HEADER + FORM_ROW + LAYOUT_ROW, []), ran
    assert ran.out == "ok    " + SAID_OF_LAYOUT + "\n"


def test_a_merged_rename_changes_its_row(team):
    team.waits(MOVED)
    team.on_the_branch(team.renames("src/form.py", "src/sheet.py"))
    team.merged("--squash")

    ran = team.run()

    assert (read(team.forms), team.waiting()) == (
        HEADER + "| Lay out a form | `Sheet` | `src/sheet.py` | It holds no state. |\n", []), ran


def test_a_merged_removal_takes_its_row_out(team):
    team.waits(REMOVED)
    team.on_the_branch(team.removes("src/form.py"))
    team.merged("--squash")

    ran = team.run()

    assert (read(team.forms), team.waiting()) == (HEADER, []), ran


def test_an_uncommitted_edit_in_the_same_file_is_kept(team):
    team.repo.make_the_sidecar_a_git_repo(team.sidecar, "note.txt", "The team's Steering")
    edited = "# Forms\n\nSam is still writing this.\n\n" + HEADER + FORM_ROW.replace("no state", "NO state") + "\nAsk Sam.\n"
    write(team.forms, edited)
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged("--squash")

    team.run()

    assert read(team.forms) == edited.replace("\nAsk Sam.\n", LAYOUT_ROW + "\nAsk Sam.\n")


def test_the_command_commits_nothing_in_the_steering_repo(team):
    team.repo.make_the_sidecar_a_git_repo(team.sidecar, "note.txt", "The team's Steering")
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged("--squash")

    team.run()

    assert (git(team.sidecar, "rev-list", "--count", "HEAD").strip(),
            git(team.sidecar, "diff", "--name-only").split()) == ("1", [FORMS_FILE])


def test_a_second_run_changes_nothing(team):
    team.waits(ADDED, REMOVED)
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged("--squash")
    team.run()
    held = (read(team.forms), read(team.index), read(team.list))

    ran = team.run()

    assert (read(team.forms), read(team.index), read(team.list)) == held, ran


def test_a_row_for_a_new_area_gets_its_file_and_the_map_still_reads_as_not_filled(team):
    team.waits({**ADDED, "area": "Pages", "covers": "Laying out a page"})
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged("--squash")

    ran = team.run()

    assert (read(team.sidecar / "docs/skillworks/reuse/pages.md"),
            "| Pages | Laying out a page | `docs/skillworks/reuse/pages.md` |\n" in read(team.index),
            "filled: false" in read(team.index)) == ("# Pages\n\n" + HEADER + LAYOUT_ROW, True, True), ran


def test_the_default_branch_is_the_one_origin_names_now(team):
    git(team.repo.work, "remote", "set-head", "origin", "main")
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))
    git(team.repo.origin, "symbolic-ref", "HEAD", "refs/heads/" + BRANCH)

    ran = team.run()

    assert (read(team.forms), team.waiting()) == (HEADER + FORM_ROW + LAYOUT_ROW, []), ran


# --- one Reusable that more than one waiting change is about -----------------

LAYOUT_MOVED = {"kind": "moved", "old-use": "Layout", "old-path": "src/layout.py", "use": "Page", "path": "src/page.py"}


def test_a_row_added_and_then_moved_before_the_merge_is_written_where_the_code_is(team):
    team.waits(ADDED)
    team.waits(LAYOUT_MOVED, ticket="7/2")
    team.on_the_branch(team.adds("src/layout.py"), team.renames("src/layout.py", "src/page.py"))
    team.merged("--squash")

    ran = team.run()

    assert (read(team.forms), team.waiting()) == (
        HEADER + FORM_ROW + "| Lay out a page | `Page` | `src/page.py` | |\n", []), ran
    assert ran.out == "ok    7/1, 7/2 added `Page` to {}, at src/page.py\n".format(FORMS_FILE)


def test_a_row_whose_later_move_is_not_merged_is_written_where_the_code_is_now(team):
    team.waits(ADDED)
    team.waits(LAYOUT_MOVED, ticket="8/1")
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged("--squash")

    ran = team.run()

    assert (read(team.forms), team.waiting()) == (HEADER + FORM_ROW + LAYOUT_ROW, [LAYOUT_MOVED]), ran


def test_a_row_added_and_then_removed_before_the_merge_is_never_written(team):
    team.waits(ADDED, {"kind": "removed", "use": "Layout", "path": "src/layout.py"})

    ran = team.run()

    assert (read(team.forms), team.waiting()) == (HEADER + FORM_ROW, []), ran


def test_a_row_moved_and_then_removed_waits_until_the_code_is_gone_from_the_default_branch(team):
    gone = {"kind": "removed", "use": "Sheet", "path": "src/sheet.py"}
    team.waits(MOVED, gone)

    ran = team.run()

    assert (read(team.forms), team.waiting()) == (HEADER + FORM_ROW, [MOVED, gone]), ran


# --- a change that cannot be written -----------------------------------------

def test_a_change_that_cannot_be_written_warns_and_waits_and_the_others_are_written(team):
    no_row = {"kind": "moved", "old-use": "Old", "old-path": "src/old.py", "use": "New", "path": "src/form.py"}
    team.waits(no_row, ADDED)
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged("--squash")

    ran = team.run()

    assert (ran.status, read(team.forms), team.waiting()) == (0, HEADER + FORM_ROW + LAYOUT_ROW, [no_row]), ran
    assert ran.err == ("WARN  7/1 changed `Old` to `New`, now at src/form.py: it could not be written to the Reuse map, "
                       "so it keeps waiting: no row of the map names `Old` at src/old.py\n")


def test_an_area_file_outside_the_sidecar_is_never_written(team):
    outside = team.repo.root / "outside.md"
    write(outside, HEADER)
    write(team.index, read(team.index).replace(FORMS_FILE, "../outside.md"))
    team.waits({**ADDED, "path": "src/form.py"})

    ran = team.run()

    assert (read(outside), len(team.waiting()), "../outside.md is outside the Sidecar" in ran.err) == (
        HEADER, 1, True), ran


def test_an_area_file_that_is_not_utf_8_is_left_as_it_is_with_a_warning(team):
    team.forms.write_bytes(b"\xff\xfe" + HEADER.encode("utf-8"))
    team.waits({**ADDED, "path": "src/form.py"})

    ran = team.run()

    assert (ran.status, team.forms.read_bytes(), len(team.waiting()), ran.err.startswith("WARN  7/1 added")) == (
        0, b"\xff\xfe" + HEADER.encode("utf-8"), 1, True), ran


def test_a_line_of_the_list_that_cannot_be_read_stays_in_the_list(team):
    write(team.list, "{not json\n")
    team.waits({**ADDED, "path": "src/form.py"})

    team.run()

    assert read(team.list) == "{not json\n"


def test_an_origin_that_cannot_be_read_warns_and_every_change_keeps_waiting(team):
    team.waits(ADDED)
    git(team.repo.work, "remote", "set-url", "origin", (team.repo.root / "gone.git").as_posix())

    ran = team.run()

    assert (ran.status, read(team.forms), team.waiting()) == (0, HEADER + FORM_ROW, [ADDED]), ran
    assert ran.err.startswith("WARN  no waiting change was written to the Reuse map, because origin could not be read")


# --- the waiting changes of a dropped branch ---------------------------------

def test_a_change_whose_branch_is_gone_and_whose_code_was_never_merged_is_cleared_when_asked(team):
    team.waits(ADDED, MOVED, REMOVED)

    ran = team.run("--clear-dropped")

    assert (ran.status, read(team.forms), team.waiting()) == (0, HEADER + FORM_ROW, []), ran
    assert ran.out == (
        "clear 7/1 added `Layout` to the area Forms, at src/layout.py, because feature/forms is gone from origin\n"
        "clear 7/1 changed `Form` to `Sheet`, now at src/sheet.py, because feature/forms is gone from origin\n"
        "clear 7/1 removed `Form`, which was at src/form.py, because feature/forms is gone from origin\n")


@pytest.mark.parametrize("how", [("--no-ff", "--no-edit"), ("--squash",)])
def test_a_change_whose_branch_was_deleted_by_its_merge_is_written_and_never_cleared(team, how):
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged(*how)
    team.drops_the_branch()

    ran = team.run("--clear-dropped")

    assert (read(team.forms), team.waiting()) == (HEADER + FORM_ROW + LAYOUT_ROW, []), ran
    assert ran.out == "ok    " + SAID_OF_LAYOUT + "\n"


def test_a_change_whose_branch_is_still_on_origin_keeps_waiting(team):
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))

    ran = team.run("--clear-dropped")

    assert (read(team.forms), team.waiting(), "clear" in ran.out) == (HEADER + FORM_ROW, [ADDED], False), ran


def test_a_branch_this_clone_still_remembers_is_dropped_once_origin_has_none(team):
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))
    git(team.repo.origin, "update-ref", "-d", "refs/heads/" + BRANCH)

    ran = team.run("--clear-dropped")

    assert team.waiting() == [], ran


def test_a_merged_change_that_cannot_be_written_is_not_cleared_when_its_branch_is_gone(team):
    no_row = {"kind": "moved", "old-use": "Old", "old-path": "src/old.py", "use": "New", "path": "src/form.py"}
    team.waits(no_row)

    ran = team.run("--clear-dropped")

    assert (team.waiting(), "it keeps waiting" in ran.err) == ([no_row], True), ran


def test_a_move_whose_branch_was_dropped_is_cleared_and_the_merged_row_before_it_is_written(team):
    team.waits(ADDED)
    team.waits(LAYOUT_MOVED, ticket="8/1")
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged("--squash")
    team.drops_the_branch()

    ran = team.run("--clear-dropped")

    assert (read(team.forms), team.waiting()) == (HEADER + FORM_ROW + LAYOUT_ROW, []), ran


@pytest.mark.parametrize("unread, why", [
    ("ls-remote --heads", "origin could not be read"),
    ("ls-remote --symref", "origin could not be read, or it names no default branch"),
    ("fetch --quiet", "origin could not be read"),
])
def test_an_origin_that_cannot_be_reached_clears_nothing_and_says_so(team, unread, why):
    team.waits(ADDED)
    team.runner.refuse(unread, "fatal: unable to access origin")

    ran = team.run("--clear-dropped")

    assert (ran.status, read(team.forms), team.waiting()) == (0, HEADER + FORM_ROW, [ADDED]), ran
    assert ran.err == ("WARN  no waiting change was written to the Reuse map and none was cleared, because "
                       "{}: fatal: unable to access origin\n").format(why)


# The command asks origin more than once, so a race is forced by acting straight after one of its git calls.
class ActsAfter:
    def __init__(self, runner, word, act):
        self.runner = runner
        self.word = word
        self.act = act

    def run(self, args, **options):
        ran = self.runner.run(args, **options)
        if self.word in args:
            self.act()
        return ran


def test_a_change_that_starts_to_wait_after_origin_was_asked_is_not_cleared(team):
    team.waits(ADDED)
    late = {**ADDED, "use": "Late", "path": "src/late.py"}

    def lands():
        team.waits(late, ticket="9/1")

    ran = team.run("--clear-dropped", runner=ActsAfter(team.runner, "--heads", lands))

    assert team.waiting() == [late], ran


def test_a_branch_merged_and_deleted_after_origin_was_asked_loses_no_row(team):
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))

    def merges_and_drops():
        team.merged("--squash")
        team.drops_the_branch()

    ran = team.run("--clear-dropped", runner=ActsAfter(team.runner, "fetch", merges_and_drops))

    assert team.waiting() == [ADDED], ran


def test_without_the_flag_a_change_whose_branch_is_gone_keeps_waiting(team):
    team.waits(ADDED)

    ran = team.run()

    assert team.waiting() == [ADDED], ran


# --- nothing to write --------------------------------------------------------

def test_with_nothing_waiting_the_command_says_so_and_reads_no_origin(team):
    git(team.repo.work, "remote", "set-url", "origin", (team.repo.root / "gone.git").as_posix())

    assert team.run() == (0, "no change was written to the Reuse map, and none waits\n", "")


def test_with_the_steering_in_the_repo_the_command_says_it_has_nothing_to_write(repo):
    write_steering(repo.work)

    ran = launch("write-map-changes", where=repo.work)

    assert (ran.status, ran.out) == (
        0, "the Steering sits in the repo, so each ticket changes the Reuse map itself and no change waits\n"), ran


def test_the_command_runs_from_the_plugins_bin_folder(team):
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged("--squash")

    ran = launch("write-map-changes", where=team.repo.work)

    assert (ran.status, ran.out) == (0, "ok    " + SAID_OF_LAYOUT + "\n"), ran


def test_an_argument_is_a_misuse(team):
    assert team.run("7") == (64, "", "usage: write-map-changes [--clear-dropped]\n")
