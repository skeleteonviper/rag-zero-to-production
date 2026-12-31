"""The guard in front of every address: who is asking, how often, and does it come from our page?

Everything needs a login, except the few addresses in PUBLIC. So a new address is protected from
its first day, also when somebody forgets to think about it.
"""

from collections.abc import Callable
from typing import Annotated
from urllib.parse import urlencode

import anyio
from fastapi import Depends, Request
from fastapi.responses import RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from handbook_assistant.api.pace import MOST_PLACES, Pace, place_of
from handbook_assistant.api.problems import refuse
from handbook_assistant.errors import (
    AnotherPersonError,
    ForeignRequestError,
    HandbookAssistantError,
    LimitError,
    NotAllowedError,
    NotSignedInError,
)
from handbook_assistant.session_store import User

# The pages that people open. Without a login, we send them to the login page, and afterwards back.
PAGES = ("/", "/documents", "/tickets", "/leave", "/privacy", "/docs")

PUBLIC = (
    "/login",
    "/login/start",
    "/login/callback",
    "/logout",  # also when the session has already ended
    "/health/live",
    "/health/ready",
)
PUBLIC_FILES = "/page/"  # the files of the pages. They are the same for everybody

# Our pages send this with requests that they make by themselves, for example to look for news.
AUTOMATIC = "handbook-automatic"

# And this with every request, as soon as they know it: the id of the person who sees the page.
PERSON = "handbook-person"

# So many requests at once may ask the database who somebody is. When it does not answer, the
# others wait here, and leave enough threads for the login page and the health check.
LOOKUPS_AT_ONCE = 10

READING = ("GET", "HEAD", "OPTIONS")  # these never change anything


def cookie_name(public_url: str) -> str:
    """Return the name of the cookie with the token of the session.

    With this beginning, a browser only accepts the cookie over https, and from nobody but us. On
    your own computer there is no https, and also nobody in between who could listen.
    """
    return "__Host-handbook" if public_url.startswith("https:") else "handbook"


class Guard:
    """Looks at each request before the application does."""

    def __init__(
        self,
        app: ASGIApp,
        find_user: Callable[[str, bool], User | None],
        public_url: str,
        most_per_person: int,
        most_per_address: int,
    ) -> None:
        self._app = app
        self._find_user = find_user
        self._public_url = public_url
        self._cookie = cookie_name(public_url)
        self._people = Pace(most_per_person)
        self._addresses = Pace(most_per_address)
        self._lookups = anyio.CapacityLimiter(LOOKUPS_AT_ONCE)
        self._guesses = Pace(most_per_address)  # with a cookie that is wrong
        # The cookies that were right before, and whose they are. Nobody else gets in here.
        self._known: dict[str, str] = {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass the request on, or answer it with a problem."""
        if scope["type"] == "lifespan":  # the start and the end of the server, not a request
            await self._app(scope, receive, send)
            return
        request = Request(scope, receive)
        path = request.url.path
        place = place_of(request.client.host if request.client else "")
        try:
            if request.method not in READING:
                self._check_sender(request)
            if path in PUBLIC:
                self._addresses.count(place)
            elif not path.startswith(PUBLIC_FILES):
                request.state.user = await self._ask_who_it_is(request, place)
        except HandbookAssistantError as error:
            if isinstance(error, NotSignedInError | ForeignRequestError):
                try:
                    self._addresses.count(place)
                except LimitError as limit:
                    error = limit
            if isinstance(error, NotSignedInError) and path in PAGES and request.method == "GET":
                # The full address, because the login works at only one: also when somebody typed
                # 127.0.0.1 instead of localhost.
                login = f"{self._public_url}/login?{urlencode({'page': path})}"
                await RedirectResponse(login, 303)(scope, receive, send)
            else:
                await refuse(error)(scope, receive, send)
            return
        await self._app(scope, receive, send)

    async def _ask_who_it_is(self, request: Request, place: str) -> User:
        """Return who is signed in. Raise NotSignedInError if nobody is.

        Everything is counted before we ask the database. So also many requests at the same moment
        cannot keep it busy.
        """
        if not (token := request.cookies.get(self._cookie)):
            raise NotSignedInError("There is no cookie.")
        if person := self._known.get(token):
            self._people.count(person)
        else:
            # Perhaps it is invented. The people in the same office who were here before do not
            # notice when somebody tries too many.
            self._guesses.count(place)
        user = await anyio.to_thread.run_sync(
            self._find_user, token, AUTOMATIC not in request.headers, limiter=self._lookups
        )
        if not user:
            self._known.pop(token, None)
            raise NotSignedInError("Nobody is signed in.")
        if not person:
            self._guesses.give_back(place)
            if len(self._known) >= MOST_PLACES:
                self._known.clear()  # nobody notices, unless there is a flood at this moment
            self._known[token] = str(user.id)
            self._people.count(str(user.id))
        # Several people may share a browser. A page that is still open must not send a ticket of
        # Anna in the name of Ben, who has signed in since then in another window.
        if request.headers.get(PERSON, str(user.id)) != str(user.id):
            raise AnotherPersonError
        return user

    def _check_sender(self, request: Request) -> None:
        """Refuse a change that another web site sends with the help of a signed-in browser.

        A browser adds our cookie to requests that other sites start. But it also says where a
        request comes from, and no page can change that.
        """
        site = request.headers.get("sec-fetch-site")
        if site:
            is_ours = site == "same-origin"
        else:  # an old browser
            is_ours = request.headers.get("origin") == self._public_url
        if not is_ours:
            raise ForeignRequestError(f"A change came from another site ({site or 'unknown'}).")


def _signed_in(request: Request) -> User:
    """Return the person that the guard has found."""
    user: User = request.state.user
    return user


SignedIn = Annotated[User, Depends(_signed_in)]


def _editor(user: SignedIn) -> User:
    """Let only the people pass who may change the documents."""
    if not user.may_edit:
        raise NotAllowedError(f"User {user.id} may not change documents.")
    return user


Editor = Depends(_editor)
