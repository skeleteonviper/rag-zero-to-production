"""Step 1: tables, written so that every row makes sense alone."""

from collections.abc import Iterator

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
    assert len(describe_table(rows)) == 100
    monkeypatch.setattr(sections, "MOST_LETTERS", 1000)
    with pytest.raises(DocumentError, match="too much text"):
        describe_table(rows)


def test_a_table_is_refused_before_all_of_it_is_copied(monkeypatch: pytest.MonkeyPatch) -> None:
    """One large cell over many rows is repeated in each of them, and fills the memory."""
    read = []

    class Rows(list[list[str]]):
        def __iter__(self) -> Iterator[list[str]]:
            for row in super().__iter__():
                read.append(row)
                yield row

    monkeypatch.setattr(sections, "MOST_LETTERS", 1000)
    with pytest.raises(DocumentError, match="too much text"):
        describe_table(Rows([["a"], *[["x" * 100]] * 500]))
    assert len(read) < 20
