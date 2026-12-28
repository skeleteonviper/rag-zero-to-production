"""The assistant: all four steps of RAG, in order."""

from dataclasses import dataclass

from handbook_assistant.documents import Chunk
from handbook_assistant.model import ChatModel
from handbook_assistant.prompt import NOT_FOUND, build_prompt
from handbook_assistant.search import Match, search


@dataclass(frozen=True)
class Answer:
    """What we tell the person, and the pieces it is based on."""

    text: str
    sources: list[Chunk]


class HandbookAssistant:
    """Answers questions from the pieces it was given (step 1 has already happened)."""

    def __init__(self, chunks: list[Chunk], model: ChatModel, search_limit: int) -> None:
        self._chunks = chunks
        self._model = model
        self._search_limit = search_limit

    def search(self, question: str) -> list[Match]:
        """Step 2: find the pieces that match the question."""
        return search(question, self._chunks, self._search_limit)

    def ask(self, question: str) -> Answer:
        """Run steps 2 to 4 and return the answer with its sources."""
        sources = [match.chunk for match in self.search(question)]
        if not sources:
            # Nothing to work with, so do not let the model guess.
            return Answer(NOT_FOUND, [])
        return Answer(self._model.reply(build_prompt(question, sources)), sources)
