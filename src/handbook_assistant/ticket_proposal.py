"""Prepare a ticket for the IT desk when a person asks for one.

A model that can act is more dangerous than one that only talks. Two rules keep this safe:

- The model only prepares a ticket. The person checks it, and nothing happens until they press the
  button. No other code creates a ticket.
- The model that prepares it sees only what the person has typed: no document, and no earlier
  answer. So a text that somebody has hidden in the handbook cannot make it do anything.
"""

import logging
import re
import unicodedata
from collections.abc import Collection, Sequence
from uuid import uuid4

from handbook_assistant.answer_check import Answer, Outcome, Proposal, Source, unknown_numbers
from handbook_assistant.chat_model import ChatModel, Tool
from handbook_assistant.contacts import new_contacts
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import ModelError, ModelUnavailableError
from handbook_assistant.follow_up import WITH_DIGITS
from handbook_assistant.prompt import one_line
from handbook_assistant.visible import visible_text

log = logging.getLogger(__name__)

# How many earlier messages the model reads, for "Please open a ticket for that".
MESSAGES_TO_READ = 3

LONGEST_TITLE = 120
LONGEST_DESCRIPTION = 4000

# It must stay true in the conversation after the person has created the ticket.
PREPARED = "I have prepared a ticket for the IT desk. Nothing is sent until you create it."

TICKET = Tool(
    name="create_ticket",
    description="Prepare a ticket for the IT desk. The employee checks it before it is sent.",
    fields={
        "title": "The problem in a few words",
        "description": "What happened, with every detail that the employee gave, and nothing else",
    },
)


def propose_ticket(
    model: ChatModel, words: Collection[str], message: str, earlier: Sequence[str]
) -> Proposal | None:
    """Return a ticket when the person asks for one, or None.

    "Earlier" holds the messages that this person has typed before, oldest first.
    """
    # Asking the model takes time, so ordinary questions do not wait for it.
    if not may_want_ticket(words, message):
        return None
    earlier = earlier[-MESSAGES_TO_READ:]
    try:
        written = model.use_tool(_build_prompt(message, earlier), TICKET)
    except ModelUnavailableError:
        raise  # the person would wait a second time, and also get no answer
    except ModelError as error:
        # The person still gets an answer, and a button to write the ticket.
        log.warning(
            "No ticket could be prepared: %s If answers work, this model may not know tools. "
            "See MODEL_REASONING_EFFORT.",
            error,
        )
        return None
    if written is None:
        return None
    typed = "\n".join([*earlier, message])
    return Proposal(
        id=uuid4(),
        title=_checked(one_line(written.get("title", "")), typed, one_line(message), LONGEST_TITLE),
        description=_checked(written.get("description", ""), typed, typed, LONGEST_DESCRIPTION),
    )


def show_proposal(proposal: Proposal, chunks: Sequence[Chunk]) -> Answer:
    """Turn a prepared ticket into an answer. Perhaps one of the closest pages helps already."""
    sources = [Source(number, chunk) for number, chunk in enumerate(chunks, 1)]
    return Answer(PREPARED, Outcome.PROPOSED, sources, proposal=proposal)


def may_want_ticket(words: Collection[str], message: str) -> bool:
    """Is one of the words of TICKET_WORDS in the message?"""
    return has_word(words, message)


def has_word(words: Collection[str], message: str) -> bool:
    """Is one of the words in the message? "report" also finds "reporting", but not "airport"."""
    text = one_line(message.replace("-", " "))  # "IT-desk" is the same as "IT desk"
    wanted = [re.escape(word.replace("-", " ")) for word in words]
    return any(re.search(rf"\b{word}", text, re.IGNORECASE) for word in wanted)


def _checked(written: str, typed: str, own_words: str, longest: int) -> str:
    """Take the text of the model, or the person's own words when the model has added something."""
    text = visible_text(written).strip()
    if not text or _adds_something(text, typed):
        text = own_words
    if len(text) <= longest:
        return text
    # Leave out the last word, which may be cut: "VPN-8" would be another error than "VPN-821".
    return f"{text[: longest - 1].rsplit(maxsplit=1)[0]}…"


def _adds_something(text: str, typed: str) -> bool:
    """Does the text have a number, a code or an address that the person has not typed?

    It would send the IT desk to the wrong place. We find the usual forms. "Room fourteen" or
    "evil dot net" can still pass, and then only the person can notice it.
    """
    # The same sign can be written in several ways, such as the 8 in a circle.
    text, typed = (unicodedata.normalize("NFKC", one) for one in (text, typed))
    # unknown_numbers() knows that "2 screens" are "two screens". But it was made for answers, and
    # leaves out the "846" in "846. Restart" and the letters in "VPN-846". So we look at codes too.
    for code in _codes(text) - _codes(typed):
        if unknown_numbers(code, typed) or not (code.isdecimal() or _has_code(typed, code)):
            return True
    return bool(
        unknown_numbers(text, typed) or new_contacts(text, typed) or _places(text) - _places(typed)
    )


def _codes(text: str) -> set[str]:
    return {code.casefold() for code in WITH_DIGITS.findall(text)}


def _has_code(typed: str, code: str) -> bool:
    """Is this code in the text? People also write "VPN 821" or "vpn821" for "VPN-821"."""
    parts = re.findall(r"\d+|[^\W\d]+", code)
    return bool(re.search(rf"(?<!\w){r'[\s-]*'.join(parts)}(?!\w)", typed, re.IGNORECASE))


def _places(text: str) -> set[str]:
    r"""Return each "anna@example" or "\\computer\folder", which new_contacts() does not find."""
    words = (word.strip(".,;:!?()\"'").casefold() for word in text.split())
    return {word for word in words if "@" in word or "\\\\" in word}


def _build_prompt(message: str, earlier: Sequence[str]) -> str:
    """Write the message for the model."""
    before = "\n".join(f"- {one_line(one)}" for one in earlier) or "(none)"
    # After a change, measure: uv run handbook evaluate --requests
    return (
        "Below is the last message of an employee to an assistant. Decide if the employee asks "
        "you to create a ticket for the IT desk now.\n"
        "- Call create_ticket only when the employee wants something to be sent, reported or "
        "written to the IT desk.\n"
        "- A question is not such a request, also when it is about tickets, about an error or "
        "about the IT desk. Then reply only with: NO\n"
        "- Write the ticket only with what the employee says. Take from the earlier messages "
        "what the last one refers to, and nothing else.\n\n"
        f"EARLIER MESSAGES\n{before}\n\nLAST MESSAGE\n{one_line(message)}"
    )
