"""Deliver the web pages. Their files are in the folder "page"."""

import mimetypes
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

FOLDER = Path(__file__).parent / "page"

HEADERS = {
    # The page may only load our own files and only talk to our own server. Even if somebody
    # smuggles a script into it one day, the browser refuses to run it.
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "same-origin",  # do not tell other sites where a person came from
    "X-Content-Type-Options": "nosniff",  # do not guess what a file is
    # Ask if a file has changed before using a saved copy. So nobody keeps an old page.
    "Cache-Control": "no-cache",
}

# Windows looks up these types in its registry, where other programs sometimes change them.
# With a wrong type, the browser refuses the file.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


class _PageFiles(StaticFiles):
    """The files of the page, each with our headers."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers.update(HEADERS)
        return response


def add_pages(app: FastAPI) -> None:
    """Show the chat page at the first address of the server, and the other pages next to it."""

    @app.get("/", include_in_schema=False)
    async def chat_page() -> FileResponse:
        return FileResponse(FOLDER / "index.html", headers=HEADERS)

    @app.get("/login", include_in_schema=False)
    async def login_page() -> FileResponse:
        return FileResponse(FOLDER / "login.html", headers=HEADERS)

    @app.get("/documents", include_in_schema=False)
    async def documents_page() -> FileResponse:
        return FileResponse(FOLDER / "documents.html", headers=HEADERS)

    @app.get("/tickets", include_in_schema=False)
    async def tickets_page() -> FileResponse:
        return FileResponse(FOLDER / "tickets.html", headers=HEADERS)

    @app.get("/leave", include_in_schema=False)
    async def leave_page() -> FileResponse:
        return FileResponse(FOLDER / "leave.html", headers=HEADERS)

    @app.get("/privacy", include_in_schema=False)
    async def privacy_page() -> FileResponse:
        return FileResponse(FOLDER / "privacy.html", headers=HEADERS)

    app.mount("/page", _PageFiles(directory=FOLDER))
