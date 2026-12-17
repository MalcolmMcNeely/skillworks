# A stand-in answers for the model, so a case needs no login.

import contextlib
import os

import pytest

from claude_code.model_api import model_api

# A Session that runs these tests sets names like these, and they would leak into the one under test.
INHERITED = ("CLAUDE", "ANTHROPIC", "OTEL_", "SKILLWORKS_")


def the_real_claude(runner):
    if not runner.found("claude"):
        pytest.fail("claude is not on PATH, and this test starts the real Claude Code. Install Claude Code, or run "
                    "the test as a Trial in the script tests' image, which holds it.")
    return runner


@contextlib.contextmanager
def the_stand_in_answers(folder, config, monkeypatch):
    # Claude Code loads no CLAUDE.md from a scratchpad of its own, so every case would fail with no reason given.
    assert not {"claude", "scratchpad"} & {part.lower() for part in folder.parts}, (
        "{} looks like a Claude Code scratchpad. Run the tests with another temp folder.".format(folder))
    for name in [name for name in os.environ if name.upper().startswith(INHERITED)]:
        monkeypatch.delenv(name)
    with model_api() as api:
        for name, value in {
            "CLAUDE_CONFIG_DIR": config.as_posix(),
            "ANTHROPIC_BASE_URL": api.url,
            "ANTHROPIC_API_KEY": "no-real-key",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "DISABLE_AUTOUPDATER": "1",
            "HTTP_PROXY": api.url, "http_proxy": api.url,
            "HTTPS_PROXY": api.url, "https_proxy": api.url,
            "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1",
        }.items():
            monkeypatch.setenv(name, value)
        yield api
