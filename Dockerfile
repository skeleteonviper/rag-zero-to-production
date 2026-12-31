# Builds the image that runs everywhere: our program with everything it needs, and nothing else.
#
#   docker build --tag handbook-assistant .
#
# The long numbers are fingerprints of exact versions, so that the same file always gives the same
# image. Dependabot suggests newer ones.

# --- First stage: put everything together. Nothing of its tools gets into the final image ---

FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM python:3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS build
COPY --from=uv /uv /usr/local/bin/uv
# Compile now, because later nobody may write into the image. And use the Python that is here.
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_CACHE=1 UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# First only the packages. Docker keeps this step, and repeats it only when these files change. So a
# change of our own code takes seconds, and not minutes.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --no-install-project

COPY src src
RUN uv sync --locked --no-dev

# The small reranker belongs into the image too. So the program starts without the internet, and
# every copy uses the same one.
RUN .venv/bin/python -c "import httpx; from handbook_assistant.reranker import create_reranker; \
from handbook_assistant.settings import Settings; create_reranker(Settings(), httpx.Client())"

# --- Second stage: the image ---

FROM python:3.12-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
# An account without any rights. Our files belong to the administrator, so the program cannot change
# itself, and neither can somebody who has broken into it.
RUN groupadd --system --gid 10001 handbook \
    && useradd --system --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin handbook
WORKDIR /app
COPY --from=build /app ./
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HUB_OFFLINE=1 \
    HANDBOOK_FOLDER=/handbook
USER 10001
CMD ["handbook", "serve"]
