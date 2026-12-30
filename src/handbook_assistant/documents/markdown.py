"""Read Markdown files, where "# " starts the title and "## " starts a section."""

import logging
import re
from pathlib import Path

from handbook_assistant.documents.plain_text import read_utf8
from handbook_assistant.documents.sections import Outline, Section, describe_table

HEADING = re.compile(r"(##?)\s+(.+?)(?:\s+#+)?\s*")  # "## Food ##" is written by some programs
LIST_ITEM = re.compile(r"\s*([-*+]|\d+[.)])\s")
# The first and last line of an example with code. The first one may name the language.
FENCE = re.compile(r"\s*(`{3,}|~{3,})([^`]*)")
# A comment: nobody sees it when the page is shown. In code, it is an example, and stays.
COMMENT = re.compile(
    r"(?P<code>^\s*(`{3,}|~{3,})[^`\n]*\n.*?(?:^\s*\2|\Z)|`[^`\n]+`)|<!--.*?-->",
    re.MULTILINE | re.DOTALL,
)

logger = logging.getLogger(__name__)


def read_markdown(path: Path) -> list[Section]:
    """Return one section per heading. Deeper headings, such as "### ", stay in the text."""
    text = read_utf8(path)
    shown = COMMENT.sub(lambda found: found["code"] or "", text)
    if shown != text:
        logger.warning("%s: it has hidden comments, which we left out.", path.name)
    lines = _lines(shown)
    # One "# " is the title of the document. If there are more, they are chapters.
    titles = sum(heading is not None and heading[1] == "#" for heading, _, _ in lines)
    first_level = 0 if titles <= 1 else 1

    outline = Outline()
    block: list[str] = []

    def finish_block() -> None:
        if block and all(line.lstrip().startswith("|") for line in block):
            for row in describe_table(_cells(block)):
                outline.add_text(row)
        else:
            outline.add_text("\n".join(block))
        block.clear()

    for heading, is_code, line in lines:
        if heading:
            finish_block()
            outline.add_heading(len(heading[1]) - 1 + first_level, heading[2])
            continue
        # An empty line, a list item, and the start or end of a table begin a new block.
        table_changes = bool(block) and line.lstrip().startswith("|") != block[
            -1
        ].lstrip().startswith("|")
        if not is_code and (not line.strip() or LIST_ITEM.match(line) or table_changes):
            finish_block()
        block.append(line)
    finish_block()
    return outline.sections


def _lines(text: str) -> list[tuple[re.Match[str] | None, bool, str]]:
    """Return each line, and say if it is a heading or part of an example with code."""
    lines = []
    fence = ""  # inside an example, "# " starts a comment and not a heading
    for line in text.splitlines():
        mark = FENCE.fullmatch(line)
        is_code = bool(fence or mark)
        if mark and not fence:
            fence = mark[1]
        elif mark and mark[1].startswith(fence) and not mark[2].strip():
            fence = ""  # the last line has at least as many signs as the first one
        lines.append((None if is_code else HEADING.fullmatch(line), is_code, line))
    return lines


def _cells(lines: list[str]) -> list[list[str]]:
    """Return the cells of a table, without the line of dashes below the first row."""
    rows = [re.split(r"(?<!\\)\|", line.strip().strip("|")) for line in lines]
    return [row for row in rows if not all(re.fullmatch(r"\s*:?-+:?\s*", cell) for cell in row)]
