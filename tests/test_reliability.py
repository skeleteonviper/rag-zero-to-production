"""Tests for a bad day: a model is down, and people still get as much help as possible."""

import threading
from dataclasses import replace

import pytest
from prometheus_client import REGISTRY

from api_support import (
    ANNA,
    FakeUsageStore,
    make_service,
    read_events,
    visit,
)
from handbook_assistant import cache as cache_module
from handbook_assistant.access import Reader
from handbook_assistant.answer_check import Outcome
from handbook_assistant.api.service import Understood
from handbook_assistant.assistant import READ_YOURSELF, UNAVAILABLE
from handbook_assistant.cache import MOST, Cache, CachedEmbeddingModel
from handbook_assistant.chunk_store import StoredDocument
from handbook_assistant.documents import Chunk
from handbook_assistant.embedding_model import Embedding
from handbook_assistant.errors import ModelError, ModelUnavailableError
from handbook_assistant.prompt import NOT_FOUND
from handbook_assistant.search import HandbookSearch
from handbook_assistant.settings import Settings
from support import FakeChatModel, FakeEmbeddingModel, FakeReranker, filled_store

ANSWERS = "/api/v1/answers"
STREAM = f"{ANSWERS}/stream"
CONVERSATIONS = "/api/v1/conversations"
QUESTION = {"question": "When does the office close?"}
DOWN = ModelUnavailableError("down")


class BrokenEmbeddingModel(FakeEmbeddingModel):
    """Works or fails, as the test wants, and counts the questions."""

    def __init__(self, works: bool = False) -> None:
        super().__init__()
        self.works = works
        self.questions = 0

    def embed_question(self, question: str) -> Embedding:
        self.questions += 1
        if not self.works:
            raise DOWN
        return super().embed_question(question)


class BrokenReranker:
    def score(self, question: str, texts: list[str]) -> list[float]:
        raise ModelError("broken")


class Clock:
    """Time that only passes when the test says so."""

    now = 0.0

    def monotonic(self) -> float:
        return self.now


# --- The answer model is down ---


@pytest.mark.parametrize("error", [ModelError("private"), ModelUnavailableError("private")])
def test_without_the_answer_model_people_get_pages(
    chunks: list[Chunk], error: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    client = visit(make_service(chunks, error))
    reply = client.post(ANSWERS, json=QUESTION)
    answer = reply.json()
    assert (reply.status_code, answer["outcome"]) == (200, "unavailable")
    assert answer["text"] == f"{UNAVAILABLE} {READ_YOURSELF}"
    assert answer["pages"]
    assert not answer["is_limited"]  # the search is fine
    assert "private" not in reply.text
    assert "private" in caplog.text  # the team needs the reason

    events = read_events(client.post(STREAM, json=QUESTION).text)
    assert [name for name, _ in events] == ["question", "pages", "answer"]
    assert events[-1][1] == answer


def test_without_any_page_we_do_not_promise_one(chunks: list[Chunk]) -> None:
    service = make_service(chunks, DOWN)
    service._embedding_model = CachedEmbeddingModel(BrokenEmbeddingModel(), 0)
    answer = visit(service).post(ANSWERS, json={"question": "Xylophone?"}).json()
    assert (answer["text"], answer["pages"]) == (UNAVAILABLE, [])


def test_a_follow_up_question_is_not_answered_without_its_context(chunks: list[Chunk]) -> None:
    """Without the model, nobody knows what "it" is. A wrong guess would be worse than pages."""

    class OneFailure(FakeChatModel):
        fails = False

        def reply(self, prompt: str) -> str:
            if self.fails:
                self.prompts.append(prompt)
                self.fails = False
                raise DOWN
            return super().reply(prompt)

    model = OneFailure("On Fridays [1]")
    client = visit(make_service(chunks, model))
    asked = QUESTION | {"conversation_id": client.post(CONVERSATIONS).json()["id"]}
    assert client.post(ANSWERS, json=asked).json()["outcome"] == "answered"
    model.fails = True
    before = len(model.prompts)
    answer = client.post(ANSWERS, json=asked | {"question": "And in winter?"}).json()
    assert (answer["outcome"], answer["understood_as"]) == ("unavailable", "And in winter?")
    assert len(model.prompts) == before + 1  # it was not asked again for the answer


def test_who_asks_for_a_ticket_still_gets_pages(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks, FakeChatModel("x", DOWN)))
    question = {"question": "My coffee machine is broken. Please open a ticket."}
    answer = client.post(ANSWERS, json=question).json()
    assert (answer["outcome"], answer["proposal"]) == ("unavailable", None)
    assert answer["pages"]


def test_a_failure_is_not_a_part_of_the_conversation(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks, DOWN))
    conversation = client.post(CONVERSATIONS).json()["id"]
    answer = client.post(ANSWERS, json=QUESTION | {"conversation_id": conversation}).json()
    assert answer["id"] is None  # so nobody can rate it
    assert client.get(f"{CONVERSATIONS}/{conversation}").json()["exchanges"] == []


# --- The search works only in part ---


def test_without_embeddings_we_search_by_words(chunks: list[Chunk]) -> None:
    service = make_service(chunks)
    service._embedding_model = CachedEmbeddingModel(BrokenEmbeddingModel(), 0)
    answer = visit(service).post(ANSWERS, json=QUESTION).json()
    assert (answer["outcome"], answer["is_limited"]) == ("answered", True)
    assert answer["pages"]


def test_the_search_by_words_is_less_strict_when_it_is_alone(chunks: list[Chunk]) -> None:
    question = "Are dogs, cats, birds, horses or rabbits welcome?"
    settings = Settings(embedding_model_name="test-model")
    parts = (filled_store(chunks), Reader(frozenset()))
    found = HandbookSearch(*parts, BrokenEmbeddingModel(), None, settings).search_anyway(
        question, 3
    )
    assert "Dogs" in found.matches[0].chunk.text
    # Next to the search by meaning, one common word is not enough. That made results worse.
    both = HandbookSearch(*parts, FakeEmbeddingModel(), None, settings).search_anyway(question, 9)
    assert all(match.words_place is None for match in both.matches)


def test_half_a_search_never_says_that_the_handbook_has_no_answer(chunks: list[Chunk]) -> None:
    service = make_service(chunks, NOT_FOUND)
    assert visit(service).post(ANSWERS, json=QUESTION).json()["outcome"] == "not found"
    service = make_service(chunks, NOT_FOUND)
    service._embedding_model = CachedEmbeddingModel(BrokenEmbeddingModel(), 0)
    for question in ("When does the office close?", "Xylophone?"):  # with pages and without
        answer = visit(service).post(ANSWERS, json={"question": question}).json()
        assert (answer["outcome"], answer["is_limited"]) == ("unavailable", True)
        assert NOT_FOUND not in answer["text"]


@pytest.mark.parametrize("broken", ["embedding", "reranker"])
def test_the_team_notices_a_search_that_works_only_in_part(
    chunks: list[Chunk], broken: str
) -> None:
    """A wrong key would make every search worse for ever, and people may never complain."""
    settings = Settings(embedding_model_name="test-model")
    embeddings = BrokenEmbeddingModel(works=broken != "embedding")
    reranker = BrokenReranker() if broken == "reranker" else None
    before = REGISTRY.get_sample_value("handbook_problems_total", {"kind": "model"}) or 0
    search = HandbookSearch(
        filled_store(chunks), Reader(frozenset()), embeddings, reranker, settings
    )
    search.search_anyway("puppy", 3)
    assert REGISTRY.get_sample_value("handbook_problems_total", {"kind": "model"}) == before + 1


def test_without_the_reranker_the_order_from_before_stays(chunks: list[Chunk]) -> None:
    settings = Settings(embedding_model_name="test-model")
    parts = (filled_store(chunks), Reader(frozenset()), FakeEmbeddingModel())
    without = HandbookSearch(*parts, None, settings).search("puppy", 3)
    broken = HandbookSearch(*parts, BrokenReranker(), settings)
    result = broken.search_anyway("puppy", 3)
    assert (result.matches, result.is_limited) == (without, False)
    # The commands and the exam must fail. Otherwise a broken model would look like a bad score.
    with pytest.raises(ModelError):
        broken.search("puppy", 3)
    with pytest.raises(ModelError):
        HandbookSearch(*parts[:2], BrokenEmbeddingModel(), None, settings).search("puppy", 3)


def test_when_all_works_both_searches_find_the_same(chunks: list[Chunk]) -> None:
    settings = Settings(embedding_model_name="test-model")
    search = HandbookSearch(
        filled_store(chunks), Reader(frozenset()), FakeEmbeddingModel(), FakeReranker("a"), settings
    )
    assert search.search_anyway("puppy", 3).matches == search.search("puppy", 3)


# --- Remember answers ---


def test_the_second_person_gets_the_answer_at_once(chunks: list[Chunk]) -> None:
    model = FakeChatModel("On Fridays [1]")
    service = make_service(chunks, model)
    first = visit(service, "anna").post(ANSWERS, json=QUESTION).json()
    model._answer = DOWN
    embeddings = BrokenEmbeddingModel()
    service._embedding_model._model = embeddings
    # Both models are down, and still nobody notices anything.
    assert visit(service, "ben").post(ANSWERS, json=QUESTION).json() == first
    assert (len(model.prompts), embeddings.questions) == (1, 0)


def test_a_changed_page_needs_a_new_answer(chunks: list[Chunk]) -> None:
    store = filled_store(chunks)
    model = FakeChatModel("On Fridays [1]")
    client = visit(make_service(chunks, model, store=store))
    client.post(ANSWERS, json=QUESTION)
    changed = [replace(chunk, text=f"{chunk.text} New.") for chunk in chunks]
    embeddings = FakeEmbeddingModel().embed_documents([chunk.text for chunk in changed])
    with store.only_writer():
        store.replace("a.md", StoredDocument("2", "test-model"), changed, embeddings, "english")
    client.post(ANSWERS, json=QUESTION)
    assert len(model.prompts) == 2


def test_people_with_other_rights_do_not_share_an_answer(chunks: list[Chunk]) -> None:
    """The model has read a page for Anna that Ben must not see. So he needs his own answer."""
    store = filled_store(chunks)
    secret = [Chunk("Party", "When does the office close? At noon, for the secret party.")]
    embeddings = FakeEmbeddingModel().embed_documents([chunk.text for chunk in secret])
    store.set_rules({**store.rules(), "managers": ("managers",)})
    with store.only_writer():
        store.replace(
            "managers/party.md", StoredDocument("1", "test-model"), secret, embeddings, "english"
        )
    model = FakeChatModel("At noon, because of the secret party [1]")
    service = make_service(chunks, model, store=store)
    assert "party" in visit(service, "anna").post(ANSWERS, json=QUESTION).json()["text"]
    assert "for the secret party" in model.prompts[0]
    model._answer = "On Fridays [1]"
    reply = visit(service, "ben").post(ANSWERS, json=QUESTION)
    assert "party" not in reply.text
    assert len(model.prompts) == 2
    assert "party" not in model.prompts[1]


def test_a_remembered_answer_that_does_not_fit_is_written_again(chunks: list[Chunk]) -> None:
    """An address that Anna has typed herself may be in her answer, but not in the one for Ben."""
    model = FakeChatModel("Ask help@example.org on Fridays [1]")
    service = make_service(chunks, model)
    understood = Understood("When does the office close?")
    found = service.search(ANNA, understood)
    first = service.answer(understood, found, "When, and is help@example.org right?")
    assert first.outcome is Outcome.ANSWERED
    model._answer = "On Fridays [1]"
    assert service.answer(understood, found, "When?").text == "On Fridays [1]"


def test_an_answer_that_we_did_not_show_is_not_used_again(chunks: list[Chunk]) -> None:
    model = FakeChatModel("Without any source")
    client = visit(make_service(chunks, model))
    for _ in range(2):
        assert client.post(ANSWERS, json=QUESTION).json()["outcome"] == "unconfirmed"
    assert len(model.prompts) == 2


def test_an_answer_is_checked_against_what_this_person_typed(chunks: list[Chunk]) -> None:
    """Two people can type something else, and the model gets the same completed question."""
    service = make_service(chunks, "On Fridays, not after 45 hours [1]")
    user = ANNA
    found = service.search(user, Understood("When does the office close?"))
    completed = Understood("When does it close after 45 hours?")
    typed = service.answer(completed, found, "After 45 hours?")
    other = service.answer(completed, found, "When?")
    assert (typed.unknown_numbers, other.unknown_numbers) == ([], ["45"])


def test_nothing_is_remembered_when_it_is_switched_off(chunks: list[Chunk]) -> None:
    model = FakeChatModel("On Fridays [1]")
    client = visit(make_service(chunks, model, answer_cache_minutes=0))
    for _ in range(2):
        client.post(ANSWERS, json=QUESTION)
    assert len(model.prompts) == 2


def test_a_remembered_answer_still_counts_for_the_limit(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks, usage=FakeUsageStore(), questions_per_person_per_hour=1))
    assert client.post(ANSWERS, json=QUESTION).status_code == 200
    assert client.post(ANSWERS, json=QUESTION).status_code == 429


def test_the_cache_forgets(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Clock()
    monkeypatch.setattr(cache_module, "time", clock)
    cache = Cache[str]("answer", minutes=1)
    cache.put("question", "answer")
    clock.now = 59
    assert cache.get("question") == "answer"
    clock.now = 60
    assert cache.get("question") is None
    assert not cache._kept  # it is really gone, and not only hidden


def test_old_answers_leave_the_memory_although_nobody_asks_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = Clock()
    monkeypatch.setattr(cache_module, "time", clock)
    cache = Cache[str]("answer", minutes=1)
    cache.put("old", "answer")
    clock.now = 60
    cache.put("new", "answer")
    assert len(cache._kept) == 1


def test_the_cache_does_not_grow_without_end() -> None:
    cache = Cache[int]("answer", minutes=1)
    for number in range(MOST):
        cache.put(str(number), number)
    assert cache.get("0") == 0  # used just now, so it stays
    cache.put("one more", 1)
    assert (len(cache._kept), cache.get("0"), cache.get("1")) == (MOST, 0, None)


def test_the_cache_has_no_question_in_plain_text() -> None:
    cache = Cache[str]("answer", minutes=1)
    cache.put("Am I pregnant?", "Page 1")
    assert "pregnant" not in repr(cache._kept)


def test_many_can_use_the_cache_at_once() -> None:
    cache = Cache[int]("answer", minutes=1)
    wrong: list[int] = []

    def work(start: int) -> None:
        for number in range(start, start + 2000):
            cache.put(str(number), number)
            if cache.get(str(number)) not in (number, None):
                wrong.append(number)

    threads = [threading.Thread(target=work, args=[start * 1000]) for start in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert (wrong, len(cache._kept)) == ([], MOST)
