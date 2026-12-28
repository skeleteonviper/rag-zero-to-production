"""All steps together, with a fake model."""

from handbook_assistant.assistant import HandbookAssistant
from handbook_assistant.documents import Chunk
from handbook_assistant.prompt import NOT_FOUND


class FakeModel:
    """Remembers what it was asked and always gives the same answer."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def reply(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return "On Fridays [1]"


def test_answer_comes_with_its_sources(chunks: list[Chunk]) -> None:
    model = FakeModel()
    answer = HandbookAssistant(chunks, model, search_limit=1).ask("When may dogs come?")

    assert answer.text == "On Fridays [1]"
    assert [source.source for source in answer.sources] == ["holidays.md > Pets"]
    assert "[1] holidays.md > Pets" in model.prompts[0]
    assert "When may dogs come?" in model.prompts[0]
    assert "Coffee" not in model.prompts[0]


def test_model_is_not_asked_when_nothing_is_found(chunks: list[Chunk]) -> None:
    model = FakeModel()
    answer = HandbookAssistant(chunks, model, search_limit=3).ask("zebra?")

    assert (answer.text, answer.sources) == (NOT_FOUND, [])
    assert model.prompts == []
