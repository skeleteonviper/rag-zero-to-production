"""Give the failures of our addresses one common form, without telling secrets.

Our own error messages help the people who run the server: they name settings and addresses.
Those go to the log. The person who asked gets a sentence that helps them.
"""

import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect

from handbook_assistant.api.schemas import ProblemOut, WrongInput
from handbook_assistant.errors import (
    AnotherPersonError,
    ApproversOnlyError,
    BusyError,
    DocumentNameError,
    DocumentTooLargeError,
    ForeignRequestError,
    HandbookAssistantError,
    HelpDeskOnlyError,
    LeaveConflictError,
    LimitError,
    ModelError,
    NoApproversError,
    NoHelpDeskError,
    NotAllowedError,
    NotSignedInError,
    OwnRequestError,
    SameNameError,
    StorageError,
    TicketAlreadySentError,
    UnknownAnswerError,
    UnknownConversationError,
    UnknownDocumentError,
    UnknownLeaveError,
    UnknownTicketError,
    WrongLeaveError,
)
from handbook_assistant.monitoring import PROBLEMS, request_number

log = logging.getLogger(__name__)

PROBLEM_TYPE = "application/problem+json"

# How many seconds a program should wait before it tries again.
TRY_AGAIN_AFTER = 10


# Documents that we do not accept, and the status for each reason.
REFUSED_DOCUMENTS: dict[type[Exception], HTTPStatus] = {
    DocumentNameError: HTTPStatus.UNPROCESSABLE_ENTITY,
    DocumentTooLargeError: HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
    SameNameError: HTTPStatus.CONFLICT,
}


def describe(error: Exception) -> ProblemOut:
    """Return what the person may know about this error. Count it, and write the rest to the log."""
    problem = _describe(error)
    PROBLEMS.labels(_kind_of(error, problem.status)).inc()
    return problem


def _kind_of(error: Exception, status: int) -> str:
    """Name the reason in one word of a fixed list, for the measurements."""
    if isinstance(error, BusyError):
        return "busy"
    if isinstance(error, ModelError):
        return "model"
    names = {
        HTTPStatus.TOO_MANY_REQUESTS: "limit",
        HTTPStatus.SERVICE_UNAVAILABLE: "storage",
        HTTPStatus.INTERNAL_SERVER_ERROR: "mistake",
    }
    return names.get(HTTPStatus(status), "refused")


def _describe(error: Exception) -> ProblemOut:
    if isinstance(error, NotSignedInError):
        detail = "You are not signed in any more. Load this page again to sign in."
        return _problem(HTTPStatus.UNAUTHORIZED, detail)
    if isinstance(error, AnotherPersonError):
        detail = "Somebody else has signed in with this browser. Load this page again."
        return _problem(HTTPStatus.PRECONDITION_FAILED, detail)
    if isinstance(error, TicketAlreadySentError):
        detail = (
            "This ticket is already with the IT desk, with the text before your last change. "
            "To send the new text as a second ticket, press the button again."
        )
        return _problem(HTTPStatus.CONFLICT, detail)
    if isinstance(error, LeaveConflictError):
        return _problem(HTTPStatus.CONFLICT, str(error))
    if isinstance(error, WrongLeaveError):
        return _problem(HTTPStatus.UNPROCESSABLE_ENTITY, str(error))
    if isinstance(error, ApproversOnlyError):
        log.warning("Refused: %s", error)
        return _problem(HTTPStatus.FORBIDDEN, "Only a manager can do this.")
    if isinstance(error, OwnRequestError):
        log.warning("Refused: %s", error)
        detail = "This is your own request, so another manager must decide."
        return _problem(HTTPStatus.FORBIDDEN, detail)
    if isinstance(error, HelpDeskOnlyError):
        log.warning("Refused: %s", error)
        return _problem(HTTPStatus.FORBIDDEN, "Only the IT desk can do this.")
    if isinstance(error, NotAllowedError):
        log.warning("Refused: %s", error)
        return _problem(HTTPStatus.FORBIDDEN, "You may read the documents, but not change them.")
    if isinstance(error, ForeignRequestError):
        log.warning("Refused: %s", error)
        return _problem(HTTPStatus.FORBIDDEN, "This request does not come from our own page.")
    if isinstance(error, UnknownConversationError):
        return _problem(HTTPStatus.NOT_FOUND, "This conversation does not exist any more.")
    if isinstance(error, UnknownAnswerError):
        return _problem(HTTPStatus.NOT_FOUND, "This answer does not exist any more.")
    if isinstance(error, UnknownDocumentError):
        return _problem(HTTPStatus.NOT_FOUND, "This document does not exist any more.")
    if isinstance(error, UnknownTicketError):
        return _problem(HTTPStatus.NOT_FOUND, "There is no such open ticket.")
    if isinstance(error, UnknownLeaveError):
        return _problem(HTTPStatus.NOT_FOUND, "There is no such request for leave.")
    if isinstance(error, NoApproversError):
        return _problem(HTTPStatus.NOT_FOUND, "This assistant cannot send requests for leave.")
    if isinstance(error, NoHelpDeskError):
        return _problem(HTTPStatus.NOT_FOUND, "This assistant cannot send tickets.")
    for kind, status in REFUSED_DOCUMENTS.items():
        if isinstance(error, kind):
            return _problem(status, str(error))  # these sentences are for the person
    if isinstance(error, LimitError):
        log.warning("Refused, because of a limit: %s", error)
        return _problem(HTTPStatus.TOO_MANY_REQUESTS, str(error))
    if isinstance(error, StorageError):
        log.error("%s", error)
        detail = "The handbook cannot be changed at this moment. Please try again in a minute."
    elif isinstance(error, BusyError):
        log.warning("Refused a question: %s", error)
        detail = "Many people are asking right now. Please try again in a few seconds."
    elif isinstance(error, ModelError):
        log.error("A model failed: %s", error)
        detail = "The assistant cannot write an answer right now. Please try again later."
    elif isinstance(error, HandbookAssistantError):
        log.error("The database cannot be used: %s", error)
        detail = "The assistant cannot be used right now. Please try again later."
    else:
        # A mistake in our code. The log keeps the exact place.
        log.error("Unexpected error", exc_info=error)
        return _problem(HTTPStatus.INTERNAL_SERVER_ERROR, "Something went wrong on our side.")
    return _problem(HTTPStatus.SERVICE_UNAVAILABLE, detail)


def add_problem_handlers(app: FastAPI) -> None:
    """Tell the application to use our format for every kind of failure.

    Mistakes in our own code are not here, but in watch.py. It also sees those before an address.
    """

    # "async" keeps these in the main thread: they do no slow work.
    @app.exception_handler(HandbookAssistantError)
    async def _expected(request: Request, error: HandbookAssistantError) -> JSONResponse:
        wait = {"Retry-After": str(error.retry_after)} if isinstance(error, LimitError) else None
        return reply(describe(error), wait)

    @app.exception_handler(ClientDisconnect)
    async def _person_left(request: Request, error: ClientDisconnect) -> JSONResponse:
        # Nobody reads this reply. It only keeps a normal event out of the list of errors.
        log.info("Somebody left before their upload was complete.")
        return reply(_problem(HTTPStatus.BAD_REQUEST, "The upload is not complete."))

    @app.exception_handler(HTTPException)
    async def _wrong_address(request: Request, error: HTTPException) -> JSONResponse:
        return reply(_problem(HTTPStatus(error.status_code), error.detail), error.headers)

    @app.exception_handler(RequestValidationError)
    async def _wrong_input(request: Request, error: RequestValidationError) -> JSONResponse:
        # Do not send the input back. It can be private, long, or not even text.
        errors = [
            WrongInput(
                # Where the mistake is: ("body", "question"). For broken JSON, all of it.
                field="body" if problem["type"] == "json_invalid" else str(problem["loc"][-1]),
                message=problem["msg"].removeprefix("Value error, "),
            )
            for problem in error.errors()
        ]
        problem = _problem(HTTPStatus.UNPROCESSABLE_ENTITY, "Please correct your request.")
        return reply(problem.model_copy(update={"errors": errors}))


def _problem(status: HTTPStatus, detail: str) -> ProblemOut:
    return ProblemOut(
        title=status.phrase, status=status, detail=detail, request=request_number() or None
    )


def reply(problem: ProblemOut, headers: Any = None) -> JSONResponse:
    """Send a problem in the standard format."""
    if problem.status == HTTPStatus.SERVICE_UNAVAILABLE:
        headers = {"Retry-After": str(TRY_AGAIN_AFTER)}
    return JSONResponse(
        problem.model_dump(mode="json", exclude_none=True),
        problem.status,
        headers,
        media_type=PROBLEM_TYPE,
    )
