"""Sign people in with the login service of their company, and sign them out.

This is OpenID Connect, the standard behind "Sign in with Google" or "with Microsoft":

1. We send the browser to the login service. The password is typed there, and we never see it.
2. The service sends the browser back to us with a code that works once.
3. Our server exchanges the code for a signed note that says who the person is.
4. We check the note, start a session, and give the browser its token in a cookie.

The library Authlib does the difficult checks: that the answer belongs to this browser (state and
PKCE), and that the note is new (nonce and expiry), from the right service (issuer and signature)
and for us (audience).
"""

import hashlib
import hmac
import logging
import re
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx2
from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response
from starlette.middleware.sessions import SessionMiddleware

from handbook_assistant.api.guard import PAGES, cookie_name
from handbook_assistant.api.service import QuestionService
from handbook_assistant.errors import BlockedUserError, DatabaseError, LoginError
from handbook_assistant.monitoring import SIGN_INS
from handbook_assistant.session_store import Person
from handbook_assistant.settings import THIS_COMPUTER, Settings, split_names

log = logging.getLogger(__name__)

# How long a person may take to type the password.
LOGIN_SECONDS = 600

# Longer names and addresses are cut, so that nobody can fill our pages or the database with one.
MOST_LETTERS = 200

# How long we wait for the login service.
SERVICE_SECONDS = 10


def add_login(
    app: FastAPI,
    service: QuestionService,
    settings: Settings,
    public_url: str,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> None:
    """Add the addresses to sign in and out. Tests give a transport, to be the login service."""
    is_safe = public_url.startswith("https:")
    session_cookie = cookie_name(public_url)
    secret = settings.login_client_secret.get_secret_value()
    provider = OAuth().register(
        "handbook",
        client_id=settings.login_client_id,
        client_secret=secret,
        server_metadata_url=f"{settings.login_issuer.rstrip('/')}/.well-known/openid-configuration",
        issuer=settings.login_issuer,  # refuse a service that calls itself something else
        client_kwargs={
            "scope": settings.login_scopes,
            "code_challenge_method": "S256",  # PKCE: a stolen code is worth nothing
            "timeout": SERVICE_SECONDS,
            **({"transport": transport} if transport else {}),
        },
    )
    # Between step 1 and step 3, the browser keeps what we need to check the answer, in a cookie
    # that nobody can change without this key. All our servers calculate the same key.
    app.add_middleware(
        SessionMiddleware,
        secret_key=hmac.digest(secret.encode(), b"login in progress", hashlib.sha256).hex(),
        session_cookie=f"{session_cookie}-login",
        max_age=LOGIN_SECONDS,
        same_site="lax",  # the browser must send it when it comes back from the login service
        https_only=is_safe,
    )

    @app.get("/login/start", include_in_schema=False)
    async def start(request: Request, page: str = "/") -> Response:
        """Step 1: send the browser to the login service."""
        # Never send people to an address that somebody put into a link, only to our own pages.
        page = page if page in PAGES else "/"
        # On your own computer, 127.0.0.1 and localhost are different places for a cookie. Go to
        # the one where the login service sends people back to.
        ours = urlsplit(public_url)
        if ours.hostname in THIS_COMPUTER and request.headers.get("host") != ours.netloc:
            return RedirectResponse(f"{public_url}/login/start?{urlencode({'page': page})}", 303)
        request.session.clear()
        request.session["page"] = page
        try:
            redirect: Response = await provider.authorize_redirect(
                request, f"{public_url}/login/callback"
            )
        except (OAuthError, httpx2.HTTPError, ValueError, RuntimeError) as error:
            # Name only the kind of error: details can contain codes.
            log.error("The login service at %s fails: %s", settings.login_issuer, _name(error))
            SIGN_INS.labels("unavailable").inc()
            return _back_to_login("later", page)
        return redirect

    @app.get("/login/callback", include_in_schema=False)
    async def callback(request: Request) -> Response:
        """Steps 2 to 4: the browser comes back from the login service."""
        page = request.session.get("page", "/")
        try:
            person = await _ask_who_it_is(provider, request, settings)
            old = request.cookies.get(session_cookie)
            token = await run_in_threadpool(service.sign_in, person, old)
        except BlockedUserError as error:
            log.warning("Refused a login: %s", error)
            SIGN_INS.labels("blocked").inc()
            return _back_to_login("blocked", page)
        except DatabaseError as error:
            log.error("Nobody can sign in: %s", error)
            SIGN_INS.labels("unavailable").inc()
            return _back_to_login("later", page)
        except (LoginError, OAuthError, httpx2.HTTPError, ValueError, RuntimeError) as error:
            log.warning("A login failed: %s", _name(error))
            SIGN_INS.labels("failed").inc()
            return _back_to_login("failed", page)
        finally:
            request.session.clear()  # it has done its work, also after a failure
        SIGN_INS.labels("ok").inc()
        response = RedirectResponse(page, 303)
        response.set_cookie(
            session_cookie,
            token,
            max_age=settings.session_hours * 3600,
            secure=is_safe,
            httponly=True,  # no script can read it
            samesite="lax",  # other sites can link to us, but not send anything in your name
        )
        return response

    @app.post("/logout", include_in_schema=False)
    async def logout(request: Request) -> Response:
        """End the session on our side, not only in the browser."""
        message = "ended"
        if token := request.cookies.get(session_cookie):
            try:
                await run_in_threadpool(service.sign_out, token)
            except DatabaseError as error:
                # At least the browser must forget it, or the next person would be signed in.
                log.error("A session could not be ended: %s", error)
                message = "unsure"
        response = _back_to_login(message)
        response.delete_cookie(session_cookie, secure=is_safe, httponly=True, samesite="lax")
        return response


async def _ask_who_it_is(provider: Any, request: Request, settings: Settings) -> Person:
    """Exchange the code, and return who has signed in. Raise an error when anything is wrong."""
    # The library does not check this one yet (RFC 9207): the answer says which service it is from.
    metadata = await provider.load_server_metadata()
    issuer = request.query_params.get("iss")
    expects_issuer = metadata.get("authorization_response_iss_parameter_supported", False)
    if (issuer or expects_issuer) and issuer != settings.login_issuer:
        raise LoginError("The answer comes from another login service.")

    token = await provider.authorize_access_token(request)
    signed = token.get("userinfo")  # the content of the signed note, after all checks
    if not signed:
        raise LoginError("The login service did not say who it is.")
    claims = dict(signed)
    group_claims = {settings.login_groups_claim, settings.login_editors_claim}
    if not {"name", "email"} | group_claims <= claims.keys() and "userinfo_endpoint" in metadata:
        # Some services, such as Okta, keep the note short and give the rest at another address.
        try:
            claims = {**await provider.userinfo(token=token), **claims}
        except (httpx2.HTTPError, ValueError) as error:
            # We know who it is, and that is enough to ask questions. Without their groups, a person
            # reads only what everyone may read.
            log.warning("The login service does not tell us more about people: %s", _name(error))
    if group_claims & (claims.get("_claim_names") or {}).keys():
        # Microsoft does this for somebody with very many groups. They can read less, never more.
        log.warning(
            "The login service did not name the groups of a person, because there are too many. "
            "Let it send only the groups that belong to this application."
        )

    # Everybody can have a Google account, so we ask for the domain of the company. It must be in
    # the signed note.
    domain = settings.login_google_domain
    if domain and signed.get("hd") != domain:
        raise LoginError("This account does not belong to the company.")
    return Person(
        issuer=signed["iss"],
        subject=signed["sub"],
        name=_clean(claims.get("name") or claims.get("email")) or "Unknown name",
        email=_clean(claims.get("email")),
        may_edit=bool(
            _names(claims, settings.login_editors_claim) & split_names(settings.login_editors)
        ),
        groups=_names(claims, settings.login_groups_claim),
    )


def _clean(text: object) -> str:
    """Remove signs that nobody can see, because the database refuses some of them."""
    words = " ".join(str(text or "").split())  # there are many kinds of spaces
    return "".join(sign for sign in words if sign.isprintable())[:MOST_LETTERS]


def _names(claims: dict[str, Any], claim: str) -> frozenset[str]:
    """Return the groups of a person, or another thing that the login service says about them.

    When it says nothing, this is empty, and the person has no special rights.
    """
    if claim == "email" and claims.get("email_verified") is not True:
        return frozenset()  # with some services, people can type any address
    value = claims.get(claim)
    names = value if isinstance(value, list) else [value]
    # The database refuses the character \0.
    return frozenset(name for name in names if isinstance(name, str) and "\0" not in name)


def _back_to_login(message: str, page: str = "/") -> Response:
    """Show the login page with one of its messages, and remember the page. See login.js."""
    return RedirectResponse(f"/login?{urlencode({'message': message, 'page': page})}", 303)


def _name(error: Exception) -> str:
    """Return a safe text for the log. Details could contain codes, or false lines for our log."""
    if isinstance(error, LoginError):
        return str(error)  # our own words
    kind = type(error).__name__
    code = getattr(error, "error", None)  # such as "access_denied"
    return f"{kind} ({code})" if re.fullmatch("[a-z_]{1,50}", str(code)) else kind
