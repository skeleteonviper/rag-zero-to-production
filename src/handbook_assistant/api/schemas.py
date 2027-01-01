"""The shape of everything that goes in and out of the web API.

Other programs depend on these names. Adding something is fine. Renaming or removing something
breaks them, so that needs a new version: /api/v2.
"""

from dataclasses import asdict
from datetime import date, datetime
from typing import TYPE_CHECKING, Annotated, Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from handbook_assistant.answer_check import Answer, LeaveProposal, Outcome, Proposal, Source
from handbook_assistant.conversation_store import Rating, Reason, StoredExchange
from handbook_assistant.job_store import Job
from handbook_assistant.leave_store import (
    LeaveRequest,
    LeaveState,
    WaitingRequest,
)
from handbook_assistant.session_store import User
from handbook_assistant.settings import (
    AROUND_THE_CONTAINER,
    THIS_COMPUTER,
    Settings,
    split_names,
)
from handbook_assistant.ticket_proposal import LONGEST_DESCRIPTION, LONGEST_TITLE
from handbook_assistant.ticket_store import OpenTicket, Ticket
from handbook_assistant.visible import visible_text

if TYPE_CHECKING:
    from handbook_assistant.api.service import PersonalData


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


class ProposalOut(BaseModel):
    """A ticket that is only prepared. The person decides if it is created."""

    id: UUID = Field(description="Create the ticket with this id, so that there is only one")
    title: str
    description: str

    @classmethod
    def from_proposal(cls, proposal: Proposal) -> Self:
        """Put it into the shape of the web API."""
        return cls(id=proposal.id, title=proposal.title, description=proposal.description)


class LeaveProposalOut(BaseModel):
    """A request for leave that is only prepared. The person decides if it is sent."""

    id: UUID = Field(description="Send the request with this id, so that there is only one")
    first_day: date | None = Field(description="Empty when the person did not say it clearly")
    last_day: date | None = Field(description="Empty when the person did not say it clearly")

    @classmethod
    def from_proposal(cls, proposal: LeaveProposal) -> Self:
        """Put it into the shape of the web API."""
        return cls(**asdict(proposal))


class RatingIn(BaseModel):
    """What a person thinks of an answer."""

    is_helpful: bool
    reason: Reason | None = Field(
        default=None,
        description="Needed when it did not help. not_found: the handbook has the answer, but the "
        "assistant did not find it",
    )
    comment: Annotated[
        str,
        StringConstraints(max_length=1000),
        AfterValidator(lambda text: visible_text(text).strip()),
        Field(description="What the right answer is, or where it is. Only when it did not help"),
    ] = ""

    @model_validator(mode="after")
    def check_reason(self) -> Self:
        """We only ask for a reason when something was wrong."""
        if self.is_helpful and (self.reason or self.comment):
            raise ValueError("a helpful answer needs no reason and no comment")
        if not self.is_helpful and not self.reason:
            raise ValueError("please say why the answer did not help")
        return self

    def to_rating(self) -> Rating:
        """Put it into the shape that we store."""
        return Rating(self.is_helpful, self.reason, self.comment)


class RatingOut(BaseModel):
    """The rating of an answer, as the person gave it."""

    is_helpful: bool
    reason: Reason | None
    comment: str

    @classmethod
    def from_rating(cls, rating: Rating) -> Self:
        """Put it into the shape of the web API."""
        return cls(**asdict(rating))


class AnswerOut(BaseModel):
    """The checked answer."""

    id: UUID | None = Field(
        description="Rate the answer with this id. Empty when it does not belong to a conversation"
    )
    rating: RatingOut | None = Field(description="Empty until the person rates the answer")
    understood_as: str = Field(
        description="The question that was answered. For a follow-up question, it is completed "
        "with the help of the conversation"
    )
    outcome: Outcome = Field(
        description="answered: the answer names real pages. not found: the handbook does not say. "
        "unconfirmed: the model wrote something that we could not confirm, so we do not show it. "
        "proposed: the person asked for a ticket or for leave, and it is prepared, but not sent. "
        "unavailable: a model does not work at the moment, so there are only pages"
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
    is_limited: bool = Field(
        description="True when only a part of the search worked, so a better page may be missing"
    )
    proposal: ProposalOut | None = Field(
        description="A ticket, only with the outcome proposed. Never create it without asking the "
        "person"
    )
    leave: LeaveProposalOut | None = Field(
        description="A request for leave, only with the outcome proposed. Never send it without "
        "asking the person"
    )

    @classmethod
    def from_answer(
        cls,
        understood_as: str,
        answer: Answer,
        answer_id: UUID | None = None,
        rating: Rating | None = None,
    ) -> Self:
        """Leave out what the model really wrote, because it did not pass the check."""
        return cls(
            id=answer_id,
            rating=RatingOut.from_rating(rating) if rating else None,
            understood_as=understood_as,
            outcome=answer.outcome,
            text=answer.text,
            pages=[PageOut.from_source(source) for source in answer.sources],
            unknown_numbers=answer.unknown_numbers,
            names_missing_page=answer.names_missing_source,
            contacts=answer.contacts,
            is_limited=answer.is_limited,
            proposal=ProposalOut.from_proposal(answer.proposal) if answer.proposal else None,
            leave=LeaveProposalOut.from_proposal(answer.leave) if answer.leave else None,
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
                    answer=AnswerOut.from_answer(
                        one.understood_as, one.answer, one.answer_id, one.rating
                    ),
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


class SignedInOut(UserOut):
    """The person who is signed in, and what the pages should offer them."""

    has_tickets: bool = Field(description="True when there is an IT desk that handles tickets")
    is_help_desk: bool = Field(description="True when this person handles the tickets of others")
    has_leave: bool = Field(description="True when there is somebody who decides about leave")
    approves_leave: bool = Field(description="True when this person decides about others' leave")


class TicketIn(BaseModel):
    """A ticket as the person wants it."""

    title: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=LONGEST_TITLE),
        AfterValidator(_visible),
        Field(examples=["VPN-821 after a restart"]),
    ]
    description: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=LONGEST_DESCRIPTION),
        AfterValidator(_visible),
        Field(examples=["My laptop shows VPN-821. I restarted it in the office, with a cable."]),
    ]


class TicketOut(BaseModel):
    """A ticket for the IT desk."""

    id: UUID
    number: int = Field(description="For people, who cannot say the id on the phone")
    title: str
    description: str
    created_at: datetime
    closed_at: datetime | None = Field(description="Empty while the IT desk still works on it")

    @classmethod
    def from_ticket(cls, ticket: Ticket) -> Self:
        """Put it into the shape of the web API."""
        return cls(**asdict(ticket))


class OpenTicketOut(TicketOut):
    """A ticket as the IT desk sees it."""

    name: str = Field(description="Who needs help")
    email: str = Field(description="Empty when the login service does not tell us")


class TicketsOut(BaseModel):
    """The tickets that concern this person."""

    own: list[TicketOut] = Field(description="What this person has sent, newest first")
    to_do: list[OpenTicketOut] = Field(
        description="Only for the IT desk: the open tickets of everybody, oldest first. "
        "Never more than 500: the others follow when these are done"
    )

    @classmethod
    def from_stored(cls, own: list[Ticket], to_do: list[OpenTicket]) -> Self:
        """Put them into the shape of the web API."""
        return cls(
            own=[TicketOut.from_ticket(ticket) for ticket in own],
            to_do=[
                OpenTicketOut(**asdict(one.ticket), name=one.name, email=one.email) for one in to_do
            ],
        )


class LeaveIn(BaseModel):
    """The days that a person wants to take off."""

    first_day: date = Field(examples=["2027-05-03"])
    last_day: date = Field(examples=["2027-05-07"], description="One single day: the same day")


class LeaveOut(BaseModel):
    """A request for leave, and what became of it."""

    id: UUID
    first_day: date
    last_day: date
    working_days: int = Field(description="From Monday to Friday. Public holidays also count")
    state: LeaveState
    created_at: datetime
    decided_at: datetime | None
    decided_by: str = Field(
        description="The manager. Empty before a decision, or when that account is deleted"
    )
    reason: str = Field(description="Why it was declined")

    @classmethod
    def from_request(cls, request: LeaveRequest) -> Self:
        """Put it into the shape of the web API."""
        return cls(**asdict(request), working_days=request.working_days)


class WaitingLeaveOut(BaseModel):
    """A request as a manager sees it."""

    id: UUID
    first_day: date
    last_day: date
    working_days: int = Field(description="From Monday to Friday. Public holidays also count")
    created_at: datetime
    name: str = Field(description="Who wants to take leave")
    email: str = Field(description="Empty when the login service does not tell us")
    approved_days: int = Field(
        description="The working days that are already approved for this person in that year"
    )

    @classmethod
    def from_waiting(cls, one: WaitingRequest) -> Self:
        """Put it into the shape of the web API."""
        request = one.request
        return cls(
            id=request.id,
            first_day=request.first_day,
            last_day=request.last_day,
            working_days=request.working_days,
            created_at=request.created_at,
            name=one.name,
            email=one.email,
            approved_days=one.approved_days,
        )


class LeaveListOut(BaseModel):
    """The requests for leave that concern this person."""

    own: list[LeaveOut] = Field(description="What this person has sent, newest first")
    to_decide: list[WaitingLeaveOut] = Field(
        description="Only for managers: what waits for a decision, oldest first, without their own "
        "requests. Never more than 500: the others follow when these are done"
    )

    @classmethod
    def from_stored(cls, own: list[LeaveRequest], to_decide: list[WaitingRequest]) -> Self:
        """Put them into the shape of the web API."""
        return cls(
            own=[LeaveOut.from_request(request) for request in own],
            to_decide=[WaitingLeaveOut.from_waiting(one) for one in to_decide],
        )


class DecisionIn(BaseModel):
    """What a manager says to a request for leave."""

    approved: bool
    reason: Annotated[
        str,
        StringConstraints(max_length=500),
        AfterValidator(lambda text: visible_text(text).strip()),
        Field(description="Needed to decline. The person reads it"),
    ] = ""


class PrivacyOut(BaseModel):
    """What we keep about a person, and for how long."""

    conversations: int = Field(description="How many conversations of this person we keep")
    conversation_days: int = Field(description="It is deleted so long after its last question")
    account_days: int = Field(description="An account goes so long after the last sign-in")
    record_days: int = Field(description="The record of who did what goes after this time")
    ticket_days: int | None = Field(
        description="A ticket goes so long after it was closed. Empty when there are no tickets"
    )
    leave_days: int | None = Field(
        description="A request for leave goes so long after its last day. Empty when there are none"
    )
    backup_days: int | None = Field(
        description="What was deleted normally leaves the backups after so long. Empty when there "
        "are no backups"
    )
    answer_minutes: int = Field(
        description="The server remembers answers, and what a question means as numbers, for so "
        "long. It does not remember who has asked. 0 means: never"
    )
    sent_to: list[str] = Field(
        description="Other computers that get the questions, and for a follow-up, a ticket or a "
        "request for leave also earlier ones, because a model runs there. Empty when all models "
        "run on the same computer as the server",
        examples=[["api.openai.com"]],
    )

    @classmethod
    def from_settings(
        cls, settings: Settings, conversations: int, has_tickets: bool, has_leave: bool
    ) -> Self:
        """The times and the models are settings, so the page always tells the truth."""
        models = {settings.embedding_model_url, settings.model_url}
        if settings.reranker_provider == "hosted":
            models.add(settings.reranker_url)
        tickets = has_tickets or split_names(settings.login_help_desk)
        leave = has_leave or split_names(settings.login_leave_approvers)
        computers = {urlsplit(address).hostname or "" for address in models}
        return cls(
            conversations=conversations,
            conversation_days=settings.keep_conversations_days,
            account_days=settings.keep_accounts_days,
            record_days=settings.keep_audit_days,
            ticket_days=settings.keep_tickets_days if tickets else None,
            leave_days=settings.keep_leave_days if leave else None,
            # There is one backup a day, and the oldest one goes only when a new one works. So while
            # no backup works, it takes longer.
            backup_days=settings.keep_backups_days + 1 if settings.keep_backups_days else None,
            answer_minutes=settings.answer_cache_minutes,
            sent_to=sorted(computers - {*THIS_COMPUTER, AROUND_THE_CONTAINER}),
        )


class DatedExchangeOut(BaseModel):
    """A question and its answer, with its time."""

    asked_at: datetime
    conversation_id: UUID
    question: str
    understood_as: str
    answer: str
    pages: list[str] = Field(description="The names of the pages. Their text is not personal")
    prepared_ticket: ProposalOut | None = Field(description="Only prepared. See also `tickets`")
    prepared_leave: LeaveProposalOut | None = Field(description="Only prepared. See also `leave`")
    rating: RatingOut | None = Field(description="What the person thought of this answer")


class EventOut(BaseModel):
    """One line of the record of who did what."""

    happened_at: datetime
    action: str
    about: list[str]


class PersonalDataOut(BaseModel):
    """What a person has asked and done, and who we think they are."""

    user: UserOut
    groups: list[str] = Field(description="From the login service. They decide what you may read")
    questions: list[DatedExchangeOut]
    questions_left_out: int = Field(
        description="Answers from documents that this person may no longer read"
    )
    tickets: list[TicketOut]
    leave: list[LeaveOut]
    record: list[EventOut] = Field(description="What we have written down about this person")

    @classmethod
    def from_data(cls, user: User, data: "PersonalData") -> Self:
        """Put it into the shape of the web API."""
        return cls(
            user=UserOut(id=user.id, name=user.name, email=user.email, may_edit=user.may_edit),
            groups=sorted(user.reader.groups),
            questions=[
                DatedExchangeOut(
                    asked_at=one.asked_at,
                    conversation_id=one.conversation_id,
                    question=one.question,
                    understood_as=one.understood_as,
                    answer=one.answer,
                    pages=one.pages,
                    prepared_ticket=(
                        ProposalOut.model_validate(one.proposal) if one.proposal else None
                    ),
                    prepared_leave=(
                        LeaveProposalOut.model_validate(one.leave) if one.leave else None
                    ),
                    rating=RatingOut.from_rating(one.rating) if one.rating else None,
                )
                for one in data.exchanges
            ],
            questions_left_out=data.left_out,
            tickets=[TicketOut.from_ticket(ticket) for ticket in data.tickets],
            leave=[LeaveOut.from_request(request) for request in data.leave],
            record=[
                EventOut(happened_at=one.happened_at, action=one.action, about=one.about)
                for one in data.events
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
    request: str | None = Field(
        default=None,
        description="The number of this request, also in the header Handbook-Request. With it, the "
        "people who look after the assistant find the request in the log",
    )
    errors: list[WrongInput] | None = None


class StatusOut(BaseModel):
    """The answer to a health check."""

    status: str
