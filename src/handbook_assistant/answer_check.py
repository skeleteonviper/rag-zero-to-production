"""Check what the model wrote before a person reads it.

A model can sound sure and still be wrong. These checks need no second model, always give the
same result, and take no time. They cannot prove that an answer is right. They hide answers that
name no real source, contradict themselves or invent an address, and they point out numbers from
nowhere.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from uuid import UUID

from handbook_assistant.contacts import new_contacts
from handbook_assistant.documents import Chunk
from handbook_assistant.prompt import NOT_FOUND
from handbook_assistant.visible import visible_text

# What we say when we do not show the answer. It must be true for every possible reason.
UNCONFIRMED = (
    "I am not sure about the answer, so I do not show it. Please read the closest pages yourself."
)

# Source numbers as different models write them: [1], [1, 2], [1-3], [Source 2], [1 and 2] or
# 【2†source】. "\u2013" is a long dash. The start "(?<!\s)" keeps this fast when a
# model writes thousands of blanks.
CITATION = re.compile(
    r"""(?<!\s)(?P<space>\s*)\\?[\[【]\s*
    (?P<numbers>(?:sources?:?\s*)?\d{1,3}(?:\s*(?:,\s*and|[,;&\u2013-]|and)\s*(?:sources?\s*)?\d{1,3})*)
    (?:†[^\[\]【】\n]*|\s*)\\?[\]】]""",
    re.IGNORECASE | re.VERBOSE,
)

# 24, 0.38, 2,500, 2 500 or 10:00.
NUMBER = re.compile(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d)|\d+(?:[.,:]\d+)*")
# The number of a line in a list: "2. Ask your manager".
LIST_NUMBER = re.compile(r"^[ \t*-]*\d+[.)]\**\s", re.MULTILINE)
# fmt: off
WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
         "twelve"]
# fmt: on


class Outcome(StrEnum):
    """What came out of a question."""

    ANSWERED = "answered"
    NOT_FOUND = "not found"
    UNCONFIRMED = "unconfirmed"
    PROPOSED = "proposed"  # we have prepared something, and the person decides
    UNAVAILABLE = "unavailable"  # a model does not work, so there are only pages


@dataclass(frozen=True)
class Source:
    """A piece of the handbook, with the number that the answer uses for it."""

    number: int
    chunk: Chunk


@dataclass(frozen=True)
class Proposal:
    """A ticket that a model has prepared. It does not exist until the person creates it."""

    id: UUID  # the ticket gets this one, so that a second click cannot make a second ticket
    title: str
    description: str


@dataclass(frozen=True)
class LeaveProposal:
    """A request for leave that a model has prepared. An empty day is for the person to fill in."""

    id: UUID
    first_day: date | None
    last_day: date | None


@dataclass(frozen=True)
class Answer:
    """What we tell the person."""

    text: str
    outcome: Outcome
    # The pieces that the answer names. When we show no answer: the closest ones we found.
    sources: list[Source] = field(default_factory=list)
    # Numbers that are neither in these sources nor in the question. A person should check them.
    unknown_numbers: list[str] = field(default_factory=list)
    # True when the model also named a source that does not exist.
    names_missing_source: bool = False
    # Every web address, e-mail address and phone number in the answer. A document can hold a
    # false one.
    contacts: list[str] = field(default_factory=list)
    # Only with the outcome PROPOSED, and only one of them.
    proposal: Proposal | None = None
    leave: LeaveProposal | None = None
    # True when only a part of the search worked. Then a better page may be missing.
    is_limited: bool = False
    # What the model really wrote. For finding mistakes, not for the person.
    model_text: str = ""


def check_answer(question: str, model_text: str, chunks: list[Chunk]) -> Answer:
    """Turn the text of the model into an answer that we can stand behind."""
    model_text = visible_text(model_text)
    sources = [Source(number, chunk) for number, chunk in enumerate(chunks, 1)]
    named = {number for found in CITATION.finditer(model_text) for number in _numbers_in(found)}
    cited = [source for source in sources if source.number in named]
    words = " ".join(remove_citations(model_text).lower().split())
    not_found = NOT_FOUND.lower().rstrip(".")
    says_not_found = not_found in words

    # A source number behind the sentence alone means nothing: "I could not find that [1]."
    if says_not_found and (not cited or words.rstrip(" .") == not_found):
        return Answer(NOT_FOUND, Outcome.NOT_FOUND, sources, model_text=model_text)
    # An answer with sources that also says "I could not find that" contradicts itself. We cannot
    # know which half is true. And an answer needs a real source, and more than only a source.
    has_words = re.search(r"\w", words)
    if says_not_found or not cited or not has_words:
        return Answer(UNCONFIRMED, Outcome.UNCONFIRMED, sources, model_text=model_text)

    # An invented address or phone number may belong to anybody, also to a thief. So here we are
    # strict.
    shown = remove_citations(model_text)
    read = "\n".join([question, *(source.chunk.text for source in cited)])
    pages = "\n".join(source.chunk.source for source in cited)
    if new_contacts(shown, f"{read}\n{pages}"):
        return Answer(UNCONFIRMED, Outcome.UNCONFIRMED, sources, model_text=model_text)

    return Answer(
        CITATION.sub(lambda found: _keep_real_sources(found, len(sources)), model_text).strip(),
        Outcome.ANSWERED,
        cited,
        # Repeating a number from the question is fine: "Yes, 45 hours are too many."
        unknown_numbers(shown, read),
        names_missing_source=len(cited) < len(named),
        contacts=new_contacts(shown, pages),  # "it-help.md" is only the name of a page
        model_text=model_text,
    )


def remove_citations(text: str) -> str:
    """Return the text without source numbers: the "3" in "[3]" is not a fact."""
    return CITATION.sub("", text)


def unknown_numbers(text: str, read: str) -> list[str]:
    """Return the numbers in a text that are not in what its writer has read."""
    known = _known_numbers(read)
    used = NUMBER.findall(LIST_NUMBER.sub("", text))
    return [number for number in dict.fromkeys(used) if _plain(number) not in known]


def _numbers_in(citation: re.Match[str]) -> list[int]:
    """Return the source numbers in one pair of brackets, each once. "1-3" means 1, 2 and 3."""
    numbers: list[int] = []
    for first, last in re.findall(r"(\d+)(?:\s*[\u2013-]\s*(\d+))?", citation["numbers"]):
        numbers.extend(range(int(first), int(last or first) + 1))
    return list(dict.fromkeys(numbers))


def _keep_real_sources(citation: re.Match[str], count: int) -> str:
    """Write a citation again, like [1][2], without the sources that do not exist."""
    real = [number for number in _numbers_in(citation) if 1 <= number <= count]
    return citation["space"] + "".join(f"[{number}]" for number in real) if real else ""


def _known_numbers(text: str) -> set[str]:
    """Return the numbers in a text, also in the other ways that people write them."""
    known = {_plain(number) for number in NUMBER.findall(text)}
    known |= {number.split(":")[0] for number in known if ":" in number}  # 10:00 is "10 o'clock"
    known |= {number[2:].lstrip("0") for number in known if number.startswith("0.")}  # "38 cents"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return known | {str(value) for value, word in enumerate(WORDS, 1) if word in words}


def _plain(number: str) -> str:
    """Write a number in one way only: 2,500 and 2 500 become 2500, and 0,38 becomes 0.38."""
    if ":" in number:
        return number.lstrip("0")
    number = re.sub(r"[.,]00$", "", number)
    if re.fullmatch(r"[1-9]\d{0,2}(?:[., \u00a0\u202f]\d{3})+", number):
        return re.sub(r"\D", "", number)
    return number.replace(",", ".")
