"""The shape of everything that goes in and out of the web API.

Other programs depend on these names. Adding something is fine. Renaming or removing something
breaks them, so that needs a new version: /api/v2.
"""

from typing import Annotated, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from handbook_assistant.answer_check import Answer, Outcome, Source
from handbook_assistant.conversation_store import StoredExchange


def _without_null(text: str) -> str:
    """Refuse the one character that PostgreSQL cannot read. No keyboard can type it."""
    if "\0" in text:
        raise ValueError("contains a character that is not text")
    return text


class QuestionIn(BaseModel):
    """A question for the assistant."""

    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=1000),
        AfterValidator(_without_null),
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
