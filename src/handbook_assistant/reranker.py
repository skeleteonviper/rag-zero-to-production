"""Read the question and each piece together, and say how well the piece answers it.

An embedding model reads the question and the pieces separately, which makes it fast enough to
compare thousands. A reranker reads them side by side, like a person would. That is slower but
more exact, so it only looks at the few pieces that search suggests.
"""

import logging
import math
from typing import Any, Protocol

import httpx

from handbook_assistant.errors import ModelError
from handbook_assistant.model_service import ModelService, key_header
from handbook_assistant.settings import Settings


class Reranker(Protocol):
    """Anything that can judge how well a text answers a question. Tests use a fake one."""

    def score(self, question: str, texts: list[str]) -> list[float]:
        """Return one number per text, in the same order. Higher means a better answer."""
        ...


class LocalReranker:
    """Runs a small model inside this application. It needs no other program and no key."""

    def __init__(self, settings: Settings) -> None:
        # Loading this library takes a moment, so we only do it when it is really needed.
        try:
            from fastembed.rerank.cross_encoder import TextCrossEncoder
            from loguru import logger
        except ImportError:  # for example on a Mac with an Intel chip
            raise ModelError(
                "The local reranker cannot run on this computer. Set RERANKER_PROVIDER=none, "
                "or use a hosted one."
            ) from None

        # These libraries print technical notes. Our own message below says what to do.
        logger.disable("fastembed")
        logging.getLogger("huggingface_hub").setLevel(logging.ERROR)

        # We check the name ourselves, because the library reports a wrong name and a failed
        # download with the same kind of error.
        known = {
            model["model"]: model["license"] for model in TextCrossEncoder.list_supported_models()
        }
        if settings.reranker_name not in known:
            # Suggest only models that a company may use. "nc" means "non-commercial".
            allowed = [name for name, terms in known.items() if "-nc" not in terms]
            raise ModelError(
                f'The local reranker does not know the model "{settings.reranker_name}". '
                f"Set RERANKER_NAME to one of these: {', '.join(allowed)}."
            )
        try:
            # The first time, this downloads the model. Later it is read from the folder.
            self._model: Any = TextCrossEncoder(
                settings.reranker_name, cache_dir=str(settings.models_folder.absolute())
            )
        except Exception as error:  # the library passes on many kinds of errors
            raise ModelError(
                f"Could not load the reranker ({type(error).__name__}). The first time, it needs "
                "the internet to download the model. If it still fails, delete the folder "
                f"{settings.models_folder} and try again. To work without a reranker, set "
                "RERANKER_PROVIDER=none."
            ) from None

    def score(self, question: str, texts: list[str]) -> list[float]:
        """Return one number per text, in the same order. Higher means a better answer."""
        try:
            return [float(score) for score in self._model.rerank(question, texts)]
        except Exception as error:  # the library passes on many kinds of errors
            raise ModelError(f"The local reranker failed ({type(error).__name__}).") from None


class HostedReranker:
    """Works with Cohere, Jina, vLLM and others that use the same "rerank" format."""

    def __init__(self, settings: Settings, client: httpx.Client) -> None:
        self._url = f"{settings.reranker_url}/rerank"
        self._service = ModelService(client, "RERANKER")
        self._name = settings.reranker_name
        self._headers = key_header(settings.reranker_api_key.get_secret_value())

    def score(self, question: str, texts: list[str]) -> list[float]:
        """Return one number per text, in the same order. Higher means a better answer."""
        body = {"model": self._name, "query": question, "documents": texts, "top_n": len(texts)}
        data = self._service.post(self._url, self._headers, body)
        try:
            # The service sends the best one first. "index" says which text it was.
            scores = {item["index"]: float(item["relevance_score"]) for item in data["results"]}
            ordered = [scores[number] for number in range(len(texts))]
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ModelError("The reranker sent a reply we could not read.") from None
        # "Not a number" cannot be compared, so the order would be wrong without any error.
        if not all(math.isfinite(score) for score in ordered):
            raise ModelError("The reranker sent a score that is not a number.")
        return ordered


def create_reranker(settings: Settings, client: httpx.Client) -> Reranker | None:
    """Create the reranker from the settings. None means that search works without one."""
    if settings.reranker_provider == "none":
        return None
    if settings.reranker_provider == "local":
        return LocalReranker(settings)
    return HostedReranker(settings, client)
