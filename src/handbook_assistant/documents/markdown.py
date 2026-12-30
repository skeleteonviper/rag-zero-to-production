"""Read Markdown files, where "# " starts the title and "## " starts a section."""

import logging
import re
from pathlib import Path

from handbook_assistant.documents.plain_text import read_utf8
from handbook_assistant.documents.sections import Outline, Section, describe_table
from handbook_assistant.errors import DocumentError

HEADING = re.compile(r"(##?)\s+(.+?)(?:\s+#+)?\s*")  # "## Food ##" is written by some programs
LIST_ITEM = re.compile(r"\s*([-*+]|\d+[.)])\s")
# The first and last line of an example with code. The first one may name the language.
# It can stand in a list: "2. ```bash".
FENCE = re.compile(r"\s*(?P<item>(?:[-*+]|\d+[.)])\s+)?(?P<signs>`{3,}|~{3,})(?P<language>[^`]*)")
# A definition of a link to nowhere. People use it as a comment: "[//]: # (Do not forget Tom)".
# Each part of it can stand in the next line. Without brackets or quotes, a person sees the text.
NEXT_LINE = r"\n(?![ \t]*\n)(?![^\[\n]{0,20}\[[^\]\n]*\]:)"  # not empty, and no new definition
LINK_AS_COMMENT = re.compile(
    r"^(?:[ >*+-]|\d{1,9}[.)] ){0,20}\[[^\]\n]*\]:[ \t]*(?:\n[ \t>]*)?(?:#|<#?>)"
    r"(?:[ \t]+|[ \t]*\n[ \t>]*)"
    rf"(?:\((?:[^)\\\n]|\\.|{NEXT_LINE})*\)"
    rf"|\"(?:[^\"\\\n]|\\.|{NEXT_LINE})*\""
    rf"|'(?:[^'\\\n]|\\.|{NEXT_LINE})*')[ \t]*$",
    re.MULTILINE,
)
HIDING_HTML = re.compile(
    r"<[a-z][^<>]{0,300}?(?:\shidden(?=[\s=>/])|display\s*:\s*none)", re.IGNORECASE
)

logger = logging.getLogger(__name__)


def read_markdown(path: Path) -> list[Section]:
    """Return one section per heading. Deeper headings, such as "### ", stay in the text."""
    text = read_utf8(path)
    shown = _without_comments(text)
    if shown != text:
        logger.warning("%s: it has hidden comments, which we left out.", path.name)
    if HIDING_HTML.search(shown):
        logger.warning("%s: it has HTML that hides text. We read this text too.", path.name)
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


def _without_comments(text: str) -> str:
    """Leave out what nobody sees when the page is shown, because it could be an order to the model.

    We do this in examples with code too. There, a person does see a comment. But it is hard to
    say for certain what is an example, and an attacker would use every mistake.
    """
    before, *parts = text.split("<!--")
    shown = [before]
    is_open = False
    for part in parts:
        _, end, after = part.partition("-->")
        is_open = not end
        shown.append(after)
    if is_open:
        raise DocumentError(
            'It has a comment that starts with "<!--" and never ends. Nobody can see the text '
            'after it. Add "-->" or remove the start.'
        )
    return LINK_AS_COMMENT.sub("", "".join(shown))


def _lines(text: str) -> list[tuple[re.Match[str] | None, bool, str]]:
    """Return each line, and say if it is a heading or part of an example with code."""
    lines = []
    fence = ""  # inside an example, "# " starts a comment and not a heading
    is_in_list = False
    for line in text.splitlines():
        if is_in_list and HEADING.fullmatch(line):
            fence = ""  # a line that is not indented ends the list, and the example in it
        mark = FENCE.fullmatch(line)
        is_code = bool(fence or (mark and not mark["item"]))
        if mark and not fence:
            fence, is_in_list = mark["signs"], bool(mark["item"])
        elif (
            mark
            and not mark["item"]
            and mark["signs"].startswith(fence)
            and not mark["language"].strip()
        ):
            fence = ""  # the last line has at least as many signs as the first one
        lines.append((None if is_code else HEADING.fullmatch(line), is_code, line))
    return lines


def _cells(lines: list[str]) -> list[list[str]]:
    """Return the cells of a table, without the line of dashes below the first row."""
    rows = [re.split(r"(?<!\\)\|", line.strip().strip("|")) for line in lines]
    return [row for row in rows if not all(re.fullmatch(r"\s*:?-+:?\s*", cell) for cell in row)]
