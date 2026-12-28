"""Problems that we expect and can explain to the person using the application."""


class HandbookAssistantError(Exception):
    """Base for all our own errors, so that callers can catch them together."""


class SettingsError(HandbookAssistantError):
    """A setting is missing or wrong."""


class DocumentError(HandbookAssistantError):
    """The company documents cannot be read."""


class EvaluationError(HandbookAssistantError):
    """The questions or the saved score cannot be used."""


class ModelError(HandbookAssistantError):
    """A model could not be used: the answer model or the embedding model."""
