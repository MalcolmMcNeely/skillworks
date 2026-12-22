#
# Support for the python tests. Every case gets a repository of its own under the
# temporary folder pytest hands it, so no case can see what another one left behind,
# and none can touch this one.
#
# The scripts folder goes on the import path here, because a test imports the program
# it reads rather than starting it, which is what lets it hand the program a Runner.

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

ROOT = Path(__file__).resolve().parents[4]
PLUGIN = ROOT / "plugins" / "skillworks"
SCRIPTS = PLUGIN / "scripts"
sys.path.insert(0, str(SCRIPTS))

from runner import Ran, Subprocess
from seed_steering import PLACES, SEEDS
from steering.rule_check import RULES_FOLDER
from steering.target_branch import LOOP_FILE
from suite import SUITE_FILE


def no_wait(seconds):
    pass


def git(where, *args):
    done = subprocess.run(
        ["git", "-C", Path(where).as_posix()] + [str(a) for a in args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


class Repo:
    # Enough settings that a commit works and nothing warns, on any machine.
    SETTINGS = (
        ("user.name", "Test"),
        ("user.email", "test@example.invalid"),
        ("commit.gpgsign", "false"),
        ("core.autocrlf", "false"),
        # A developer who records resolutions would otherwise have them replayed here.
        ("rerere.enabled", "false"),
        # A developer who prefers diff3 would otherwise change what a conflict measures.
        ("merge.conflictStyle", "merge"),
    )

    def __init__(self, root, target="main"):
        self.root = root
        self.origin = root / "origin.git"
        self.work = root / "work"
        self.tries = root / "push-tries"
        self.target = target
        self.checkouts = 0

        branch = "--initial-branch=" + target
        run(["git", "init", "--quiet", "--bare", branch, self.origin.as_posix()])
        run(["git", "init", "--quiet", branch, self.work.as_posix()])
        # Git can spell a temporary folder differently from the way pytest handed it out.
        self.work = Path(git(self.work, "rev-parse", "--show-toplevel").strip())
        self.configure(self.work)
        self.write_commit(self.work, "base.txt", "base", "Base")
        git(self.work, "remote", "add", "origin", self.origin.as_posix())
        git(self.work, "push", "--quiet", "origin", target)

    def configure(self, where):
        for name, value in self.SETTINGS:
            git(where, "config", name, value)

    def write_commit(self, where, name, text, message):
        with (Path(where) / name).open("a", encoding="utf-8", newline="\n") as file:
            file.write(text + "\n")
        git(where, "add", "-A")
        git(where, "commit", "--quiet", "-m", message)

    def make_the_sidecar_a_git_repo(self, sidecar, name, text):
        git(self.root, "init", "--quiet", Path(sidecar).as_posix())
        self.configure(sidecar)
        self.write_commit(sidecar, name, text, "The team's Steering")

    # Each one is new, because on Windows a read-only object in .git turns a removal down.
    def other_checkout(self):
        self.checkouts += 1
        other = self.root / "other-{}".format(self.checkouts)
        # A clone checks out before it can be configured, so the setting goes in on the command.
        run(["git", "clone", "--quiet", "-c", "core.autocrlf=false",
             self.origin.as_posix(), other.as_posix()])
        self.configure(other)
        return other

    # A commit somebody else pushed, so only a fetch can find it.
    def push_from_elsewhere(self, name, text, message):
        other = self.other_checkout()
        self.write_commit(other, name, text, message)
        git(other, "push", "--quiet", "origin", self.target)

    def advance_origin(self, name):
        self.push_from_elsewhere(name + ".txt", name, "Somebody else's " + name)

    # Counting the tries proves a push the remote turns down is not tried again.
    def refuse_pushes(self):
        hook = self.origin / "hooks" / "pre-receive"
        hook.write_text(
            '#!/bin/sh\necho try >> "{}"\nexit 1\n'.format(self.tries.as_posix()),
            encoding="utf-8", newline="\n")
        hook.chmod(0o755)

    def push_tries(self):
        if not self.tries.exists():
            return 0
        return len(self.tries.read_text(encoding="utf-8").splitlines())

    def group(self, spec):
        return self.work / ".claude" / "worktrees" / "spec-{}".format(spec)

    def tree(self, spec, job):
        return self.group(spec) / job

    def has_branch(self, spec, leaf):
        return self.head_of(spec, leaf) != ""

    def head_of(self, spec, leaf):
        done = subprocess.run(
            ["git", "-C", self.work.as_posix(), "rev-parse", "--verify", "--quiet",
             "spec-loop/{}/{}".format(spec, leaf)],
            capture_output=True, encoding="utf-8", errors="replace")
        return done.stdout.strip()


# Left uncommitted, because a checkout's Target branch is read from its files and not from a commit.
def write_loop(top, target):
    path = Path(top) / LOOP_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"tracker": "github", "target-branch": target}, indent=2),
                    encoding="utf-8", newline="\n")


def sidecar_steering(repo):
    sidecar = repo.work.parent / "work-skillworks"
    write_loop(sidecar, "pr")
    return sidecar


# Each case has its own Claude Code user file, so no case reads the developer's.
def write_approval(config, main_checkout, approved=True):
    user_file = Path(config) / ".claude.json"
    user_file.parent.mkdir(parents=True, exist_ok=True)
    user_file.write_text(json.dumps({"projects": {
        Path(main_checkout).as_posix(): {"hasClaudeMdExternalIncludesApproved": approved}}}),
        encoding="utf-8", newline="\n")
    return user_file


# A run under Sidecar Steering stops when Claude Code cannot load the Sidecar's rules.
def given_the_sidecars_rules_load(main_checkout, config):
    main_checkout = Path(main_checkout)
    (main_checkout / "CLAUDE.local.md").write_text(
        "@../{}-skillworks/CLAUDE.md\n".format(main_checkout.name), encoding="utf-8", newline="\n")
    write_approval(config, main_checkout)


# A run under Sidecar Steering stops when the Sidecar holds no Team plugin, so a case that runs one is handed it.
def given_the_team_plugin(sidecar):
    manifest = Path(sidecar) / "plugins" / "team" / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text('{"name": "team"}\n', encoding="utf-8", newline="\n")
    return manifest.parents[1]


# As claude plugin list --json lists the Team plugin once setup has installed it for the main checkout.
def team_install(sidecar, main_checkout):
    return {"id": "team@" + Path(sidecar).name, "scope": "local", "enabled": True,
            "projectPath": str(main_checkout), "installPath": str(Path(sidecar) / "plugins" / "team")}


def given_the_team_plugin_installed(sidecar, main_checkout, runner):
    given_the_team_plugin(sidecar)
    runner.reply("claude plugin list --json", json.dumps([team_install(sidecar, main_checkout)]))


# The loop stops before any ticket in a repo setup has not seeded, so a case starts in one it has.
def write_steering(top):
    for name, place in PLACES.items():
        path = Path(top) / place
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text((SEEDS / name).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    claude = Path(top) / "CLAUDE.md"
    if not claude.exists():
        rules = sorted(path.name for path in (Path(top) / RULES_FOLDER).glob("*.md")
                       if not path.read_text(encoding="utf-8").startswith("---\npaths:"))
        claude.write_text("# Repo\n\n" + "".join("@{}/{}\n".format(RULES_FOLDER, rule) for rule in rules),
                          encoding="utf-8", newline="\n")


def check(*command, folder=".", ready=None, message="", unless=None, ignores=None, image=None,
          rerun=None, prebuild=None):
    entry = {"command": list(command), "folder": folder}
    if prebuild is not None:
        entry["prebuild"] = prebuild
    if rerun is not None:
        entry["rerun"] = list(rerun)
    if ignores is not None:
        entry["ignores"] = ignores
    if image is not None:
        entry["image"] = image
    if ready is not None:
        entry["ready"] = {"command": list(ready), "message": message}
        if unless is not None:
            entry["ready"]["unless"] = unless
    return entry


ABSENT = object()


def write_suite(tree, *checks, runs=None, baseline=None, prebuilds=None, full_run=ABSENT):
    path = Path(tree) / SUITE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    suite = {"checks": list(checks)}
    if full_run is not ABSENT:
        suite["full-run"] = full_run
    if prebuilds is not None:
        suite["prebuilds"] = prebuilds
    if runs is not None:
        suite["runs"] = runs
    if baseline is not None:
        suite["baseline"] = baseline
    path.write_text(json.dumps(suite, indent=2), encoding="utf-8", newline="\n")
    return path.relative_to(tree).as_posix()


BUILD_HELPER_VARIABLES = ("MSBUILDDISABLENODEREUSE", "UseSharedCompilation")
CLOSES_MSBUILD_HELPERS = {"MSBUILDDISABLENODEREUSE": "1"}
CLOSES_COMPILER_SERVER = {"UseSharedCompilation": "false"}
CLOSES_BOTH = {**CLOSES_MSBUILD_HELPERS, **CLOSES_COMPILER_SERVER}

SAYS_BUILD_HELPERS = (
    "import os; print(os.environ.get('MSBUILDDISABLENODEREUSE'), os.environ.get('UseSharedCompilation'))")


def answers(msbuild_helpers, compiler_server):
    return {"msbuild-helpers": msbuild_helpers, "compiler-server": compiler_server}


EACH_PAIR_OF_ANSWERS = [
    pytest.param(answers("close", "close"), CLOSES_BOTH, id="close both"),
    pytest.param(answers("close", "keep"), CLOSES_MSBUILD_HELPERS, id="close MSBuild helpers"),
    pytest.param(answers("keep", "close"), CLOSES_COMPILER_SERVER, id="close the Compiler server"),
    pytest.param(answers("keep", "keep"), {}, id="keep both"),
]

# The other key never holds its own default, so a fault that reached it would show.
ANSWERS_THAT_FALL_BACK = [
    pytest.param({}, CLOSES_MSBUILD_HELPERS, id="neither key"),
    pytest.param({"compiler-server": "close"}, CLOSES_BOTH, id="no msbuild-helpers"),
    pytest.param(answers("open", "close"), CLOSES_BOTH, id="msbuild-helpers an unknown word"),
    pytest.param(answers(True, "close"), CLOSES_BOTH, id="msbuild-helpers not a word"),
    pytest.param(answers(["keep"], "close"), CLOSES_BOTH, id="msbuild-helpers a list"),
    pytest.param({"msbuild-helpers": "keep"}, {}, id="no compiler-server"),
    pytest.param(answers("keep", "shut"), {}, id="compiler-server an unknown word"),
    pytest.param(answers("keep", False), {}, id="compiler-server not a word"),
    pytest.param(answers("keep", ["close"]), {}, id="compiler-server a list"),
    pytest.param({"build-helpers": "close"}, CLOSES_MSBUILD_HELPERS, id="only the old key, at close"),
    pytest.param({"build-helpers": "keep"}, CLOSES_MSBUILD_HELPERS, id="only the old key, at keep"),
]

READ_OVER_THE_DEVELOPER_S_OWN = [
    pytest.param(answers("close", "close"), "1 false\n", id="close both"),
    pytest.param(answers("close", "keep"), "1 true\n", id="close MSBuild helpers"),
    pytest.param(answers("keep", "close"), "0 false\n", id="close the Compiler server"),
    pytest.param(answers("keep", "keep"), "0 true\n", id="keep both"),
]


def given_the_developer_s_own_build_helper_variables(monkeypatch):
    monkeypatch.setenv("MSBUILDDISABLENODEREUSE", "0")
    monkeypatch.setenv("UseSharedCompilation", "true")


def given_build_helpers(top, answered):
    path = Path(top) / LOOP_FILE
    if not path.is_file():
        write_loop(top, "pr")
    held = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**held, **answered}), encoding="utf-8", newline="\n")


# A name handed as None is kept, because that takes the developer's own value away.
def build_helper_variables_in(changes):
    return {name: value for name, value in (changes or {}).items() if name in BUILD_HELPER_VARIABLES}


# Shaped like this repo's own Suite file, so a caller's case reads the way the loop meets it here.
def project_suite():
    web = "src/Skillworks.Studio.Web"
    return (
        check("dotnet", "test", "Skillworks.slnx",
              ready=["docker", "info"], message="Docker does not answer."),
        check("npm", "run", "typecheck", folder=web,
              ready=["npm", "ci"], message="npm ci would not install the front end.",
              unless=web + "/node_modules"),
        check("npm", "run", "lint", folder=web),
        check("npm", "test", folder=web),
    )


def run(args):
    done = subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace")
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


# On Windows the first bash on PATH can be WSL's, which cannot see this repository.
def git_bash():
    if sys.platform != "win32":
        return shutil.which("bash")
    git_home = Path(run(["git", "--exec-path"]).strip()).parents[2]
    return str(git_home / "bin" / "bash.exe")


BASH = git_bash()


def launch(command, *args, where, env=None):
    done = subprocess.run(
        [BASH, (PLUGIN / "bin" / command).as_posix(), *[str(a) for a in args]],
        cwd=where, env=env, capture_output=True, encoding="utf-8", errors="replace")
    return Ran(done.returncode, done.stdout, done.stderr)


# This Runner never starts these for real: they reach the network, a model, a build, or this suite again.
NEVER_REAL = ("gh", "claude", "npm", "dotnet", "uv", "docker")


class Call(NamedTuple):
    args: list
    where: str
    env: dict
    stdin: str = None


class RecordingRunner:
    # Real git runs unless a case turns it down, because branch behaviour is what may be wrong.
    def __init__(self):
        self.real = Subprocess()
        self.made = []
        self.refusals = []
        self.replies = []
        self.stubs = {}
        self.hidden = set()

    # Most cases read the words alone, and the whole call is there for the few that do not.
    # Input a program reads follows its words, so a case reads a prompt as the last word.
    @property
    def calls(self):
        return [call.args if call.stdin is None else call.args + [call.stdin] for call in self.made]

    # A stub that writes a file needs the folder its call runs in.
    @property
    def where(self):
        return self.made[-1].where if self.made else None

    def found(self, name):
        return name not in self.hidden and (name in self.stubs or self.real.found(name))

    # A machine that has the program would otherwise answer for a case about it missing.
    def hide(self, name):
        self.hidden.add(name)

    # A mark is matched against the whole command, temporary path and all, as one line.
    def refuse(self, mark, says, times=None):
        self.refusals.append([mark, says, times])

    # One reply answers one operation with one shape, so a fake that serves several holds no logic.
    def reply(self, mark, says, status=0):
        self.replies.append((mark, says, status))

    def stub(self, name, says="", status=0, does=None):
        self.stubs[name] = (says, status, does)

    def run(self, args, where=None, env=None, stdin=None, limit=None):
        args = [str(a) for a in args]
        self.made.append(Call(args, where, env, stdin))
        line = " ".join(self.calls[-1])
        for refusal in self.refusals:
            mark, says, times = refusal
            if times == 0 or mark not in line:
                continue
            if times is not None:
                refusal[2] = times - 1
            return Ran(1, "", says + "\n")
        for mark, says, status in self.replies:
            if mark in line:
                return Ran(status, says, "")
        if args[0] in self.stubs:
            says, status, does = self.stubs[args[0]]
            if does is not None:
                # An answer of its own is how a stub varies with the call it was given.
                answered = does()
                if answered is not None:
                    return answered
            return Ran(status, says, "")
        assert args[0] not in NEVER_REAL, "this case would have started " + args[0] + " for real"
        return self.real.run(args, where, env, stdin, limit)

    def built(self, mark):
        return [call for call in self.calls if mark in " ".join(call)]

    def started(self, name):
        return [call for call in self.calls if call[0] == name]


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)


@pytest.fixture
def runner():
    return RecordingRunner()


# The fast set is the default, so a landing is never gated on a login.
# The real set works out its lines on import, so the whole file is kept out, not its cases.
REAL_SERVICES = "real_services"


def pytest_configure(config):
    config.addinivalue_line("markers", "this_repo: reads the paths the image check of the script tests ignores")
    config.addinivalue_line("markers", "real_dotnet: starts the real dotnet, which needs the .NET SDK and a NuGet restore")


def pytest_addoption(parser):
    parser.addoption("--real-services", action="store_true",
                     help="run only the tests that start the real gh and the real claude against the real services")


def pytest_ignore_collect(collection_path, config):
    if not collection_path.name.endswith("_test.py"):
        return None
    real = collection_path.name.startswith(REAL_SERVICES)
    # None and never False, because a False answer stops pytest from reading --ignore.
    return True if real != config.getoption("--real-services") else None
