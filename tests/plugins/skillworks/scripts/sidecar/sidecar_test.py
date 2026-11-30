import threading

import pytest

from clock.held_clock import HeldClock
from conftest import git
from runner import Subprocess
from sidecar.locator import sidecar_of
from sidecar.sidecar import WAIT_SECONDS, Sidecar


@pytest.fixture
def nested(repo):
    tree = repo.work / ".spec-loop" / "nested" / "job"
    git(repo.work, "worktree", "add", "--quiet", "-b", "job", tree.as_posix())
    return tree


def named(repo):
    return repo.work.parent / "work-skillworks"


def write_file(name, text):
    def change(folder):
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    return change


def test_the_locator_names_one_folder_beside_the_main_checkout_from_it_and_from_a_nested_worktree(
        repo, nested):
    assert {sidecar_of(Subprocess(), where) for where in (repo.work, nested)} == {named(repo)}


def test_a_write_to_a_sidecar_with_no_steering_repo_leaves_a_plain_folder_with_no_git(repo, nested):
    Sidecar.of(Subprocess(), nested, HeldClock()).write(write_file("one.md", "one"))

    assert ((named(repo) / "one.md").read_text(encoding="utf-8"), (named(repo) / ".git").exists()) == (
        "one", False)


def given_a_sidecar_that_is_a_git_repo(repo):
    sidecar = named(repo)
    git(repo.root, "init", "--quiet", sidecar.as_posix())
    repo.configure(sidecar)
    repo.write_commit(sidecar, "CLAUDE.md", "# The team's rules", "The team's Steering")
    return sidecar


def test_a_write_to_a_sidecar_that_is_a_git_repo_makes_no_commit_and_shows_only_what_it_wrote(repo):
    sidecar = given_a_sidecar_that_is_a_git_repo(repo)

    Sidecar.of(Subprocess(), repo.work, HeldClock()).write(write_file("one.md", "one"))

    assert (git(sidecar, "rev-list", "--count", "HEAD").strip(),
            git(sidecar, "status", "--porcelain", "--untracked-files=all").splitlines()) == ("1", ["?? one.md"])


def add_line(text):
    def change(folder):
        with (folder / "both.md").open("a", encoding="utf-8", newline="\n") as held:
            held.write(text + "\n")
    return change


def test_two_writers_at_once_both_write_one_after_the_other(repo, nested):
    clock = HeldClock()
    first, second = (Sidecar.of(Subprocess(), where, clock) for where in (repo.work, nested))
    holds, let_go = threading.Event(), threading.Event()

    def held_open(folder):
        add_line("first")(folder)
        holds.set()
        let_go.wait()

    first_writer = threading.Thread(target=first.write, args=(held_open,))
    second_writer = threading.Thread(target=second.write, args=(add_line("second"),))
    first_writer.start()
    holds.wait()
    second_writer.start()
    clock.repeating.wait()
    let_go.set()
    first_writer.join()
    clock.move(WAIT_SECONDS)
    second_writer.join()

    assert (named(repo) / "both.md").read_text(encoding="utf-8") == "first\nsecond\n"
