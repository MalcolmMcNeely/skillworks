# The Sidecar's CLAUDE.md sits outside the repo, so Claude Code loads it only through an import the developer approves.

LOCAL_INSTRUCTIONS_FILE = "CLAUDE.local.md"


# Claude Code ends an import at a bare space.
def import_line(sidecar):
    return "@../{}/CLAUDE.md".format(sidecar.name.replace(" ", "\\ "))


def held_in(main_checkout):
    path = main_checkout / LOCAL_INSTRUCTIONS_FILE
    return path.read_bytes() if path.exists() else b""


def holds_import(main_checkout, sidecar):
    held = held_in(main_checkout).decode("utf-8-sig", errors="replace")
    return import_line(sidecar) in [line.strip() for line in held.splitlines()]


# Bytes are appended and never rewritten, so the developer's own text keeps its line ends and its encoding.
def add_import(main_checkout, sidecar):
    held = held_in(main_checkout)
    line_end = b"\r\n" if b"\r\n" in held else b"\n"
    before = line_end if held and not held.endswith(b"\n") else b""
    with (main_checkout / LOCAL_INSTRUCTIONS_FILE).open("ab") as kept:
        kept.write(before + import_line(sidecar).encode("utf-8") + line_end)
