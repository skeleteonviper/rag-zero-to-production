"""Step 1: tables, written so that every row makes sense alone."""

import pytest

from handbook_assistant.documents import sections
from handbook_assistant.documents.sections import describe_table
from handbook_assistant.errors import DocumentError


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


def test_a_table_cannot_grow_without_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """The names of the columns are repeated in every row, so a small file can become huge."""
    rows = [["a long name of a column"], *[["x"]] * 100]
    merged = [["a"], *[["a cell over many rows"]] * 100]
    assert len(describe_table(rows)) == 100
    monkeypatch.setattr(sections, "MOST_LETTERS", 1000)
    with pytest.raises(DocumentError, match="too much text"):
        describe_table(rows)
    copied: list[int] = []

    def note(letters: int, text: str) -> int:
        copied.append(len(text))
        return count(letters, text)

    count = sections._count
    monkeypatch.setattr(sections, "_count", note)
    with pytest.raises(DocumentError, match="too much text"):
        describe_table(merged)
    assert sum(copied) < 1100  # it stopped before it had copied all of them
