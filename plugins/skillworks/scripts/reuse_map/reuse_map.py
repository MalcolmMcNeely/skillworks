# Pure, so each way a team can write its Reuse map is proved on a string and never on a run.

import re
from pathlib import PurePosixPath
from typing import NamedTuple

from count.items import BULLETED, listed_in, sections_of, text_of
from steering.steering_file import STEERING_FOLDER
from steering.yaml_block import true_or_false

INDEX_FILE = STEERING_FOLDER + "/reuse.md"
AREAS_FOLDER = STEERING_FOLDER + "/reuse"

AREAS = "## Areas"
LEAVE_OUT = "## Leave out"

NO_AREA_YET = "This table names no area yet."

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


# The ruled line comes first, with no cells, so a table that holds no row still has a line to write below.
# A short row is filled out with empty cells, so the caller sees what it lacks and the read goes on.
def tables_in(lines, columns):
    found = []
    inside = False
    for at, line in enumerate(lines):
        # Markdown ends a table here and at no line that lost its pipes, so such a line hides no row below it.
        if not line.strip() or line.startswith("#"):
            inside = False
        elif inside:
            cells = cells_of(line)
            if "|" in line and not all(RULED.fullmatch(cell) for cell in cells):
                found[-1].append((at, (cells + [""] * len(columns))[:len(columns)]))
        else:
            ruled = cells_of(lines[at + 1]) if at + 1 < len(lines) else [""]
            inside = (tuple(cell.lower() for cell in cells_of(line)) == columns
                      and all(RULED.fullmatch(cell) for cell in ruled))
            if inside:
                found.append([(at + 1, None)])
    return found


def table_rows(lines, columns):
    return [cells for table in tables_in(lines, columns) for _, cells in table[1:]]


def read_index(text):
    sections = sections_of("\n".join(without_examples(text)))
    areas = [Area(name, covers, bare(file))
             for name, covers, file in table_rows(sections.get(AREAS, []), AREA_COLUMNS)]
    left_out = [text_of(held, 2) for _, held in listed_in(sections.get(LEAVE_OUT, []), BULLETED)]
    return Index(true_or_false(text, FILLED) is True, areas, left_out)


def row_of(cells):
    need, use, path, trap = cells
    return Row(need, bare(use), bare(path), trap)


def read_rows(text):
    return [row_of(cells) for cells in table_rows(without_examples(text), ROW_COLUMNS)]


# A folder is written with a slash at its end as often as without one, and git lists it without.
def path_in_git(path):
    return PurePosixPath(path).as_posix()


def named(row):
    if row.use:
        return "`{}`".format(row.use)
    return 'the row for "{}"'.format(row.need) if row.need else "a row with no name"


# --- the writing half --------------------------------------------------------

# Split at "\n" alone, so each line keeps its own ending and its place among the lines the reader counts.
WHOLE_LINE = re.compile(r"[^\n]*\n|[^\n]+")


class CannotWrite(Exception):
    pass


class Added(NamedTuple):
    area: str
    covers: str
    need: str
    trap: str


# `names` holds each use and path the Reusable has had, oldest first, so its row is found under any of them.
class NetChange(NamedTuple):
    names: tuple
    added: Added | None
    removed: bool


def one_line(text):
    return " ".join(text.split())


def plain(cell):
    return bare(one_line(cell))


def name_key(use, path):
    return plain(use), path_in_git(plain(path))


def same_reusable(row, name):
    return bool(row.path) and name_key(row.use, row.path) == name_key(*name)


def cell_of(text):
    return one_line(text).replace("|", "\\|")


def code_cell(text):
    held = cell_of(plain(text))
    return held if not held or "`" in held else "`{}`".format(held)


def table_line(cells):
    return "|" + "".join(" {} |".format(cell) if cell else " |" for cell in cells)


def row_line(added, name):
    use, path = name
    return table_line([cell_of(added.need), code_cell(use), code_cell(path), cell_of(added.trap)])


def with_line_below(text, at, line):
    lines = WHOLE_LINE.findall(text)
    if lines[at].endswith("\n"):
        lines.insert(at + 1, line + ("\r\n" if lines[at].endswith("\r\n") else "\n"))
    else:
        lines[at] += "\r\n" if "\r\n" in text else "\n"
        lines.insert(at + 1, line)
    return "".join(lines)


def row_at(text, name):
    return next((at for table in tables_in(without_examples(text), ROW_COLUMNS) for at, cells in table[1:]
                 if same_reusable(row_of(cells), name)), None)


def with_row(file, text, line):
    tables = tables_in(without_examples(text), ROW_COLUMNS)
    if not tables:
        raise CannotWrite("{} holds no table of Reusables".format(file))
    return with_line_below(text, tables[0][-1][0], line)


# Only the two cells change, so the need and the trap keep the team's own words and spacing.
def with_row_renamed(text, at, name):
    lines = WHOLE_LINE.findall(text)
    cells = UNESCAPED_PIPE.split(lines[at])
    first = 1 if lines[at].lstrip().startswith("|") else 0
    for place, held in enumerate(name, first + 1):
        ending = cells[place][len(cells[place].rstrip("\r\n")):]
        cells[place] = " {} {}".format(code_cell(held), ending)
    lines[at] = "|".join(cells)
    return "".join(lines)


def without_line(text, at):
    lines = WHOLE_LINE.findall(text)
    del lines[at]
    return "".join(lines)


def with_area(index, area):
    lines = without_examples(index)
    # Blanked outside the section and not cut, so a line keeps its number.
    inside = False
    for at, line in enumerate(lines):
        if line.startswith("## "):
            inside = line.strip() == AREAS
        elif not inside:
            lines[at] = ""
    tables = tables_in(lines, AREA_COLUMNS)
    if not tables:
        raise CannotWrite("{} holds no table of areas".format(INDEX_FILE))
    none_yet = next((at for at, line in enumerate(lines) if line.strip() == NO_AREA_YET), None)
    at = tables[0][-1][0]
    after = with_line_below(index, at, table_line(
        [cell_of(area.name), cell_of(area.covers), code_cell(area.file)]))
    return after if none_yet is None else without_line(after, none_yet + (1 if none_yet > at else 0))


def file_for(area):
    named_for = re.sub(r"[\W_]+", "-", area.lower()).strip("-")
    if not named_for:
        raise CannotWrite("the area {} gives no name for its file".format(area))
    return "{}/{}.md".format(AREAS_FOLDER, named_for)


def with_added(read, index, areas, added, name):
    called = plain(added.area)
    area = next((each for each in areas if plain(each.name).casefold() == called.casefold()), None)
    file = area.file if area else file_for(called)
    if not file:
        raise CannotWrite("the index names no file for the area {}".format(called))
    line = row_line(added, name)
    text = read(file)
    after = {}
    if text is None:
        after[file] = "# {}\n\n{}\n{}\n{}\n".format(
            called, table_line(column.capitalize() for column in ROW_COLUMNS), "|" + "---|" * len(ROW_COLUMNS), line)
    # A file the index does not name can hold the row, when a write stopped between the file and the index.
    elif row_at(text, name) is None:
        after[file] = with_row(file, text, line)
    if area is None:
        after[INDEX_FILE] = with_area(index, Area(called, added.covers, file))
    return after


def map_with(read, change):
    index = read(INDEX_FILE)
    if index is None:
        raise CannotWrite("{} is missing".format(INDEX_FILE))
    areas = read_index(index).areas
    held = {area.file: read(area.file) for area in areas if area.file}
    newest = change.names[-1]
    for name in reversed(change.names):
        for file, text in held.items():
            at = None if text is None else row_at(text, name)
            if at is None:
                continue
            if change.removed:
                return {file: without_line(text, at)}
            return {} if name == newest else {file: with_row_renamed(text, at, newest)}
    if change.removed:
        return {}
    if change.added is None:
        use, path = change.names[0]
        raise CannotWrite("no row of the map names `{}` at {}".format(plain(use), plain(path)))
    return with_added(read, index, areas, change.added, newest)
