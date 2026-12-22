import pytest

from reuse_map.changed_rows import changed_rows

DATES_FILE = "docs/skillworks/reuse/dates.md"
FORMS_FILE = "docs/skillworks/reuse/forms.md"

DATES = "| Show a date | `LocalDate` | `src/local-date.ts` | |"
FORM = "| Lay out a form | `Form` | `src/form.ts` | |"


def reuse_map(dates=(), forms=()):
    held = {
        "docs/skillworks/reuse.md": "## Areas\n\n| Area | What it covers | File |\n|---|---|---|\n"
                                    "| Dates | Dates | `{}` |\n| Forms | Forms | `{}` |\n".format(DATES_FILE, FORMS_FILE),
        DATES_FILE: table(dates), FORMS_FILE: table(forms)}
    return held.get


def table(rows):
    return "| Need | Use | Path | Trap |\n|---|---|---|---|\n" + "".join(row + "\n" for row in rows)


def test_a_map_written_the_same_has_no_change():
    assert changed_rows(reuse_map([DATES], [FORM]), reuse_map([DATES], [FORM])) == []


def test_a_row_that_only_moves_to_another_area_is_no_change():
    assert changed_rows(reuse_map([FORM]), reuse_map([], [FORM])) == []


@pytest.mark.parametrize("after, said", [
    (DATES.replace("| |", "| UTC only. |"), "changed `LocalDate` in " + DATES_FILE),
    (DATES.replace("src/", "src/dates/"), "changed `LocalDate` in {}, now at src/dates/local-date.ts".format(DATES_FILE)),
    (DATES.replace("LocalDate", "ZonedDate"), "changed `LocalDate` to `ZonedDate` in " + DATES_FILE),
])
def test_a_row_changed_in_place_is_one_change_and_not_a_removal_and_an_addition(after, said):
    assert changed_rows(reuse_map([DATES]), reuse_map([after])) == [said]


def test_a_reusable_that_keeps_its_name_is_matched_before_one_that_takes_its_path():
    moved = DATES.replace("src/local-date.ts", "src/dates/local-date.ts")
    takes_the_path = "| Show a day | `Day` | `src/local-date.ts` | |"

    assert changed_rows(reuse_map([DATES]), reuse_map([takes_the_path, moved])) == [
        "added `Day` to {}, at src/local-date.ts".format(DATES_FILE),
        "changed `LocalDate` in {}, now at src/dates/local-date.ts".format(DATES_FILE)]


def test_every_row_of_a_first_map_is_an_addition():
    assert changed_rows(lambda path: None, reuse_map([DATES])) == [
        "added `LocalDate` to {}, at src/local-date.ts".format(DATES_FILE)]
