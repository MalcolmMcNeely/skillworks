# Claude Code's docs do not give every meaning of a glob, so only the real one can say what a glob matches.

import pytest

from marked_files import write
from real_services_globs import loaded_by_claude_code, matched_in_the_steering, write_the_same_rules_in_both

PATHS = {
    "any-depth": '"**/*.cs"',
    "bare-star": "**/*.cs",
    "name-alone": '"*.ts"',
    "one-folder": '"src/*.cs"',
    "below-a-folder": '"src/**/*.cs"',
    "whole-folder": '"src/**"',
    "folder-star": '"src/*"',
    "folder-name": "deep/",
    "from-the-root": "/root.ts",
    "dot-folder": '".github/**"',
    "braces": '"src/{a,deep/{b,c}}.{cs,ts}"',
    "letter-case": '"SRC/?.CS"',
    "set": '"src/[ab].cs"',
    "taken-back": '["src/*.cs", "!src/a.cs"]',
    "dot-slash": '"./src/*.cs"',
    "two-in-a-string": "src/a.cs, root.ts",
    "list": '\n  - ".github/*.cs"\n  - src/deep',
}

FILES = ("root.ts", ".github/a.cs", "src/a.cs", "src/deep/b.cs", "lib/src/c.ts")


@pytest.mark.parametrize("file", FILES)
def test_a_glob_in_the_steering_matches_the_files_it_matches_in_claude_code(repo, tmp_path, monkeypatch, file):
    write_the_same_rules_in_both(repo.work, PATHS)
    write(repo.work / file, "x\n")

    loaded = loaded_by_claude_code(repo.work, file, PATHS, tmp_path, monkeypatch)

    assert loaded, "no rule loaded, so the two would agree on nothing"
    assert matched_in_the_steering(repo.work, file, PATHS, tmp_path / "home") == loaded
