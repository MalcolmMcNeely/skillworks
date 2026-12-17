import json

from claude_code.real_claude import the_real_claude, the_stand_in_answers
from runner import Subprocess


def mark_of(name):
    return "This is the {} file.".format(name)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def sent_by_claude_code(project, folder, monkeypatch, reads=None):
    with the_stand_in_answers(folder, folder / "config", monkeypatch) as api:
        if reads is not None:
            api.reads_next((project / reads).as_posix())
        ran = the_real_claude(Subprocess()).run(["claude", "-p", "--output-format", "json"], project.as_posix(),
                                                stdin="Read the file." if reads is not None else "Say hello.")
        assert ran.status == 0, "claude did not end well:\n" + ran.out + ran.err
        return [json.dumps(request["messages"]) for request in api.requests if request.get("tools")]
