"""Read Word files (.docx)."""

import re
from pathlib import Path
from zipfile import BadZipFile

import docx
from docx.opc.exceptions import OpcError
from docx.table import Table

from handbook_assistant.documents.sections import Outline, Section, describe_table
from handbook_assistant.errors import DocumentError


def read_word(path: Path) -> list[Section]:
    """Return one section per heading. Word stores headings as styles, such as "Heading 2"."""
    try:
        document = docx.Document(str(path))
    except (OpcError, BadZipFile, KeyError, ValueError):
        # A file with a password also ends here: from the outside, it is not a Word file.
        raise DocumentError(
            "It is damaged, protected with a password, or not a real Word file."
        ) from None

    outline = Outline()
    for item in document.iter_inner_content():
        if isinstance(item, Table):
            for row in describe_table(_cells(item)):
                outline.add_text(row)
            continue
        style = (item.style.name or "") if item.style else ""
        heading = re.fullmatch(r"heading (\d)", style, re.IGNORECASE)
        if item.text.strip() and (heading or style == "Title"):
            outline.add_heading(int(heading[1]) if heading else 0, item.text.strip())
        else:
            outline.add_text(f"- {item.text}" if style.startswith("List") else item.text)
    return outline.sections


def _cells(table: Table) -> list[list[str]]:
    """Read the text of all cells."""
    rows = []
    for row in table.rows:
        # A merged cell appears once for every column it covers, but we keep it only once.
        different = {id(cell._tc): cell for cell in row.cells}
        rows.append([cell.text for cell in different.values()])
    return rows
