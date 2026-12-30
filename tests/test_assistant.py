"""All steps together, with fake models."""

from handbook_assistant.access import Reader
from handbook_assistant.answer_check import Outcome
from handbook_assistant.assistant import HandbookAssistant
from handbook_assistant.documents import Chunk
from handbook_assistant.prompt import NOT_FOUND
from handbook_assistant.search import HandbookSearch
from handbook_assistant.settings import Settings
from support import FakeChatModel, FakeEmbeddingModel, filled_store


def search_in(chunks: list[Chunk]) -> HandbookSearch:
    """Search in these pieces."""
    return HandbookSearch(
        filled_store(chunks),
        Reader(frozenset()),
        FakeEmbeddingModel(),
        None,
        Settings(embedding_model_name="test-model"),
    )


def test_answer_comes_with_its_sources(chunks: list[Chunk]) -> None:
    model = FakeChatModel("On Fridays [1]")
    answer = HandbookAssistant(search_in(chunks), model, search_limit=1).ask("When may dogs come?")

    assert answer.text == "On Fridays [1]"
    assert [source.chunk.source for source in answer.sources] == ["holidays.md > Pets"]
    assert "[1]\n> Page: holidays.md > Pets" in model.prompts[0]
    assert "When may dogs come?" in model.prompts[0]
    assert "Coffee" not in model.prompts[0]


def test_model_is_not_asked_when_there_are_no_pieces() -> None:
    model = FakeChatModel("a guess")
    answer = HandbookAssistant(search_in([]), model, search_limit=3).ask("When may dogs come?")

    assert (answer.text, answer.outcome) == (NOT_FOUND, Outcome.NOT_FOUND)
    assert answer.sources == []
    assert model.prompts == []
