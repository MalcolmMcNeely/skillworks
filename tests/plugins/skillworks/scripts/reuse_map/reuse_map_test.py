import pytest

from conftest import ROOT
from reuse_map.reuse_map import (Added, Area, CannotWrite, NetChange, Row, map_with, read_index,
                                 read_rows)

SEED = ROOT / "plugins" / "skillworks" / "skills" / "skillworks-setup" / "seeds" / "reuse.md"

HEADER = "| Need | Use | Path | Trap |\n|---|---|---|---|\n"

DATES = "| Show a date | `LocalDate` | `src/shared/local-date.ts` | It takes UTC only. |\n"
FORMS = "| Lay out a form | `Form` | `src/shared/forms/` | |\n"

LOCAL_DATE = Row("Show a date", "LocalDate", "src/shared/local-date.ts", "It takes UTC only.")
FORM = Row("Lay out a form", "Form", "src/shared/forms/", "")


def index(filled="true", areas="", left_out="This list is empty.\n"):
    return ("# Reuse map\n\n## Areas\n\n| Area | What it covers | File |\n|---|---|---|\n" + areas
            + "\n## Leave out\n\nThe parts that never go in the map.\n\n" + left_out
            + "\n## State\n\n```yaml\nfilled: " + filled + "\n```\n")


def test_each_row_is_read_in_its_order():
    assert read_rows("# Dates\n\n" + HEADER + DATES + FORMS) == [LOCAL_DATE, FORM]


@pytest.mark.parametrize("opens, closes", [("```markdown", "```"), ("~~~", "~~~"), ("````", "````")])
def test_a_row_in_a_code_fence_is_no_row(opens, closes):
    example = "{}\n{}{}{}\n\n".format(opens, HEADER, DATES, closes)

    assert read_rows(example + HEADER + FORMS) == [FORM]


def test_a_fence_shown_inside_a_longer_fence_does_not_end_it():
    assert read_rows("````\n```\n" + HEADER + DATES + "```\n" + HEADER + DATES + "````\n") == []


def test_text_and_other_tables_around_the_table_are_passed_over():
    other = "| Team | Owner |\n|---|---|\n| Web | Sam |\n\n"

    assert read_rows("Read this | first.\n\n" + other + HEADER + DATES + "Ask the web team.\n\n" + other) == [
        LOCAL_DATE]


def test_a_row_that_leaves_out_its_trap_has_an_empty_one():
    assert read_rows(HEADER + "| Lay out a form | `Form` | `src/shared/forms/` |\n") == [FORM]


def test_a_malformed_row_does_not_hide_the_rows_around_it():
    assert read_rows(HEADER + DATES + "| Send a mail | `Mailer`\n" + FORMS) == [
        LOCAL_DATE, Row("Send a mail", "Mailer", "", ""), FORM]


def test_a_row_that_lost_its_pipes_does_not_hide_the_rows_below_it():
    assert read_rows(HEADER + DATES + "Send a mail `Mailer`\n" + FORMS) == [LOCAL_DATE, FORM]


def test_a_heading_right_below_the_table_ends_it():
    assert read_rows(HEADER + DATES + "## Owners\n| Team | Owner |\n|---|---|\n| Web | Sam |\n") == [LOCAL_DATE]


def test_an_escaped_pipe_stays_in_its_cell():
    [row] = read_rows(HEADER + "| Join `a \\| b` | `Union` | `src/union.ts` | |\n")

    assert row == Row("Join `a | b`", "Union", "src/union.ts", "")


def test_a_file_with_windows_line_endings_is_read_the_same():
    assert read_rows((HEADER + DATES).replace("\n", "\r\n")) == [LOCAL_DATE]


def test_the_index_names_each_area_its_work_and_its_file():
    held = index(areas="| Dates | Showing a date | `docs/skillworks/reuse/dates.md` |\n")

    assert read_index(held).areas == [Area("Dates", "Showing a date", "docs/skillworks/reuse/dates.md")]


def test_the_index_names_each_part_to_leave_out():
    held = index(left_out="- `OldDatePicker`: we are\n  taking it away.\n- The old mailer.\n")

    assert read_index(held).left_out == ["`OldDatePicker`: we are taking it away.", "The old mailer."]


def test_a_filled_map_with_no_area_is_told_apart_from_an_unfilled_one():
    assert (read_index(index("true")).filled, read_index(index("false")).filled) == (True, False)


@pytest.mark.parametrize("held", ["", index("maybe"), "filled: true\n"])
def test_a_map_that_does_not_say_it_is_filled_is_not_filled(held):
    assert not read_index(held).filled


def test_the_seed_is_an_unfilled_map_with_no_area_and_nothing_left_out():
    assert read_index(SEED.read_text(encoding="utf-8")) == (False, [], [])


def test_the_example_row_in_the_seed_is_no_row():
    assert read_rows(SEED.read_text(encoding="utf-8")) == []


# --- the writing half --------------------------------------------------------

INDEX_FILE = "docs/skillworks/reuse.md"

DATES_FILE = "docs/skillworks/reuse/dates.md"

DATES_AREA = "| Dates | Showing a date | `docs/skillworks/reuse/dates.md` |\n"

EXAMPLE = "```markdown\n" + HEADER + DATES + "```\n\n"

# Text of every kind a team may keep around its rows, so a write that touches any of it shows.
AROUND = ("# Dates\n\nSam's notes,  with two spaces.\n\n" + EXAMPLE + HEADER, "Ask the web team.\n\n## Owners\n\n- Sam\n")

NEW_ROW = "| Pick a date | `DatePicker` | `src/date-picker.ts` | |\n"

PICKER = Added("Dates", "Showing a date", "Pick a date", "")


def adding(use="DatePicker", path="src/date-picker.ts", added=PICKER):
    return NetChange(((use, path),), added, False)


def moving(old, new):
    return NetChange((old, new), None, False)


def removing(use, path):
    return NetChange(((use, path),), None, True)


def written(dates, change, areas=DATES_AREA):
    held = {INDEX_FILE: index(areas=areas)}
    if dates is not None:
        held[DATES_FILE] = dates
    return map_with(held.get, change)


def test_a_new_row_goes_below_the_last_row_and_every_other_line_stays():
    before, after = AROUND

    assert written(before + DATES + after, adding()) == {DATES_FILE: before + DATES + NEW_ROW + after}


def test_a_new_row_goes_into_a_table_that_holds_none():
    before, after = AROUND

    assert written(before + "\n" + after, adding()) == {DATES_FILE: before + NEW_ROW + "\n" + after}


def test_a_moved_row_changes_only_its_use_and_its_path():
    before, after = AROUND
    row = "|Show a date  |  `LocalDate`|`src/shared/local-date.ts`| It takes \\| UTC.   |\n"

    assert written(before + row + FORMS + after, moving(
        ("LocalDate", "src/shared/local-date.ts"), ("ZonedDate", "src/dates/zoned.ts"))) == {
            DATES_FILE: before + "|Show a date  | `ZonedDate` | `src/dates/zoned.ts` | It takes \\| UTC.   |\n"
                        + FORMS + after}


def test_a_removed_row_goes_and_every_other_line_stays():
    before, after = AROUND

    assert written(before + DATES + FORMS + after, removing("LocalDate", "src/shared/local-date.ts")) == {
        DATES_FILE: before + FORMS + after}


@pytest.mark.parametrize("path", ["src/shared/forms", "src/shared/forms/", "./src/shared/forms"])
def test_a_folder_is_the_same_path_with_a_slash_at_its_end_and_without(path):
    assert written(HEADER + DATES + FORMS, removing("Form", path)) == {DATES_FILE: HEADER + DATES}


def test_a_file_with_windows_line_endings_keeps_them():
    held = (HEADER + DATES).replace("\n", "\r\n")

    assert written(held, adding()) == {DATES_FILE: held + NEW_ROW.replace("\n", "\r\n")}


def test_a_file_with_no_line_ending_at_its_end_gets_the_row_on_a_line_of_its_own():
    assert written((HEADER + DATES).rstrip("\n"), adding()) == {
        DATES_FILE: HEADER + DATES + NEW_ROW.rstrip("\n")}


def test_what_a_cell_holds_is_read_back_as_it_was_given():
    added = Added("Dates", "", "Join a | b\nand c", "Never `x | y`.")

    [row] = read_rows(written(HEADER, adding("A | B", "src/a.ts", added))[DATES_FILE])

    assert row == Row("Join a | b and c", "A | B", "src/a.ts", "Never `x | y`.")


def test_an_area_the_index_names_with_no_file_yet_gets_the_file_and_the_index_stays():
    assert written(None, adding()) == {DATES_FILE: "# Dates\n\n" + HEADER + NEW_ROW}


def test_an_area_the_index_does_not_name_gets_its_file_and_a_row_in_the_index():
    added = Added("Form fields", "Laying out a form", "Pick a date", "")

    assert written(None, adding(added=added)) == {
        "docs/skillworks/reuse/form-fields.md": "# Form fields\n\n" + HEADER + NEW_ROW,
        INDEX_FILE: index(areas=DATES_AREA
                          + "| Form fields | Laying out a form | `docs/skillworks/reuse/form-fields.md` |\n")}


def test_the_first_area_of_the_seed_takes_out_the_line_that_says_there_is_none_and_nothing_else():
    seed = SEED.read_text(encoding="utf-8")
    ruled = "| Area | What it covers | File |\n|---|---|---|\n"

    after = map_with({INDEX_FILE: seed}.get, adding())[INDEX_FILE]

    assert after == seed.replace(ruled, ruled + DATES_AREA).replace("This table names no area yet.\n", "")


def test_a_row_the_map_already_holds_is_not_added_again():
    assert written(HEADER + NEW_ROW, adding()) == {}


def test_a_move_the_map_already_holds_changes_nothing():
    assert written(HEADER + NEW_ROW, moving(("Old", "src/old.ts"), ("DatePicker", "src/date-picker.ts"))) == {}


def test_a_removal_of_a_row_that_is_gone_changes_nothing():
    assert written(HEADER + DATES, removing("Old", "src/old.ts")) == {}


@pytest.mark.parametrize("held, change, why", [
    ({}, adding(), "docs/skillworks/reuse.md is missing"),
    ({INDEX_FILE: "# Reuse map\n"}, adding(), "docs/skillworks/reuse.md holds no table of areas"),
    ({INDEX_FILE: index(areas=DATES_AREA), DATES_FILE: "# Dates\n"}, adding(),
     "docs/skillworks/reuse/dates.md holds no table of Reusables"),
    ({INDEX_FILE: index(areas="| Dates | Showing a date | |\n")}, adding(),
     "the index names no file for the area Dates"),
    ({INDEX_FILE: index()}, adding(added=Added("##", "", "Pick a date", "")), "the area ## gives no name for its file"),
    ({INDEX_FILE: index(areas=DATES_AREA), DATES_FILE: HEADER + DATES},
     moving(("Old", "src/old.ts"), ("New", "src/new.ts")),
     "no row of the map names `Old` at src/old.ts"),
])
def test_a_change_the_map_has_no_place_for_says_why(held, change, why):
    with pytest.raises(CannotWrite) as failed:
        map_with(held.get, change)

    assert str(failed.value) == why
