import pytest

from conftest import ROOT
from reuse_map.reuse_map import Area, Row, read_index, read_rows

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
