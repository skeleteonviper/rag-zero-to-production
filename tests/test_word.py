"""Step 1: reading Word files."""

from pathlib import Path

import docx
import pytest

from handbook_assistant.documents.sections import Block, Section
from handbook_assistant.documents.word import read_word
from handbook_assistant.errors import DocumentError


def test_headings_lists_and_tables_are_read_in_order(tmp_path: Path) -> None:
    document = docx.Document()
    document.add_heading("Office guide", 0)
    document.add_heading("Food", 1)
    document.add_heading("Lunch", 2)
    document.add_paragraph("We offer:")
    document.add_paragraph("soup", style="List Bullet")
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip(table._cells, ("Day", "Dish", "Monday", "Rice"), strict=True):
        cell.text = text
    document.add_paragraph("")
    document.add_heading("Travel", 1)
    document.add_paragraph("Take the train.")
    document.save(str(tmp_path / "a.docx"))

    assert [section for section in read_word(tmp_path / "a.docx") if section.blocks] == [
        Section(
            "Food > Lunch", [Block("We offer:"), Block("- soup"), Block("Day: Monday; Dish: Rice")]
        ),
        Section("Travel", [Block("Take the train.")]),
    ]


def test_merged_cells_are_not_repeated(tmp_path: Path) -> None:
    document = docx.Document()
    table = document.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Closed in August"
    table.cell(0, 2).text = "Yes"
    document.save(str(tmp_path / "a.docx"))
    (block,) = read_word(tmp_path / "a.docx")[0].blocks
    assert block.text == "Closed in August | Yes"


@pytest.mark.parametrize("content", [b"", b"This is not a Word file."])
def test_damaged_files_are_explained(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "a.docx"
    path.write_bytes(content)
    with pytest.raises(DocumentError, match="not a real Word file"):
        read_word(path)
