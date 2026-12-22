import json

import pytest

from reuse_map.change_file import read_changes, said_of

ADDED = {"kind": "added", "area": "Dates", "covers": "Showing dates", "need": "Show a date", "use": "LocalDate",
         "path": "src/local-date.ts", "trap": "UTC | only"}
MOVED = {"kind": "moved", "old-use": "Form", "old-path": "src/form.ts", "use": "Form", "path": "src/forms/form.ts"}
REMOVED = {"kind": "removed", "use": "OldForm", "path": "src/old-form.ts"}


def file_of(*changes):
    return json.dumps({"changes": changes})


def test_each_kind_of_change_is_read_with_all_it_says():
    assert read_changes(file_of(ADDED, MOVED, REMOVED)) == ([ADDED, MOVED, REMOVED], [])


def test_a_file_with_an_empty_list_holds_no_change_and_no_fault():
    assert read_changes(file_of()) == ([], [])


def test_an_added_row_may_leave_out_its_trap_and_what_its_area_covers():
    bare = {key: ADDED[key] for key in ("kind", "area", "need", "use", "path")}

    assert read_changes(file_of(bare)) == ([bare], [])


@pytest.mark.parametrize("change, fault", [
    ("LocalDate", "it is not an object"),
    ({"use": "LocalDate"}, "its kind is not added, moved or removed"),
    ({**REMOVED, "kind": ["removed"]}, "its kind is not added, moved or removed"),
    ({**ADDED, "area": " "}, 'it names no "area"'),
    ({**ADDED, "trap": 3}, 'its "trap" is not text'),
    ({**MOVED, "old-path": None}, 'it names no "old-path"'),
])
def test_a_change_that_cannot_be_read_is_a_fault_and_the_others_are_kept(change, fault):
    assert read_changes(file_of(change, REMOVED)) == ([REMOVED], ["change 1: " + fault])


@pytest.mark.parametrize("text", ["[]", '{"changes": {}}', "3"])
def test_a_file_with_no_list_of_changes_is_one_fault(text):
    assert read_changes(text) == ([], ['it holds no "changes" list'])


@pytest.mark.parametrize("change, said", [
    (MOVED, "changed `Form`, now at src/forms/form.ts"),
    ({**MOVED, "use": "Sheet", "path": "src/form.ts"}, "changed `Form` to `Sheet`"),
])
def test_a_moved_row_says_only_what_changed(change, said):
    assert said_of(change) == said
