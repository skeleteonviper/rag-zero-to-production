"""The assistant: all four steps of RAG, in order."""

from dataclasses import dataclass

from handbook_assistant.chat_model import ChatModel
from handbook_assistant.chunk_store import Match
from handbook_assistant.documents import Chunk
from handbook_assistant.prompt import NOT_FOUND, build_prompt
from handbook_assistant.search import HandbookSearch


@dataclass(frozen=True)
class Answer:
    """What we tell the person, and the pieces it is based on."""

    text: str
    sources: list[Chunk]


class HandbookAssistant:
    """Answers questions from the stored handbook. Step 1 happened before, at ingestion."""

    def __init__(self, search: HandbookSearch, model: ChatModel, search_limit: int) -> None:
        self._search = search
        self._model = model
        self._search_limit = search_limit

    def search(self, question: str) -> list[Match]:
        """Step 2: find the pieces closest in meaning to the question."""
        return self._search.search(question, self._search_limit)

    def answer(self, question: str, matches: list[Match]) -> Answer:
        """Steps 3 and 4: let the model answer from the pieces we found."""
        sources = [match.chunk for match in matches]
        if not sources:
            # Nothing to work with, so do not let the model guess.
            return Answer(NOT_FOUND, [])
        return Answer(self._model.reply(build_prompt(question, sources)), sources)

    def ask(self, question: str) -> Answer:
        """Run steps 2 to 4 and return the answer with its sources."""
        return self.answer(question, self.search(question))
