"""Problems that we expect and can explain to the person using the application."""


class HandbookAssistantError(Exception):
    """Base for all our own errors, so that callers can catch them together."""


class SettingsError(HandbookAssistantError):
    """A setting is missing or wrong."""


class DocumentError(HandbookAssistantError):
    """The company documents cannot be read."""


class UnreadableFileError(DocumentError):
    """The file cannot be opened at this moment. Perhaps it can be later."""


class DocumentNameError(DocumentError):
    """We cannot accept a document with this name or without content."""


class DocumentTooLargeError(DocumentError):
    """The document is larger than we allow."""


class SameNameError(DocumentError):
    """Another document has almost the same name."""


class UnknownDocumentError(HandbookAssistantError):
    """There is no document with this name."""


class StorageError(HandbookAssistantError):
    """The handbook folder cannot be read or changed."""


class DatabaseError(HandbookAssistantError):
    """The database cannot be used, or does not hold what we need."""


class OtherWriterError(DatabaseError):
    """Another program is changing the stored handbook at this moment."""


class EvaluationError(HandbookAssistantError):
    """The questions or the saved score cannot be used."""


class UnknownConversationError(HandbookAssistantError):
    """There is no conversation with this id. Perhaps somebody has deleted it."""


class BusyError(HandbookAssistantError):
    """Too many people are asking at the same moment."""


class ModelError(HandbookAssistantError):
    """A model could not be used: the answer model or the embedding model."""
