import pytest

from clock.clock import Clock
from conftest import git, sidecar_steering, write_steering
from reuse_map.run_map import RunMap
from write_changes_test import (ADDED, BRANCH, FORM_ROW, FORMS_FILE, HEADER, LAYOUT_ROW, SAID_OF_LAYOUT, Team,
                                add_the_forms_area, read, write)

INDEX_FILE = "docs/skillworks/reuse.md"

NOT_FILLED = ("LIST  the Reuse map is not filled, so nobody has searched the code for Reusables yet. "
              "Run /skillworks:update-reuse-map to fill it")

SAID_OF_THE_BAD_LAYOUT = "`Layout` in {}: its path src/layout.py is not on main".format(FORMS_FILE)

ONE_WAITS = ("LIST  1 change to the Reuse map waits for its branch to merge\n"
             "      7/1 added `Layout` to the area Forms, at src/layout.py, waiting for " + BRANCH)


def run_map(runner):
    return RunMap(runner, lambda seconds: None, Clock())


def fill(index):
    write(index, read(index).replace("filled: false", "filled: true"))


@pytest.fixture
def steering_in_repo(repo):
    write_steering(repo.work)
    index = repo.work / INDEX_FILE
    fill(index)
    add_the_forms_area(index)
    write(repo.work / FORMS_FILE, HEADER + FORM_ROW)
    (repo.work / "src").mkdir()
    repo.write_commit(repo.work, "src/form.py", "form = 1", "A form")
    git(repo.work, "push", "--quiet", "origin", "main")
    return repo


@pytest.fixture
def team(repo, runner):
    team = Team(repo, runner)
    fill(team.index)
    return team


def lands(repo, *rows):
    write(repo.work / FORMS_FILE, HEADER + "".join(rows))
    git(repo.work, "commit", "--quiet", "-am", "The map")
    git(repo.work, "push", "--quiet", "origin", "main")


def up_to_date(runner, repo):
    held = run_map(runner)
    held.bring_up_to_date(repo.work, "main")
    return held


def test_a_filled_map_with_no_bad_row_has_nothing_to_say(steering_in_repo, runner):
    held = run_map(runner)

    assert (held.bring_up_to_date(steering_in_repo.work, "main"), held.bad_rows, held.lines_at_the_end()) == (
        [], [], [])


def test_a_run_that_ended_before_the_map_was_read_says_nothing_of_it(runner):
    assert run_map(runner).lines_at_the_end() == []


def test_a_row_whose_path_is_not_on_the_target_branch_is_given_to_the_cut(steering_in_repo, runner):
    lands(steering_in_repo, FORM_ROW, LAYOUT_ROW)

    assert up_to_date(runner, steering_in_repo).bad_rows == [SAID_OF_THE_BAD_LAYOUT]


def test_the_end_names_the_bad_rows_and_the_command_that_mends_them(steering_in_repo, runner):
    lands(steering_in_repo, LAYOUT_ROW, "| Send a mail | `Mailer` | | |\n")

    assert up_to_date(runner, steering_in_repo).lines_at_the_end() == [
        "LIST  the Reuse map has 2 bad rows. Run /skillworks:update-reuse-map to mend them\n"
        "      " + SAID_OF_THE_BAD_LAYOUT + "\n"
        "      `Mailer` in " + FORMS_FILE + ": it names no path"]


def test_the_end_says_a_map_nobody_filled_is_not_filled(repo, runner):
    write_steering(repo.work)
    repo.write_commit(repo.work, "note.txt", "note", "The Steering")
    git(repo.work, "push", "--quiet", "origin", "main")

    assert up_to_date(runner, repo).lines_at_the_end() == [NOT_FILLED]


def test_a_branch_git_will_not_list_gives_a_warning_and_calls_no_row_bad(steering_in_repo, runner):
    lands(steering_in_repo, LAYOUT_ROW)
    runner.refuse("ls-tree", "fatal: not a tree object")
    held = run_map(runner)

    assert (held.bring_up_to_date(steering_in_repo.work, "main"), held.bad_rows) == ([
        "WARN  the paths of the Reuse map were not checked, because git would not list origin/main: "
        "fatal: not a tree object"], [])


def test_the_end_lists_each_row_a_landed_ticket_wrote(steering_in_repo, runner):
    held = up_to_date(runner, steering_in_repo)
    lands(steering_in_repo, FORM_ROW, LAYOUT_ROW)
    held.note_landed("#168", steering_in_repo.work, "1")
    lands(steering_in_repo, LAYOUT_ROW)
    held.note_landed("#169", steering_in_repo.work, "1")

    assert held.lines_at_the_end() == [
        "LIST  this run wrote 2 changes to the Reuse map\n"
        "      #168 added `Layout` to " + FORMS_FILE + ", at src/layout.py\n"
        "      #169 removed `Form` from " + FORMS_FILE]


def test_a_row_that_landed_before_the_tickets_own_commits_is_not_listed(steering_in_repo, runner):
    held = up_to_date(runner, steering_in_repo)
    lands(steering_in_repo, FORM_ROW, LAYOUT_ROW)
    steering_in_repo.write_commit(steering_in_repo.work, "src/page.py", "page = 1", "The ticket")

    held.note_landed("#168", steering_in_repo.work, "1")

    assert held.lines_at_the_end() == []


def test_under_sidecar_steering_a_landed_ticket_writes_no_row(steering_in_repo, runner):
    sidecar = sidecar_steering(steering_in_repo)
    write_steering(sidecar)
    fill(sidecar / INDEX_FILE)
    held = up_to_date(runner, steering_in_repo)
    lands(steering_in_repo, FORM_ROW, LAYOUT_ROW)

    held.note_landed("#168", steering_in_repo.work, "1")

    assert held.lines_at_the_end() == []


def test_a_ready_change_is_written_before_the_rows_are_checked_and_listed_at_the_end(team, runner):
    write(team.forms, HEADER)
    team.waits(ADDED)
    team.on_the_branch(team.adds("src/layout.py"))
    team.merged("--squash")

    held = up_to_date(runner, team.repo)

    assert (read(team.forms), held.bad_rows, held.lines_at_the_end()) == (HEADER + LAYOUT_ROW, [], [
        "LIST  this run wrote 1 change to the Reuse map\n      " + SAID_OF_LAYOUT])


def test_a_change_that_cannot_be_written_only_warns_and_is_listed_as_waiting(team, runner):
    team.waits(ADDED)
    runner.refuse("ls-remote --symref", "fatal: unable to access origin")
    held = run_map(runner)

    assert (held.bring_up_to_date(team.repo.work, "main"), held.lines_at_the_end()) == ([
        "WARN  no waiting change was written to the Reuse map, because origin could not be read, or it names no "
        "default branch: fatal: unable to access origin"], [ONE_WAITS])


def test_the_end_lists_a_change_that_started_to_wait_during_the_run(team, runner):
    held = up_to_date(runner, team.repo)

    team.waits(ADDED)

    assert held.lines_at_the_end() == [ONE_WAITS]


def test_a_waiting_list_that_cannot_be_read_at_the_end_only_warns(team, runner):
    write(team.forms, HEADER + LAYOUT_ROW)
    held = up_to_date(runner, team.repo)
    team.list.write_bytes(b"\xff\xfe")

    warned, bad = held.lines_at_the_end()

    assert (warned.startswith("WARN  the changes waiting for the Reuse map could not be read, UnicodeDecodeError: "),
            bad.startswith("LIST  the Reuse map has 1 bad row.")) == (True, True)


def test_the_end_says_to_commit_and_push_a_map_that_differs_from_its_steering_repo(team, runner):
    team.repo.make_the_sidecar_a_git_repo(team.sidecar, "note.txt", "The team's Steering")
    git(team.sidecar, "remote", "add", "origin", team.repo.origin.as_posix())
    write(team.forms, HEADER + FORM_ROW + "\nAsk Sam.\n")

    assert up_to_date(runner, team.repo).lines_at_the_end() == [
        "LIST  the Reuse map holds changes nobody has committed. Check them, then commit and push them in "
        + team.sidecar.as_posix()]


def test_a_sidecar_with_no_steering_repo_gets_no_reminder(team, runner):
    team.repo.make_the_sidecar_a_git_repo(team.sidecar, "note.txt", "The team's Steering")
    write(team.forms, HEADER + FORM_ROW + "\nAsk Sam.\n")

    assert up_to_date(runner, team.repo).lines_at_the_end() == []


def test_the_end_says_what_was_written_then_what_waits_then_what_to_push_then_what_to_mend(team, runner):
    team.repo.make_the_sidecar_a_git_repo(team.sidecar, "note.txt", "The team's Steering")
    git(team.sidecar, "remote", "add", "origin", team.repo.origin.as_posix())
    write(team.index, read(team.index).replace("filled: true", "filled: false"))
    write(team.forms, HEADER + "| Send a mail | `Mailer` | | |\n")
    team.waits({**ADDED, "path": "src/form.py"}, {**ADDED, "use": "Page", "path": "src/page.py"})

    assert [line.split("\n")[0] for line in up_to_date(runner, team.repo).lines_at_the_end()] == [
        "LIST  this run wrote 1 change to the Reuse map",
        "LIST  1 change to the Reuse map waits for its branch to merge",
        "LIST  the Reuse map holds changes nobody has committed. Check them, then commit and push them in "
        + team.sidecar.as_posix(),
        "LIST  the Reuse map has 1 bad row. Run /skillworks:update-reuse-map to mend it",
        NOT_FILLED]
