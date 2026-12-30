"""Read Word files (.docx).

A Word file is a tree of XML elements. We walk through the tree ourselves, because the usual
functions of the library leave out text in text boxes, forms, footnotes and accepted changes.
"""

import logging
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import docx
from docx.document import Document
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from handbook_assistant.documents.sections import Outline, Section, describe_table
from handbook_assistant.errors import DocumentError

logger = logging.getLogger(__name__)

# A Word file is a zip archive. A tiny one can unpack to more than any computer can hold. No real
# document comes near these limits: the text of a long book needs about 10 MB.
MOST_PARTS = 5_000
MOST_TEXT_BYTES = 50_000_000
MOST_BYTES = 500_000_000  # with all pictures

PARAGRAPH, TABLE, ROW, CELL = qn("w:p"), qn("w:tbl"), qn("w:tr"), qn("w:tc")
MATH = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
TEXT = {qn("w:t"), f"{MATH}t"}
RUNS = (qn("w:r"), f"{MATH}r")
SYMBOL, FORMULA = qn("w:sym"), f"{MATH}oMath"
OTHER_SIGNS = {
    qn("w:tab"): " ",
    qn("w:br"): "\n",
    qn("w:cr"): "\n",
    qn("w:noBreakHyphen"): "-",
    SYMBOL: "[unknown sign]",  # its number only has a meaning in one special font
}
# In a formula, "1/2" must not become "12".
FORMULA_PARTS = {f"{MATH}num": "", f"{MATH}den": "/", f"{MATH}sup": "^", f"{MATH}sub": "_"}
# Text that was moved away, and the second copy of a text box for old versions of Word.
LEFT_OUT = {
    qn("w:moveFrom"),
    "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback",
}


def read_word(path: Path) -> list[Section]:
    """Return one section per heading. Word stores headings as styles, such as "Heading 2"."""
    try:
        _check_unpacked_size(path)
        document = docx.Document(str(path))
        notes = list(_notes(document))
        places = [document.element.body, *notes]
        hidden = _remove_hidden(document, places)
        sections = _read(document, notes)
        if any(True for place in places for _ in _find(place, SYMBOL, FORMULA)):
            logger.warning(
                "%s: it contains formulas or special signs, which we cannot read exactly. "
                "Check what search finds for them.",
                path.name,
            )
        if hidden:
            logger.warning("%s: it has hidden text, which we left out.", path.name)
        return sections
    except (DocumentError, OSError):
        raise  # these already say what is wrong, for example that we may not open the file
    except Exception:
        # Damaged files cause many kinds of errors in the library, without a common type.
        # A file with a password also ends here: from the outside, it is not a Word file.
        raise DocumentError(
            "It is damaged, protected with a password, or not a real Word file."
        ) from None


def _check_unpacked_size(path: Path) -> None:
    """Refuse a file that would fill our memory. The archive says the sizes before we unpack it."""
    with zipfile.ZipFile(path) as archive:
        parts = archive.infolist()
    text = sum(part.file_size for part in parts if part.filename.endswith((".xml", ".rels")))
    if (
        len(parts) > MOST_PARTS
        or text > MOST_TEXT_BYTES
        or sum(part.file_size for part in parts) > MOST_BYTES
        # Word uses only these two. For others, Python does not stop at the size that they claim.
        or any(
            part.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for part in parts
        )
    ):
        raise DocumentError("It would become far too large when we unpack it.")


def _remove_hidden(document: Document, places: list[Any]) -> bool:
    """Remove text that Word does not show, and say if there was some.

    Somebody may have hidden an order to the model there. White letters stay, because they are
    normal on a dark background.
    """
    styles = {style.get(qn("w:styleId")): style for style in document.styles.element}

    def is_hidden(run: Any) -> bool:
        """A run is a text with one look. The nearest place that says something decides."""
        paragraph = next(run.iterancestors(PARAGRAPH), None)
        choices = [_hides(run), _style_hides(run, "r", styles)]
        if paragraph is not None:
            choices.append(_style_hides(paragraph, "p", styles))
        return next((choice for choice in choices if choice is not None), False)

    # First find all, because we must not change the tree while we walk through it.
    hidden = [run for place in places for run in place.iter(*RUNS) if is_hidden(run)]
    for run in hidden:
        run.getparent().remove(run)
    return any(_text(run).strip() for run in hidden)


def _hides(element: Any) -> bool | None:
    """Return if this run or style hides its text. None: it does not say."""
    switch = element.find(f"{qn('w:rPr')}/{qn('w:vanish')}")
    return None if switch is None else switch.get(qn("w:val")) not in ("0", "false", "off")


def _style_hides(element: Any, kind: str, styles: dict[str, Any]) -> bool | None:
    """Do the same for the style of a run ("r") or a paragraph ("p"), and those it is based on."""
    name = element.find(f"{qn(f'w:{kind}Pr')}/{qn(f'w:{kind}Style')}")
    for _ in styles:  # never more steps than styles, in case two of them point to each other
        style = None if name is None else styles.get(name.get(qn("w:val")))
        if style is None:
            return None
        if (choice := _hides(style)) is not None:
            return choice
        name = style.find(qn("w:basedOn"))
    return None


def _read(document: Document, all_notes: list[Any]) -> list[Section]:
    outline = Outline()
    for item in _find(document.element.body, PARAGRAPH, TABLE):
        if item.tag == TABLE:
            for row in describe_table(_cells(item)):
                outline.add_text(row)
            continue
        text = _text(item).strip()
        styles = _styles(Paragraph(item, document))
        if any(style.startswith("toc ") for style in styles):
            continue  # the table of contents only repeats the headings
        level = _heading_level(styles)
        if text and level is not None:
            outline.add_heading(level, text)
        else:
            is_list = text and any(style.startswith("list") for style in styles)
            outline.add_text(f"- {text}" if is_list else text)

    paragraphs = (item for part in all_notes for item in _find(part, PARAGRAPH))
    notes = [note for paragraph in paragraphs if (note := _text(paragraph).strip())]
    if notes:
        outline.add_heading(1, "Notes")
        for note in notes:
            outline.add_text(note)
    return outline.sections


def _find(element: Any, *tags: str) -> Iterator[Any]:
    """Return the nearest elements of these kinds, also inside forms and accepted changes."""
    for child in element:
        if child.tag in tags:
            yield child
        elif child.tag not in LEFT_OUT:
            yield from _find(child, *tags)


def _text(element: Any) -> str:
    """Return all text inside an element, with text boxes and tables inside a cell."""
    if element.tag in LEFT_OUT:
        return ""
    if element.tag in TEXT:
        return element.text or ""
    if element.tag in OTHER_SIGNS:
        return OTHER_SIGNS[element.tag]
    text = "".join(_text(child) for child in element)
    if element.tag in FORMULA_PARTS:
        # "(a+b)/2" needs its brackets, and "10/2" does not.
        return FORMULA_PARTS[element.tag] + (text if re.fullmatch(r"\w*", text) else f"({text})")
    return f"\n{text}\n" if element.tag == PARAGRAPH else text


def _styles(paragraph: Paragraph) -> list[str]:
    """Return the name of the style, and of the styles it is based on."""
    names: list[str] = []
    style = paragraph.style
    # Companies make their own styles, such as "Our heading", based on "Heading 1".
    while style and (style.name or "").lower() not in names:
        names.append((style.name or "").lower())
        style = style.base_style
    return names


def _heading_level(styles: list[str]) -> int | None:
    """Return 0 for the title, 1 for a chapter and so on, or None for normal text."""
    for style in styles:
        if style == "title":
            return 0
        if heading := re.fullmatch(r"heading (\d)", style):
            return int(heading[1])
    return None


def _cells(table: Any) -> list[list[str]]:
    """Return the text of all cells, each one in its right column."""
    rows: list[list[str]] = []
    for row in _find(table, ROW):
        cells = [""] * row.grid_before  # a row may start further to the right
        for cell in _find(row, CELL):
            if cell.vMerge == "continue" and rows and len(cells) < len(rows[-1]):
                text = rows[-1][len(cells)]  # one cell over several rows counts for each row
            else:
                text = _text(cell)
            # A cell over several columns keeps their places, so that the next ones stay right.
            cells += [text] + [""] * (cell.grid_span - 1)
        rows.append(cells)
    return rows


def _notes(document: Document) -> Iterator[Any]:
    """Return the footnotes and the endnotes. Word keeps them in separate parts of the file."""
    for relation in document.part.rels.values():
        if relation.reltype.endswith(("/footnotes", "/endnotes")):
            yield parse_xml(relation.target_part.blob)
