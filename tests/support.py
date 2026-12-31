"""Helpers that several test files import."""

import json
import math
import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx

from handbook_assistant.access import EVERYONE, MAIN_FOLDER, Reader, Rules, folder_of
from handbook_assistant.chat_model import Tool
from handbook_assistant.chunk_store import Found, ReadableHandbook, StoredDocument
from handbook_assistant.documents import Chunk, find_documents, read_document
from handbook_assistant.embedding_model import Embedding, Progress
from handbook_assistant.job_store import Job

TEST_HANDBOOK = Path(__file__).parent / "handbook"
TEST_QUESTIONS = Path(__file__).parent / "evaluation" / "questions.toml"


class FakeService:
    """Stands in for a model provider: remembers requests and sends a fixed response."""

    def __init__(self, response: httpx.Response | Exception) -> None:
        self.requests: list[httpx.Request] = []
        self._response = response
        self.client = httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self._response, Exception):
            raise self._response
        return self._response

    @property
    def body(self) -> Any:
        """The content of the only request."""
        (request,) = self.requests
        return json.loads(request.content)


class ModelWithoutTools:
    """A model that only answers. Most tests need no more."""

    def use_tool(self, prompt: str, tool: Tool) -> dict[str, str] | None:
        return None


class FakeChatModel(ModelWithoutTools):
    """Remembers what it was asked. Gives a fixed answer, or fails like a real service.

    "Written" is what it writes into a tool. It chooses only the tool that has these fields.
    """

    def __init__(
        self, answer: str | Exception, written: dict[str, str] | Exception | None = None
    ) -> None:
        self.prompts: list[str] = []
        self.tool_prompts: list[str] = []
        self._answer = answer
        self._written = written

    def use_tool(self, prompt: str, tool: Tool) -> dict[str, str] | None:
        self.tool_prompts.append(prompt)
        if isinstance(self._written, Exception):
            raise self._written
        if self._written is None or not self._written.keys() <= tool.fields.keys():
            return None
        return self._written

    def reply(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if isinstance(self._answer, Exception):
            raise self._answer
        return self._answer


class FakeEmbeddingModel:
    """Knows only a few topics. Each topic has its own place in the list of numbers."""

    TOPICS = (("dog", "puppy", "pets"), ("coffee",), ("closing", "closes", "august"))

    def __init__(self) -> None:
        self.document_calls = 0

    def embed_documents(
        self, texts: list[str], progress: Progress = lambda ready: None
    ) -> list[Embedding]:
        self.document_calls += 1
        progress(len(texts))
        return [self._embed(text) for text in texts]

    def embed_question(self, question: str) -> Embedding:
        return self._embed(question)

    def _embed(self, text: str) -> Embedding:
        found = [float(any(word in text.lower() for word in topic)) for topic in self.TOPICS]
        return [*found, 0.1]  # the last number is never zero, like in a real embedding


class FakeReranker:
    """Prefers the texts that contain a certain word."""

    def __init__(self, word: str) -> None:
        self._word = word
        self.question = ""
        self.texts: list[str] = []

    def score(self, question: str, texts: list[str]) -> list[float]:
        self.question = question
        self.texts = texts
        return [float(self._word in text) for text in texts]


class FakeChunkStore:
    """Keeps the documents in memory, so that most tests need no database."""

    def __init__(self) -> None:
        self._documents: dict[str, StoredDocument] = {}
        self._rows: dict[str, list[tuple[Chunk, Embedding]]] = {}
        self._rules: Rules = {MAIN_FOLDER: (EVERYONE,)}
        self.locked = False  # changing something without the lock is a mistake in our code

    def read_as(self, reader: Reader) -> ReadableHandbook:
        return FakeReadableHandbook(self, reader)

    def rules(self) -> Rules:
        return self._rules

    def set_rules(self, rules: Rules) -> None:
        self._rules = rules

    def rows(self) -> dict[str, list[tuple[Chunk, Embedding]]]:
        """Everything that is stored, for the class below."""
        return self._rows

    @contextmanager
    def only_writer(self) -> Iterator[None]:
        self.locked = True
        try:
            yield
        finally:
            self.locked = False

    def embedding_models(self) -> set[str]:
        return {document.embedding_model for document in self._documents.values()}

    def forget_fingerprints(self) -> None:
        assert self.locked
        for name, document in self._documents.items():
            self._documents[name] = StoredDocument("", document.embedding_model)

    def documents(self) -> dict[str, StoredDocument]:
        return dict(self._documents)

    def replace(
        self,
        name: str,
        document: StoredDocument,
        chunks: list[Chunk],
        embeddings: list[Embedding],
        language: str,
    ) -> None:
        assert self.locked
        self._documents[name] = document
        self._rows[name] = list(zip(chunks, embeddings, strict=True))

    def remove(self, name: str) -> None:
        self._documents.pop(name, None)  # like the database, which does not mind either
        self._rows.pop(name, None)

    def count_chunks(self) -> int:
        return len(self.everything())

    def everything(self) -> list[Chunk]:
        """Only for tests: all pieces, whoever may read them."""
        return [chunk for name in sorted(self._rows) for chunk, _ in self._rows[name]]


class FakeReadableHandbook:
    """What one reader may read of the documents in memory."""

    def __init__(self, store: FakeChunkStore, reader: Reader) -> None:
        self._store = store
        self._reader = reader

    def find_closest(self, embedding: Embedding, limit: int) -> list[Found]:
        rows = self._rows()
        rows.sort(key=lambda row: _similarity(embedding, row[1]), reverse=True)
        return [found for found, _ in rows][:limit]

    def find_words(
        self, question: str, language: str, limit: int, *, any_word: bool = False
    ) -> list[Found]:
        words = set(re.findall(r"[\w-]{4,}", question.lower()))
        enough = 1 if any_word else max(1, len(words) / 2)
        result = [
            found for found, _ in self._rows() if len(words & _words(found.chunk.text)) >= enough
        ]
        result.sort(key=lambda found: len(words & _words(found.chunk.text)), reverse=True)
        return result[:limit]

    def chunks(self) -> list[Chunk]:
        return [found.chunk for found, _ in self._rows()]

    def rules(self) -> Rules:
        rules = self._store.rules().items()
        names = set(self._reader.names)
        return {folder: readers for folder, readers in rules if names & set(readers)}

    def _rows(self) -> list[tuple[Found, Embedding]]:
        return [
            (Found(chunk, folder_of(name), name), embedding)
            for name, rows in sorted(self._store.rows().items())
            if folder_of(name) in self.rules()
            for chunk, embedding in rows
        ]


class FakeJobStore:
    """Keeps the jobs in memory. A pause ends when the test removes it."""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self.pauses: dict[str, int] = {}
        self.shown: list[tuple[str, int, int]] = []
        self.worker_running = True

    def add(self, document: str, *, is_removal: bool) -> None:
        self._jobs[document] = Job(document, "waiting", is_removal)
        self.pauses.pop(document, None)

    def jobs(self) -> dict[str, Job]:
        return dict(self._jobs)

    def settle(self, documents: Sequence[str]) -> None:
        for name in documents:
            if name in self._jobs and self._jobs[name].status == "failed":
                del self._jobs[name]

    def announce_worker(self) -> None:
        self.worker_running = True

    def is_worker_running(self) -> bool:
        return self.worker_running

    def is_due(self) -> bool:
        return bool(self._due())

    def oldest_seconds(self) -> float:
        return 5.0 if self._due() else 0.0

    def take(self) -> Job | None:
        for job in sorted(self._due(), key=lambda job: (not job.is_removal, job.attempts)):
            started = replace(job, status="running", attempts=job.attempts + 1, done=0, total=0)
            self._jobs[job.document] = started
            return started
        return None

    def show_progress(self, document: str, done: int, total: int) -> bool:
        self.shown.append((document, done, total))
        return self._change(document, done=done, total=total)

    def finish(self, document: str) -> None:
        if self._is_running(document):
            del self._jobs[document]

    def try_again(self, document: str, seconds: int, problem: str) -> None:
        if self._change(document, status="waiting", problem=problem):
            self.pauses[document] = seconds

    def fail(self, document: str, problem: str) -> None:
        self._change(document, status="failed", problem=problem)

    def _due(self) -> list[Job]:
        waiting = [job for job in self._jobs.values() if job.document not in self.pauses]
        return [job for job in waiting if job.status != "failed"]

    def _is_running(self, document: str) -> bool:
        return document in self._jobs and self._jobs[document].status == "running"

    def _change(self, document: str, **change: Any) -> bool:
        """Like the database, this only changes a job that is running."""
        if not self._is_running(document):
            return False
        self._jobs[document] = replace(self._jobs[document], **change)
        return True


def filled_store(chunks: list[Chunk], model: str = "test-model") -> FakeChunkStore:
    """A store that already holds these pieces."""
    store = FakeChunkStore()
    embeddings = FakeEmbeddingModel().embed_documents([chunk.text for chunk in chunks])
    with store.only_writer():
        store.replace("a.md", StoredDocument("fingerprint", model), chunks, embeddings, "english")
    return store


def read_folder(folder: Path, limit: int = 1200) -> list[Chunk]:
    """Read and cut all documents in a folder."""
    files = find_documents(folder).items()
    return [chunk for name, path in files for chunk in read_document(path, name, limit)]


def _words(text: str) -> set[str]:
    return set(re.findall(r"[\w-]+", text.lower()))


def _similarity(first: Embedding, second: Embedding) -> float:
    return math.sumprod(first, second) / (math.hypot(*first) * math.hypot(*second))
