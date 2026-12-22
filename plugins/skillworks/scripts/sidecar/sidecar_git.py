# Git run in a plain Sidecar reads the repo of the folder above it, so every Sidecar git call checks here first.

from pathlib import Path

from stop import refusal

# git asks for a password on the terminal, and a run has nobody there to answer it.
NO_PROMPT = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}

EXCLUDE = Path(".git") / "info" / "exclude"


def is_repo(folder):
    return (Path(folder) / ".git").exists()


def has_remote(runner, folder):
    if not is_repo(folder):
        return False
    listed = git(runner, folder, "remote")
    return listed.status == 0 and listed.out.strip() != ""


def head_commit(runner, folder):
    if not is_repo(folder):
        return None
    found = git(runner, folder, "rev-parse", "HEAD")
    return found.out.strip() if found.status == 0 else None


# A file git does not track yet counts too, because a push would leave it behind.
def holds_uncommitted(runner, folder, *paths):
    if not is_repo(folder):
        return False
    listed = git(runner, folder, "status", "--porcelain", "--untracked-files=all", "--", *paths)
    return listed.status == 0 and listed.out.strip() != ""


# A .git file points at a repo elsewhere, so only a .git folder holds an exclude file this Sidecar owns.
def exclude(folder, line):
    if not (Path(folder) / ".git").is_dir():
        return
    path = Path(folder) / EXCLUDE
    held = path.read_text(encoding="utf-8") if path.is_file() else ""
    if line in held.splitlines():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as kept:
        kept.write(("" if not held or held.endswith("\n") else "\n") + line + "\n")


def pull(runner, folder, seconds):
    if not has_remote(runner, folder):
        return None
    return git(runner, folder, "pull", "--ff-only", "--quiet", env=NO_PROMPT, limit=seconds)


def clone(runner, url, folder):
    cloned = runner.run(["git", "clone", "--quiet", url, Path(folder).as_posix()], env=NO_PROMPT)
    if cloned.status != 0:
        raise refusal("the clone of the Steering repo {} failed: {}".format(url, reason_in(cloned.out + cloned.err)))


def add_remote(runner, folder, url):
    if not is_repo(folder):
        git_or_refuse(runner, folder, "init", "--quiet")
    git_or_refuse(runner, folder, "remote", "add", "origin", url)


def reason_in(said):
    lines = [line.strip() for line in said.split("\n") if line.strip()]
    for line in lines:
        if line.startswith(("fatal:", "error:")):
            return line
    return lines[-1] if lines else "git gave no reason"


def git(runner, folder, *args, **options):
    return runner.run(["git", "-C", Path(folder).as_posix(), *args], **options)


def git_or_refuse(runner, folder, *args):
    said = git(runner, folder, *args)
    if said.status != 0:
        raise refusal("the Sidecar at {} turned down git {}: {}".format(
            Path(folder).as_posix(), args[0], reason_in(said.out + said.err)))
