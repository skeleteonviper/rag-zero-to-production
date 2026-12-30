"""Understand follow-up questions, such as "And for part-time staff?".

Such a question makes no sense alone, so search would find nothing useful. We let the model
complete it with the help of the conversation. After that, everything works as for any other
question, and the answer still comes only from the handbook, never from an earlier answer.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from handbook_assistant.answer_check import remove_citations
from handbook_assistant.chat_model import ChatModel
from handbook_assistant.contacts import new_contacts
from handbook_assistant.prompt import one_line

# How many earlier exchanges the model reads. People rarely refer to something older, and a
# longer text makes a small model slower and less exact.
EXCHANGES_TO_READ = 3

# A completed question is short. If the model writes more, it did something else.
LONGEST_QUESTION = 1000

# Numbers and codes: "30", "VPN-821" or "4pm". The start keeps this fast for very long words.
WITH_DIGITS = re.compile(r"(?<![\w-])[\w-]*\d[\w-]*")

QUOTATION_MARKS = ('"', "'", "\u201c", "\u201d")


@dataclass(frozen=True)
class Exchange:
    """A question and its answer."""

    question: str
    answer: str


def complete_question(model: ChatModel, earlier: Sequence[Exchange], question: str) -> str:
    """Return the question so that it makes sense without the conversation."""
    if not earlier:
        return question
    reply = model.reply(_build_prompt(earlier[-EXCHANGES_TO_READ:], question))
    completed = one_line(reply)
    # Some models put quotation marks around it.
    if completed[:1] in QUOTATION_MARKS and completed[-1:] in QUOTATION_MARKS:
        completed = completed[1:-1].strip()
    # A lost number or code changes the question: "PRT-71" once became "VPN-821". Then it is better
    # to search for what the person typed.
    lost = [part for part in WITH_DIGITS.findall(question) if not _contains(completed, part)]
    if lost or completed.split() == question.split() or len(completed) > LONGEST_QUESTION:
        return question
    # The page shows how we understood the question. Nobody has checked an address that comes from
    # an answer. The person already knows one that they have typed.
    typed = "\n".join([question, *(exchange.question for exchange in earlier)])
    if new_contacts(completed, typed):
        return question
    return completed or question


def _contains(text: str, part: str) -> bool:
    """Is this number or code in the text? "82" is not in "VPN-821", but "846" is in "VPN-846"."""
    return bool(re.search(rf"(?<!\d){re.escape(part)}(?!\d)", text, re.IGNORECASE))


def _build_prompt(earlier: Sequence[Exchange], question: str) -> str:
    """Write the message for the model."""
    conversation = "\n".join(
        f"Employee: {one_line(exchange.question)}\n"
        f"Assistant: {one_line(remove_citations(exchange.answer))}"
        for exchange in earlier
    )
    # After a change, measure: uv run handbook evaluate --follow-ups
    return (
        "Below is a conversation between an employee and an assistant, and the employee's last "
        "question. Turn the last question into one complete question that makes sense alone.\n"
        "- Keep what the employee asks now. Take from the conversation only what is missing, "
        "such as the topic, a name or a place.\n"
        "- If the last question starts another topic, or needs nothing from the conversation, "
        "copy it without any change.\n"
        "- Do not answer it, and add nothing that the employee did not mean. Reply only with "
        "the question.\n\n"
        f"CONVERSATION\n{conversation}\n\nLAST QUESTION\n{one_line(question)}"
    )
