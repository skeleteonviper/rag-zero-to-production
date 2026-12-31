"""Problems that we expect and can explain to the person using the application."""

import math


class HandbookAssistantError(Exception):
    """Base for all our own errors, so that callers can catch them together."""


class SettingsError(HandbookAssistantError):
    """A setting is missing or wrong."""


class DocumentError(HandbookAssistantError):
    """The company documents cannot be read."""


class UnreadableFileError(DocumentError):
    """The file cannot be opened at this moment. Perhaps it can be later."""


class SecretKeyError(DocumentError):
    """The document contains a secret key, so also its old version must leave the search."""


class DocumentNameError(DocumentError):
    """We cannot accept a document with this name or without content."""


class DocumentTooLargeError(DocumentError):
    """The document is larger than we allow."""


class SameNameError(DocumentError):
    """Another document has almost the same name."""


class UnknownDocumentError(HandbookAssistantError):
    """There is no document with this name."""


class AccessRulesError(HandbookAssistantError):
    """The rules about who may read which documents are missing or wrong."""


class StorageError(HandbookAssistantError):
    """The handbook folder cannot be read or changed."""


class DatabaseError(HandbookAssistantError):
    """The database cannot be used, or does not hold what we need."""


class NoConnectionError(DatabaseError):
    """The database does not answer, so there is no use in asking it something else now."""


class OtherWriterError(DatabaseError):
    """Another program is changing the stored handbook at this moment."""


class EvaluationError(HandbookAssistantError):
    """The questions or the saved score cannot be used."""


class UnknownAnswerError(HandbookAssistantError):
    """There is no such answer, or it belongs to somebody else."""


class UnknownConversationError(HandbookAssistantError):
    """There is no conversation with this id. Perhaps somebody has deleted it."""


class UnknownTicketError(HandbookAssistantError):
    """There is no such ticket, or it is already closed, or it belongs to somebody else."""


class TicketAlreadySentError(HandbookAssistantError):
    """The person has already sent this ticket, but with another text."""


class AnotherPersonError(HandbookAssistantError):
    """The page belongs to one person, but by now somebody else is signed in with this browser."""


class NoHelpDeskError(HandbookAssistantError):
    """The settings name no group that handles tickets, so there are none."""


class UnknownLeaveError(HandbookAssistantError):
    """There is no such request for leave, or it belongs to somebody else."""


class WrongLeaveError(HandbookAssistantError):
    """Something is wrong with a request for leave, or a decision. The text is for the person."""


class LeaveConflictError(HandbookAssistantError):
    """Something else has already happened to this request. The text is for the person."""


class NoApproversError(HandbookAssistantError):
    """The settings name no group that decides about leave, so nobody can ask for it here."""


class LoginError(HandbookAssistantError):
    """The login service gave an answer that we do not accept."""


class BlockedUserError(HandbookAssistantError):
    """This person may not use the assistant any more."""


class UnknownUserError(HandbookAssistantError):
    """There is no user with this id."""


class NotSignedInError(HandbookAssistantError):
    """This needs a login, and there is none, or it has ended."""


class NotAllowedError(HandbookAssistantError):
    """The person is signed in, but has no right to do this."""


class HelpDeskOnlyError(NotAllowedError):
    """Only the people of the IT desk may do this."""


class ApproversOnlyError(NotAllowedError):
    """Only a manager may do this."""


class OwnRequestError(NotAllowedError):
    """Nobody decides about their own request."""


class ForeignRequestError(HandbookAssistantError):
    """Another web site tried to change something in the name of a person."""


class BusyError(HandbookAssistantError):
    """Too many people are asking at the same moment."""


class LimitError(HandbookAssistantError):
    """Somebody has used the assistant as often as they may. The text is for this person."""

    def __init__(self, reason: str, retry_after: int) -> None:
        minutes, hours = math.ceil(retry_after / 60), math.ceil(retry_after / 3600)
        wait = f"{minutes} minutes" if minutes < 120 else f"{hours} hours"
        super().__init__(f"{reason} You can try again in {'a minute' if minutes < 2 else wait}.")
        self.retry_after = retry_after  # in seconds


class ModelError(HandbookAssistantError):
    """A model could not be used: the answer model, the embedding model or the reranker."""


class ModelUnavailableError(ModelError):
    """The model does not answer at all. So there is no use in asking it something else now."""
