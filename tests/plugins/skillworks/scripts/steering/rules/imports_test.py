# Claude Code's docs do not give every case of an import, so only the real one can say what loads.

import io

import pytest

from conftest import given_the_sidecars_rules_load, sidecar_steering
from marked_files import mark_of, sent_by_claude_code, write
from runner import Subprocess
from steering import show_steering

CHAIN = {"l{}".format(level): "@l{}.md\n".format(level + 1) for level in range(1, 8)}

CASES = {
    "a long chain": {"CLAUDE": "@l1.md\n", **CHAIN},
    "a shorter way to the last file that loads": {"CLAUDE": "@l1.md\n@l4.md\n", **CHAIN},
    "a shorter way to a file too deep to load": {"CLAUDE": "@l1.md\n@l5.md\n", **CHAIN},
    "a shorter way that comes first": {"CLAUDE": "@l5.md\n@l1.md\n", **CHAIN},
    "two branches": {"CLAUDE": "@a.md\n@b.md\n", "a": "@c.md\n", "b": "@d.md\n", "c": "", "d": ""},
    "a cycle": {"CLAUDE": "@docs/a.md\n", "docs/a": "Read @b.md first.\n", "docs/b": "@a.md\n@../CLAUDE.md\n"},
    "code": {"CLAUDE": "`@span.md`\n\n```\n@fenced.md\n```\n\n@a.md\n", "span": "", "fenced": "", "a": ""},
}


def in_order(names, text, written):
    found = {name: text.find(written(name)) for name in names}
    return sorted((name for name in names if found[name] >= 0), key=found.get)


def loaded_by_claude_code(project, names, folder, monkeypatch):
    return in_order(names, sent_by_claude_code(project, folder, monkeypatch)[0], mark_of)


def shown_by_show_steering(project, names, home, label="repo"):
    out, err = io.StringIO(), io.StringIO()
    status = show_steering.main(["gate"], Subprocess(), out, err, str(project), home)
    assert status == 0, err.getvalue()
    return in_order(names, out.getvalue(), ("==> [" + label + "] {}.md <==").format)


@pytest.mark.parametrize("case", CASES)
def test_show_steering_lists_the_imports_that_claude_code_loads_in_its_order(repo, tmp_path, monkeypatch, case):
    files = CASES[case]
    for name, imports in files.items():
        write(repo.work / (name + ".md"), "{}\n\n{}".format(mark_of(name), imports))

    loaded = loaded_by_claude_code(repo.work, files, tmp_path, monkeypatch)

    assert loaded, "no file loaded, so the two would agree on nothing"
    assert shown_by_show_steering(repo.work, files, tmp_path / "home") == loaded


def test_show_steering_lists_the_sidecars_imports_that_claude_code_loads(repo, tmp_path, monkeypatch):
    sidecar = sidecar_steering(repo)
    given_the_sidecars_rules_load(repo.work, tmp_path / "config")
    files = CASES["a long chain"]
    for name, imports in files.items():
        write(sidecar / (name + ".md"), "{}\n\n{}".format(mark_of(name), imports))

    loaded = loaded_by_claude_code(repo.work, files, tmp_path, monkeypatch)

    assert loaded, "no file loaded, so the two would agree on nothing"
    assert shown_by_show_steering(repo.work, files, tmp_path / "home", "Sidecar") == loaded
