"""The assistant: all four steps of RAG, in order."""

from collections.abc import Collection, Sequence
from datetime import date

from handbook_assistant.answer_check import (
    Answer,
    LeaveProposal,
    Outcome,
    Proposal,
    Source,
    check_answer,
)
from handbook_assistant.cache import Cache
from handbook_assistant.chat_model import ChatModel
from handbook_assistant.follow_up import Exchange, complete_question
from handbook_assistant.leave_proposal import propose_leave
from handbook_assistant.monitoring import step
from handbook_assistant.prompt import NOT_FOUND, build_prompt
from handbook_assistant.search import HandbookSearch, Match
from handbook_assistant.ticket_proposal import propose_ticket

# What a person reads while the answer model does not work.
UNAVAILABLE = "I cannot write an answer at the moment. Please ask again in a few minutes."
READ_YOURSELF = "These pages may already help you."


class HandbookAssistant:
    """Answers questions from the stored handbook. Step 1 happened before, at ingestion."""

    def __init__(self, search: HandbookSearch, model: ChatModel, search_limit: int) -> None:
        self._search = search
        self._model = model
        self._search_limit = search_limit

    def propose_ticket(
        self, words: Collection[str], message: str, earlier: Sequence[str]
    ) -> Proposal | None:
        """Before everything else: does the person want a ticket, and not an answer?"""
        return propose_ticket(self._model, words, message, earlier)

    def propose_leave(
        self, words: Collection[str], message: str, earlier: Sequence[str], today: date
    ) -> LeaveProposal | None:
        """The same for leave."""
        return propose_leave(self._model, words, message, earlier, today)

    def complete(self, earlier: Sequence[Exchange], question: str) -> str:
        """Before step 2: complete a follow-up question with the help of the conversation."""
        return complete_question(self._model, earlier, question)

    def search(self, question: str) -> list[Match]:
        """Step 2: find the pieces that fit the question best."""
        return self._search.search(question, self._search_limit)

    def answer(self, question: str, matches: list[Match], typed: str | None = None) -> Answer:
        """Steps 3 and 4: let the model answer from the pieces we found, then check it."""
        return write_answer(self._model, question, matches, typed)

    def ask(self, question: str, typed: str | None = None) -> Answer:
        """Run steps 2 to 4 and return the answer with its sources."""
        return self.answer(question, self.search(question), typed)


def write_answer(
    model: ChatModel,
    question: str,
    matches: list[Match],
    typed: str | None = None,
    cache: Cache[str] | None = None,
) -> Answer:
    """Steps 3 and 4 alone. They need no database, so the web API can free its connection first.

    For a completed question, "typed" is what the person really wrote. The check trusts the
    numbers in it, but not the numbers that a model has added.

    With a cache, the model does not write the same answer twice.
    """
    chunks = [match.chunk for match in matches]
    if not chunks:
        # Nothing to work with, so do not let the model guess.
        return Answer(NOT_FOUND, Outcome.NOT_FOUND)
    prompt = build_prompt(question, chunks)
    remembered = cache.get(prompt) if cache is not None else None
    if remembered is not None:
        # The check also looks at what this person has typed, so it can end in another way. If we
        # cannot confirm the answer, we ask the model again: it may do better this time.
        answer = check_answer(typed or question, remembered, chunks)
        if answer.outcome is not Outcome.UNCONFIRMED:
            return answer
    with step("answer"):
        reply = model.reply(prompt)
    if cache is not None:
        cache.put(prompt, reply)
    return check_answer(typed or question, reply, chunks)


def only_pages(matches: list[Match]) -> Answer:
    """Without the answer model, search still works. So show the pages that fit best."""
    sources = [Source(number, match.chunk) for number, match in enumerate(matches, 1)]
    text = f"{UNAVAILABLE} {READ_YOURSELF}" if sources else UNAVAILABLE
    return Answer(text, Outcome.UNAVAILABLE, sources)
