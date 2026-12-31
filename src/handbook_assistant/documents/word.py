"""Read Word files (.docx).

A Word file is a tree of XML elements. We walk through the tree ourselves, because the usual
functions of the library leave out text in text boxes, forms, footnotes and accepted changes.
"""

import logging
import re
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import Any, BinaryIO, Self

import docx
from docx.document import Document
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from handbook_assistant.documents.opening import open_document
from handbook_assistant.documents.sections import Outline, Section, describe_table
from handbook_assistant.errors import DocumentError

logger = logging.getLogger(__name__)

# A Word file is a zip archive. A tiny one can unpack to more than any computer can hold. No real
# document comes near these limits: the text of a long book needs about 10 MB.
MOST_PARTS = 5_000
MOST_TEXT_BYTES = 50_000_000
MOST_BYTES = 200_000_000  # with all pictures

WAYS_OF_PACKING = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".emf", ".wmf", ".svg")
NO_TEXT = (*PICTURES, ".webp", ".ttf", ".odttf", ".wav", ".mp3", ".mp4")

SMALLEST_LETTERS = 2  # in points. Nobody can read smaller ones
MOST_COLUMNS = 63  # Word has no wider tables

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
LEFT_OUT = {qn("w:moveFrom")}  # text that was moved away
VALUE, HIDDEN, OTHER_FILE = qn("w:val"), qn("w:hidden"), qn("w:altChunk")
COMPATIBILITY = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MICROSOFT = "http://schemas.microsoft.com/office"
KNOWN_BY_WORD = {
    f"{MICROSOFT}/word/2010/wordprocessingShape",
    f"{MICROSOFT}/word/2010/wordprocessingGroup",
    f"{MICROSOFT}/word/2010/wordprocessingCanvas",
    f"{MICROSOFT}/word/2010/wordml",
    f"{MICROSOFT}/word/2012/wordml",
    f"{MICROSOFT}/drawing/2010/main",
}


def read_word(path: Path) -> list[Section]:
    """Return one section per heading. Word stores headings as styles, such as "Heading 2"."""
    try:
        with open_document(path) as file:
            _check_unpacked_size(file)
            document = docx.Document(file)
        notes = list(_notes(document))
        places = [document.element, *(note for _, note in notes)]
        hidden = _remove_hidden(document, places)
        used_notes = [note for kind, part in notes for note in _used(document, kind, part)]
        sections = _read(document, used_notes)
        if any(True for place in places for _ in _find(place, SYMBOL, FORMULA)):
            logger.warning(
                "%s: it contains formulas or special signs, which we cannot read exactly. "
                "Check what search finds for them.",
                path.name,
            )
        if any(True for _ in _find(document.element, OTHER_FILE)):
            logger.warning("%s: it contains another document, which we cannot read.", path.name)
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


def _check_unpacked_size(file: BinaryIO) -> None:
    """Refuse a file that would fill our memory, before we unpack it.

    The archive itself says how large its parts are, and it could lie. Then the process ends in
    which we read documents, and not the whole application.
    """
    with zipfile.ZipFile(file) as archive:
        parts = archive.infolist()
        # Word uses only these two ways of packing.
        if any(part.compress_type not in WAYS_OF_PACKING for part in parts):
            raise DocumentError("It is packed in a way that Word does not use.")
        if (
            len(parts) > MOST_PARTS
            or sum(part.file_size for part in parts) > MOST_BYTES
            or sum(part.file_size for part in parts if _is_text(archive, part)) > MOST_TEXT_BYTES
        ):
            raise DocumentError("It would become far too large when we unpack it.")


def _is_text(archive: zipfile.ZipFile, part: zipfile.ZipInfo) -> bool:
    """A tree of elements needs much more memory than its text, so it has a lower limit."""
    if not part.filename.lower().endswith(NO_TEXT):
        return True
    with archive.open(part) as content:  # a text can also call itself "picture.png"
        return content.read(100).lstrip(b"\xef\xbb\xbf\xff\xfe\x00 \t\r\n").startswith(b"<")


def _remove_hidden(document: Document, places: list[Any]) -> bool:
    """Remove text that Word does not show, and say if there was some.

    Somebody may have hidden an order to the model there. White letters stay, because they are
    normal on a dark background.
    """
    is_hidden = _find_hidden_looks(document.styles.element)
    # First find all, because we must not change the tree while we walk through it.
    hidden = [run for place in places for run in place.iter(*RUNS) if is_hidden(run)]
    for place in places:
        hidden += [row for row in place.iter(ROW) if _is_on(row.find(f"{qn('w:trPr')}/{HIDDEN}"))]
        hidden += _unknown_parts(place)
    copies = [copy for place in places for copy in _second_versions(place)]
    # Only text that a person would miss is worth a warning, and not the same text again.
    has_text = any(_text(element).strip() for element in hidden) or any(
        (words := _text(copy).split()) and words != ([] if shown is None else _text(shown).split())
        for copy, shown in copies
    )
    for element in (*hidden, *(copy for copy, _ in copies)):
        if (parent := element.getparent()) is not None:  # it can be in the list twice
            parent.remove(element)
    return has_text


def _find_hidden_looks(all_styles: Any) -> Callable[[Any], bool]:
    """Return a function that says if a run is hidden. A run is a text with one look.

    The look comes from the run itself, from its style, from the style of its paragraph and from
    the normal look of the document. A style can be based on another one.
    """
    styles = {style.get(qn("w:styleId")): style for style in all_styles.iter(qn("w:style"))}
    normal = next(
        (
            name
            for name, style in styles.items()
            if style.get(qn("w:type")) == "paragraph" and _is_on(style, qn("w:default"))
        ),
        None,
    )
    whole_document = all_styles.find(f"{qn('w:docDefaults')}/{qn('w:rPrDefault')}")

    @cache
    def look_of_style(name: str | None) -> Look:
        look = Look()
        for _ in styles:  # never more steps than styles, in case two of them point to each other
            if (style := styles.get(name)) is None:
                break
            look = look.or_else(_look(style))
            based_on = style.find(qn("w:basedOn"))
            name = None if based_on is None else based_on.get(VALUE)
        return look

    def is_hidden(run: Any) -> bool:
        own = _look(run)
        letters = look_of_style(_style_name(run, "r"))
        paragraph = next(run.iterancestors(PARAGRAPH), None)
        around = look_of_style(None if paragraph is None else _style_name(paragraph, "p") or normal)
        default = Look() if whole_document is None else _look(whole_document)
        hides = own.hides
        if hides is None:
            # Two styles that both hide a text show it again. This is a rule of Word.
            hides = bool(default.hides) or bool(letters.hides) != bool(around.hides)
        size = own.or_else(letters).or_else(around).or_else(default).size
        return hides or (size is not None and size < SMALLEST_LETTERS)

    return is_hidden


@dataclass(frozen=True)
class Look:
    """What we need to know about the look of a text. None: this place does not say it."""

    hides: bool | None = None
    size: float | None = None  # in points

    def or_else(self, other: Self) -> Self:
        """Take from the other one what this one does not say."""
        return replace(
            self,
            hides=other.hides if self.hides is None else self.hides,
            size=other.size if self.size is None else self.size,
        )


def _look(element: Any) -> Look:
    look = element.find(qn("w:rPr"))
    if look is None:
        return Look()
    vanish, size = look.find(qn("w:vanish")), look.find(qn("w:sz"))
    half_points = "" if size is None else size.get(VALUE, "")
    return Look(
        None if vanish is None else _is_on(vanish),
        int(half_points) / 2 if re.fullmatch(r"[0-9]{1,4}", half_points) else None,
    )


def _is_on(switch: Any, name: str = VALUE) -> bool:
    """A switch without a value is on, but one that does not exist is off."""
    if switch is None:
        return False
    return switch.get(name, "true" if name == VALUE else "false") not in ("0", "false", "off")


def _style_name(element: Any, kind: str) -> str | None:
    """Return the style that a run ("r") or a paragraph ("p") names."""
    style = element.find(f"{qn(f'w:{kind}Pr')}/{qn(f'w:{kind}Style')}")
    return None if style is None else style.get(VALUE)


def _second_versions(place: Any) -> Iterator[tuple[Any, Any]]:
    """Return each part that Word does not use, with the one that it shows instead.

    New things, such as a text box, are in the file for a Word that knows them, and once more for
    all others.
    """
    for choice in place.iter(f"{COMPATIBILITY}AlternateContent"):
        shown = next(
            (
                option
                for option in choice
                if option.tag == f"{COMPATIBILITY}Choice"
                and all(
                    option.nsmap.get(name) in KNOWN_BY_WORD
                    for name in option.get("Requires", "?").split()
                )
            ),
            choice.find(f"{COMPATIBILITY}Fallback"),
        )
        yield from ((option, shown) for option in choice if option is not shown)


def _unknown_parts(place: Any) -> list[Any]:
    """Return what the file itself calls not important, and what Word does not know.

    Word leaves it out. An element names such kinds only for itself and for what is inside it. We
    leave them out everywhere, because Word would not show them in another place either.
    """
    kinds = {
        element.nsmap.get(name)
        for element in place.iter("*")
        for name in element.get(f"{COMPATIBILITY}Ignorable", "").split()
    } - {None, WORD, *KNOWN_BY_WORD}
    return [element for element in place.iter("*") if element.tag[1:].partition("}")[0] in kinds]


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

    paragraphs = (item for note in all_notes for item in _find(note, PARAGRAPH))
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
        cells = [""] * min(row.grid_before, MOST_COLUMNS)  # it may start further to the right
        for cell in _find(row, CELL):
            if cell.vMerge == "continue" and rows and len(cells) < len(rows[-1]):
                text = rows[-1][len(cells)]  # one cell over several rows counts for each row
            else:
                text = _text(cell)
            # A cell over several columns keeps their places, so that the next ones stay right.
            cells += [text] + [""] * (min(cell.grid_span, MOST_COLUMNS) - 1)
        rows.append(cells)
    return rows


def _notes(document: Document) -> Iterator[tuple[str, Any]]:
    """Return the footnotes and the endnotes. Word keeps them in separate parts of the file."""
    for relation in document.part.rels.values():
        for kind in ("footnote", "endnote"):
            if relation.reltype.endswith(f"/{kind}s"):
                yield kind, parse_xml(relation.target_part.blob)


def _used(document: Document, kind: str, notes: Any) -> list[Any]:
    """Return the notes that the text points to. Word does not show the others."""
    name = qn("w:id")
    used = {sign.get(name) for sign in document.element.iter(qn(f"w:{kind}Reference"))}
    return [note for note in notes if note.get(name) in used]
