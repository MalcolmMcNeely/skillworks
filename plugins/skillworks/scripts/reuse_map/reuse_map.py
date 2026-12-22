# Pure, so each way a team can write its Reuse map is proved on a string and never on a run.

import re
from typing import NamedTuple

from count.items import BULLETED, listed_in, sections_of, text_of
from steering.steering_file import STEERING_FOLDER
from steering.yaml_block import true_or_false

INDEX_FILE = STEERING_FOLDER + "/reuse.md"

AREAS = "## Areas"
LEAVE_OUT = "## Leave out"

FILLED = "filled"

AREA_COLUMNS = ("area", "what it covers", "file")
ROW_COLUMNS = ("need", "use", "path", "trap")

FENCE = re.compile(r"\s*(`{3,}|~{3,})")
RULED = re.compile(r":?-+:?")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
CODE_SPAN = re.compile(r"`([^`]*)`")


class Area(NamedTuple):
    name: str
    covers: str
    file: str


class Row(NamedTuple):
    need: str
    use: str
    path: str
    trap: str


class Index(NamedTuple):
    filled: bool
    areas: list
    left_out: list


# Blanked and not dropped, so lines after an example never join a table that stands before it.
def without_examples(text):
    kept = []
    opened = None
    for line in text.replace("\r\n", "\n").split("\n"):
        fence = FENCE.match(line)
        if opened is None and fence is None:
            kept.append(line)
            continue
        kept.append("")
        if opened is None:
            opened = fence.group(1)
        elif line.strip().startswith(opened) and not line.strip().strip(opened[0]):
            opened = None
    return kept


def cells_of(line):
    inner = line.strip().removeprefix("|")
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    return [cell.strip().replace("\\|", "|") for cell in UNESCAPED_PIPE.split(inner)]


def bare(cell):
    spanned = CODE_SPAN.fullmatch(cell)
    return spanned.group(1).strip() if spanned else cell


# A short row is filled out with empty cells, so the caller sees what it lacks and the read goes on.
def table_rows(lines, columns):
    found = []
    inside = False
    for at, line in enumerate(lines):
        # Markdown ends a table here and at no line that lost its pipes, so such a line hides no row below it.
        if not line.strip() or line.startswith("#"):
            inside = False
        elif inside:
            cells = cells_of(line)
            if "|" in line and not all(RULED.fullmatch(cell) for cell in cells):
                found.append((cells + [""] * len(columns))[:len(columns)])
        else:
            ruled = cells_of(lines[at + 1]) if at + 1 < len(lines) else [""]
            inside = (tuple(cell.lower() for cell in cells_of(line)) == columns
                      and all(RULED.fullmatch(cell) for cell in ruled))
    return found


def read_index(text):
    sections = sections_of("\n".join(without_examples(text)))
    areas = [Area(name, covers, bare(file))
             for name, covers, file in table_rows(sections.get(AREAS, []), AREA_COLUMNS)]
    left_out = [text_of(held, 2) for _, held in listed_in(sections.get(LEAVE_OUT, []), BULLETED)]
    return Index(true_or_false(text, FILLED) is True, areas, left_out)


def read_rows(text):
    return [Row(need, bare(use), bare(path), trap)
            for need, use, path, trap in table_rows(without_examples(text), ROW_COLUMNS)]


def named(row):
    if row.use:
        return "`{}`".format(row.use)
    return 'the row for "{}"'.format(row.need) if row.need else "a row with no name"
