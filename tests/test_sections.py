"""Step 1: tables, written so that every row makes sense alone."""

import pytest

from handbook_assistant.documents.sections import describe_table


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([["City", "Limit"], ["Oslo", "190"]], ["City: Oslo; Limit: 190"]),
        # The corner of a plan is often empty.
        ([["", "Mon", "Tue"], ["Lunch", "", "Rice"]], ["Lunch; Tue: Rice"]),
        # A title over the whole table.
        (
            [["Hotels", ""], ["City", "Limit"], ["Oslo", "190"]],
            ["Hotels", "City: Oslo; Limit: 190"],
        ),
        # A row that is longer than the first one.
        (
            [["City", "Limit"], ["Oslo", "190", "Book early"]],
            ["City: Oslo; Limit: 190; Book early"],
        ),
        ([["Only one", "row"]], ["Only one | row"]),
        ([], []),
    ],
)
def test_no_cell_is_lost(rows: list[list[str]], expected: list[str]) -> None:
    assert describe_table(rows) == expected
