"""The shape of everything that goes in and out of the web API.

Other programs depend on these names. Adding something is fine. Renaming or removing something
breaks them, so that needs a new version: /api/v2.
"""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from handbook_assistant.answer_check import Answer, Outcome, Source
from handbook_assistant.conversation_store import StoredExchange
from handbook_assistant.job_store import Job
from handbook_assistant.visible import visible_text


def _visible(text: str) -> str:
    """Remove signs that the person cannot see, such as those copied from a web page."""
    text = visible_text(text).strip()
    if not text:
        raise ValueError("contains no text")
    return text


class QuestionIn(BaseModel):
    """A question for the assistant."""

    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=1000),
        AfterValidator(_visible),
        Field(examples=["How many days of annual leave do I get?"]),
    ]
    conversation_id: UUID | None = Field(
        None,
        description="The conversation that the question belongs to. Then it may refer to earlier "
        "questions, and the answer is kept. Without it, the question stands alone",
        examples=[None],
    )


class QuestionOut(BaseModel):
    """How we understood a question."""

    understood_as: str = Field(
        description="The question, completed with the help of the conversation"
    )


class PageOut(BaseModel):
    """A piece of the handbook, so that a person can read it for themselves."""

    number: int = Field(description="The number that the answer uses for it, like [1]")
    title: str = Field(description="The document, and the heading or page")
    text: str

    @classmethod
    def from_source(cls, source: Source) -> Self:
        """Take only what the person may see."""
        return cls(number=source.number, title=source.chunk.source, text=source.chunk.text)


class AnswerOut(BaseModel):
    """The checked answer."""

    understood_as: str = Field(
        description="The question that was answered. For a follow-up question, it is completed "
        "with the help of the conversation"
    )
    outcome: Outcome = Field(
        description="answered: the answer names real pages. not found: the handbook does not say. "
        "unconfirmed: the model wrote something that we could not confirm, so we do not show it"
    )
    text: str
    pages: list[PageOut] = Field(
        description="The pages that the answer names. Without an answer: the closest ones"
    )
    unknown_numbers: list[str] = Field(
        description="Numbers in the answer that are not in its pages. A person should check them"
    )
    names_missing_page: bool = Field(
        description="True when the model also named a page that does not exist"
    )
    contacts: list[str] = Field(
        description="Web addresses, e-mail addresses and phone numbers in the answer. They are "
        "in the pages too, but a person should check them before using them"
    )

    @classmethod
    def from_answer(cls, understood_as: str, answer: Answer) -> Self:
        """Leave out what the model really wrote, because it did not pass the check."""
        return cls(
            understood_as=understood_as,
            outcome=answer.outcome,
            text=answer.text,
            pages=[PageOut.from_source(source) for source in answer.sources],
            unknown_numbers=answer.unknown_numbers,
            names_missing_page=answer.names_missing_source,
            contacts=answer.contacts,
        )


class ExchangeOut(BaseModel):
    """One question of a conversation, and its answer."""

    question: str = Field(description="As the person typed it")
    answer: AnswerOut


class ConversationOut(BaseModel):
    """A conversation, oldest question first."""

    id: UUID
    exchanges: list[ExchangeOut]

    @classmethod
    def from_stored(cls, conversation_id: UUID, stored: list[StoredExchange]) -> Self:
        """Show each exchange in the same form as when it was new."""
        return cls(
            id=conversation_id,
            exchanges=[
                ExchangeOut(
                    question=one.question,
                    answer=AnswerOut.from_answer(one.understood_as, one.answer),
                )
                for one in stored
            ],
        )


class DocumentOut(BaseModel):
    """A document of the handbook, and what the worker still has to do with it."""

    name: str = Field(description="With its folder, if there is one: rules/summer.txt")
    status: Literal["ready", "waiting", "running", "failed"] = Field(
        description="ready: nothing to do. waiting: the worker does it soon, or tries it again. "
        "running: the worker is busy with it. failed: a person must do something"
    )
    is_removal: bool = Field(description="True when the open work is to delete the document")
    in_search: bool = Field(
        description="True when answers can use it. While a new version is prepared, that is "
        "the old one"
    )
    pieces_done: int = Field(description="How many pieces of the document are prepared")
    pieces_total: int = Field(description="Of how many. 0 means that we do not know yet")
    problem: str = Field(description="What went wrong, for the person who uploaded it")

    @classmethod
    def from_library(cls, name: str, job: Job | None, in_search: bool) -> Self:
        """Without a job, there is nothing left to do."""
        return cls(
            name=name,
            status=job.status if job else "ready",
            is_removal=bool(job and job.is_removal),
            in_search=in_search,
            pieces_done=job.done if job else 0,
            pieces_total=job.total if job else 0,
            problem=job.problem if job else "",
        )


class FolderOut(BaseModel):
    """A folder for new documents."""

    name: str = Field(description='"." is the main folder. Its documents have no folder in front')
    readers: list[str] = Field(
        description='The groups that may read it, or "everyone"', examples=[["everyone"]]
    )


class DocumentsOut(BaseModel):
    """The documents that this person may read, and what can be uploaded."""

    documents: list[DocumentOut]
    folders: list[FolderOut] = Field(
        description="Where this person can add documents. Empty when they may not"
    )
    kinds: list[str] = Field(description="The kinds of files that we can read", examples=[[".md"]])
    most_bytes: int = Field(description="The size of the largest file that we accept")
    worker_running: bool = Field(
        description="False when nobody prepares documents. Then open work waits until the "
        "worker is started"
    )


class UserOut(BaseModel):
    """The person who is signed in."""

    id: UUID
    name: str
    email: str = Field(description="Empty when the login service does not tell us")
    may_edit: bool = Field(description="True when this person may change the documents")


class WrongInput(BaseModel):
    """One mistake in a request."""

    field: str
    message: str


class ProblemOut(BaseModel):
    """Why a request failed, in the standard format for that (RFC 9457)."""

    title: str
    status: int
    detail: str
    errors: list[WrongInput] | None = None


class StatusOut(BaseModel):
    """The answer to a health check."""

    status: str
