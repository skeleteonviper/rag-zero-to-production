"""All steps together, with fake models."""

from handbook_assistant.assistant import HandbookAssistant
from handbook_assistant.documents import Chunk
from handbook_assistant.prompt import NOT_FOUND
from handbook_assistant.search import HandbookSearch
from support import FakeChatModel, FakeChunkStore, FakeEmbeddingModel


def search_in(chunks: list[Chunk]) -> HandbookSearch:
    """Search in these pieces."""
    model, store = FakeEmbeddingModel(), FakeChunkStore()
    store.replace_all(chunks, model.embed_documents([chunk.text for chunk in chunks]), "test")
    return HandbookSearch(store, model, "test")


def test_answer_comes_with_its_sources(chunks: list[Chunk]) -> None:
    model = FakeChatModel("On Fridays [1]")
    answer = HandbookAssistant(search_in(chunks), model, search_limit=1).ask("When may dogs come?")

    assert answer.text == "On Fridays [1]"
    assert [source.source for source in answer.sources] == ["holidays.md > Pets"]
    assert "[1] holidays.md > Pets" in model.prompts[0]
    assert "When may dogs come?" in model.prompts[0]
    assert "Coffee" not in model.prompts[0]


def test_model_is_not_asked_when_there_are_no_pieces() -> None:
    model = FakeChatModel("a guess")
    answer = HandbookAssistant(search_in([]), model, search_limit=3).ask("When may dogs come?")

    assert (answer.text, answer.sources) == (NOT_FOUND, [])
    assert model.prompts == []
