"""Understand follow-up questions, such as "And for part-time staff?".

Such a question makes no sense alone, so search would find nothing useful. We let the model
complete it with the help of the conversation. After that, everything works as for any other
question, and the answer still comes only from the handbook, never from an earlier answer.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from handbook_assistant.answer_check import remove_citations
from handbook_assistant.chat_model import ChatModel

# How many earlier exchanges the model reads. People rarely refer to something older, and a
# longer text makes a small model slower and less exact.
EXCHANGES_TO_READ = 3

# A completed question is short. If the model writes more, it did something else.
LONGEST_QUESTION = 1000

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
    # One line, without the one character that the database refuses.
    completed = " ".join(reply.replace("\0", " ").split())
    # Some models put quotation marks around it.
    if completed[:1] in QUOTATION_MARKS and completed[-1:] in QUOTATION_MARKS:
        completed = completed[1:-1].strip()
    if completed.split() == question.split() or not 0 < len(completed) <= LONGEST_QUESTION:
        return question
    return completed


def _build_prompt(earlier: Sequence[Exchange], question: str) -> str:
    """Write the message for the model."""
    conversation = "\n".join(
        f"Employee: {exchange.question}\nAssistant: {remove_citations(exchange.answer)}"
        for exchange in earlier
    )
    # After a change, measure: uv run handbook evaluate --follow-ups
    return (
        "An employee talks with an assistant about the company rules. Write the employee's last "
        "question again, so that a person who did not read the conversation understands it.\n"
        "- Replace words such as it, that, there or he by what they mean in the conversation.\n"
        "- If a part of the question is missing, take it from the conversation.\n"
        "- If the question already makes sense alone, repeat it word for word.\n"
        "- Do not answer the question. Reply only with the question.\n\n"
        f"CONVERSATION\n{conversation}\n\nLAST QUESTION\n{question}"
    )
