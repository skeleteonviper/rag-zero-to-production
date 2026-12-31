"""The login and the guard, with a fake login service that can also lie."""

import base64
import json
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx2
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from joserfc import jwt
from joserfc.jwk import RSAKey
from prometheus_client import REGISTRY

from api_support import OWN_PAGE, FakeSessionStore, make_service, visit
from handbook_assistant.api.application import create_app
from handbook_assistant.api.guard import PAGES, PUBLIC
from handbook_assistant.documents import Chunk
from handbook_assistant.errors import DatabaseError, SettingsError
from handbook_assistant.settings import Settings, load_settings

ISSUER = "https://login.example.com"
OURS = "https://handbook.example.com"
COOKIE = "__Host-handbook"
KEY = RSAKey.generate_key(2048, {"kid": "1"})
OTHER_KEY = RSAKey.generate_key(2048, {"kid": "1"})
SETTINGS: dict[str, Any] = {
    "public_url": OURS,
    "login_issuer": ISSUER,
    "login_client_id": "us",
    "login_client_secret": "secret",
    "login_editors": "writers, office",
}


class LoginService:
    """Plays the login service of a company. Tests change what it says."""

    def __init__(self) -> None:
        self.metadata: dict[str, Any] = {
            "issuer": ISSUER,
            "authorization_endpoint": f"{ISSUER}/auth",
            "token_endpoint": f"{ISSUER}/token",
            "jwks_uri": f"{ISSUER}/keys",
            "id_token_signing_alg_values_supported": ["RS256"],
        }
        self.claims: dict[str, Any] = {
            "iss": ISSUER,
            "sub": "42",
            "aud": "us",
            "exp": int(time.time()) + 300,
            "iat": int(time.time()),
            "name": "Anna Berg",
            "email": "anna@example.com",
            "groups": ["office"],
        }
        self.more: dict[str, Any] = {}  # what it says about a person at another address
        self.key = KEY
        self.sign = True
        self.sends_note = True
        self.is_down = False
        self.exchange: dict[str, str] = {}  # what we sent to get the note
        self.transport = httpx2.MockTransport(self._reply)

    def _reply(self, request: httpx2.Request) -> httpx2.Response:
        if self.is_down:
            raise httpx2.ConnectError("secret detail")
        match request.url.path:
            case "/.well-known/openid-configuration":
                return httpx2.Response(200, json=self.metadata)
            case "/keys":
                return httpx2.Response(200, json={"keys": [KEY.as_dict(private=False)]})
            case "/forbidden":
                return httpx2.Response(403)
            case "/userinfo":
                return httpx2.Response(200, json={"sub": self.claims["sub"]} | self.more)
        content = parse_qs(request.content.decode())
        self.exchange = {name: value for name, (value,) in content.items()}
        note = {"id_token": self._note()} if self.sends_note else {}
        return httpx2.Response(200, json={"access_token": "a", "token_type": "Bearer"} | note)

    def _note(self) -> str:
        if self.sign:
            return jwt.encode({"alg": "RS256", "kid": "1"}, self.claims, self.key)
        parts = ({"alg": "none"}, self.claims)
        texts = [base64.urlsafe_b64encode(json.dumps(one).encode()).rstrip(b"=") for one in parts]
        return b".".join([*texts, b""]).decode()


@pytest.fixture
def login_service() -> LoginService:
    return LoginService()


@pytest.fixture
def sessions() -> FakeSessionStore:
    return FakeSessionStore()


OpenBrowser = Callable[..., TestClient]


@pytest.fixture
def open_browser(
    chunks: list[Chunk], login_service: LoginService, sessions: FakeSessionStore
) -> OpenBrowser:
    """A browser that nobody has signed in with yet."""

    def open_it(**settings: Any) -> TestClient:
        service = make_service(chunks, sessions=sessions)
        app = create_app(service, Settings(**SETTINGS | settings), OURS, login_service.transport)
        return TestClient(app, base_url=OURS, headers=OWN_PAGE, follow_redirects=False)

    return open_it


def sign_in(
    browser: TestClient, login_service: LoginService, page: str = "/", **changes: str | None
) -> httpx2.Response:
    """Go to the login service, type the password there, and come back."""
    away = browser.get("/login/start", params={"page": page})
    assert away.headers["location"].startswith(f"{ISSUER}/auth?")
    sent = {
        name: value for name, (value,) in parse_qs(urlsplit(away.headers["location"]).query).items()
    }
    login_service.claims.setdefault("nonce", sent["nonce"])
    answer = {"code": "secret-code", "state": sent["state"]} | changes
    back = browser.get(
        "/login/callback", params={name: value for name, value in answer.items() if value}
    )
    return back


def refused(reply: httpx2.Response, message: str = "failed") -> bool:
    """Did this end at the login page, without a session?"""
    assert COOKIE not in reply.cookies
    return reply.headers["location"] == f"/login?message={message}&page=%2F"


def sign_ins(result: str) -> float:
    """How many attempts have ended like this, as the measurements say?"""
    return REGISTRY.get_sample_value("handbook_sign_ins_total", {"result": result}) or 0


# --- A good login ---


def test_a_person_signs_in_and_out(
    open_browser: OpenBrowser, login_service: LoginService, sessions: FakeSessionStore
) -> None:
    before = sign_ins("ok")
    browser = open_browser()
    to_login = browser.get("/documents")
    assert to_login.headers["location"] == f"{OURS}/login?page=%2Fdocuments"

    back = sign_in(browser, login_service, "/documents")
    assert back.headers["location"] == "/documents"
    (cookie,) = [
        line for line in back.headers.get_list("set-cookie") if line.startswith(f"{COOKIE}=")
    ]
    assert cookie.lower().split("; ")[1:] == [
        "httponly",
        "max-age=28800",
        "path=/",
        "samesite=lax",
        "secure",
    ]
    # The code is of use only for the browser that has started the login.
    assert login_service.exchange["code"] == "secret-code"
    assert len(login_service.exchange["code_verifier"]) >= 43
    (person,) = sessions.people
    assert (person.issuer, person.subject, person.name) == (ISSUER, "42", "Anna Berg")

    me = browser.get("/api/v1/me")
    assert me.json() == {
        "id": me.json()["id"],
        "name": "Anna Berg",
        "email": "anna@example.com",
        "may_edit": True,
        "has_tickets": True,
        "is_help_desk": False,
        "has_leave": True,
        "approves_leave": False,
    }
    token = browser.cookies[COOKIE]
    assert browser.post("/logout").headers["location"] == "/login?message=ended&page=%2F"
    # Also somebody who has kept the cookie is out.
    assert token not in sessions.sessions
    assert browser.get("/api/v1/me", headers={"Cookie": f"{COOKIE}={token}"}).status_code == 401
    assert browser.post("/logout").status_code == 303  # twice is fine
    assert sign_ins("ok") == before + 1


def test_the_login_asks_with_all_protections(open_browser: OpenBrowser) -> None:
    away = open_browser().get("/login/start")
    sent = parse_qs(urlsplit(away.headers["location"]).query)
    assert sent["redirect_uri"] == [f"{OURS}/login/callback"]
    assert sent["code_challenge_method"] == ["S256"]
    assert sent["state"] and sent["nonce"] and sent["code_challenge"]
    cookie = away.headers["set-cookie"].lower()
    assert all(part in cookie for part in ("__host-", "httponly", "samesite=lax", "secure"))


def test_a_new_login_ends_the_old_session(
    open_browser: OpenBrowser, login_service: LoginService, sessions: FakeSessionStore
) -> None:
    browser = open_browser()
    browser.cookies.set(COOKIE, "ben", domain="handbook.example.com")
    sign_in(browser, login_service)
    assert "ben" not in sessions.sessions


@pytest.mark.parametrize("page", ["https://evil.example", "//evil.example", "/\\evil.example"])
def test_a_link_cannot_send_people_to_another_site(
    open_browser: OpenBrowser, login_service: LoginService, page: str
) -> None:
    assert sign_in(open_browser(), login_service, page).headers["location"] == "/"


def test_the_login_starts_at_our_one_address(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks))
    reply = client.get("/login/start", headers={"Host": "localhost"})
    assert reply.headers["location"] == "http://127.0.0.1/login/start?page=%2F"


def test_a_server_in_front_of_ours_may_change_the_name(open_browser: OpenBrowser) -> None:
    reply = open_browser().get("/login/start", headers={"Host": "127.0.0.1:8000"})
    assert reply.headers["location"].startswith(f"{ISSUER}/auth?")


def test_the_wanted_page_is_remembered_after_a_failure(
    open_browser: OpenBrowser, login_service: LoginService
) -> None:
    before = sign_ins("failed")
    reply = sign_in(open_browser(), login_service, "/documents", state="wrong")
    assert reply.headers["location"] == "/login?message=failed&page=%2Fdocuments"
    assert sign_ins("failed") == before + 1


# --- Answers that we must not believe ---


@pytest.mark.parametrize(
    "lie",
    [
        {"iss": "https://evil.example"},
        {"aud": "another application"},
        {"exp": int(time.time()) - 3600},
        {"nonce": "from another login"},
        {"sub": None},
    ],
)
def test_a_wrong_note_is_refused(
    open_browser: OpenBrowser, login_service: LoginService, lie: dict[str, Any]
) -> None:
    login_service.claims |= lie
    login_service.claims = {
        name: value for name, value in login_service.claims.items() if value is not None
    }
    assert refused(sign_in(open_browser(), login_service))


@pytest.mark.parametrize(
    "change", [{"key": OTHER_KEY}, {"sign": False}, {"sends_note": False}], ids=str
)
def test_a_note_without_a_good_signature_is_refused(
    open_browser: OpenBrowser, login_service: LoginService, change: dict[str, Any]
) -> None:
    for name, value in change.items():
        setattr(login_service, name, value)
    assert refused(sign_in(open_browser(), login_service))


@pytest.mark.parametrize(
    "change",
    [
        {"state": "of another browser"},
        {"state": None},
        {"code": None, "error": "access_denied"},
        {"iss": "https://evil.example"},
    ],
    ids=str,
)
def test_a_wrong_answer_is_refused(
    open_browser: OpenBrowser, login_service: LoginService, change: dict[str, Any]
) -> None:
    assert refused(sign_in(open_browser(), login_service, **change))
    assert login_service.exchange == {}  # we did not even ask for the note


def test_the_answer_must_name_its_service_if_that_was_promised(
    open_browser: OpenBrowser, login_service: LoginService
) -> None:
    login_service.metadata["authorization_response_iss_parameter_supported"] = True
    browser = open_browser()
    assert refused(sign_in(browser, login_service))
    del login_service.claims["nonce"]
    assert sign_in(browser, login_service, iss=ISSUER).headers["location"] == "/"


def test_an_answer_works_only_once(open_browser: OpenBrowser, login_service: LoginService) -> None:
    browser = open_browser()
    answer = sign_in(browser, login_service)
    assert answer.headers["location"] == "/"
    assert refused(browser.get(answer.request.url.raw_path.decode()))


# --- Problems ---


def test_a_service_that_is_down_is_explained(
    open_browser: OpenBrowser, login_service: LoginService, caplog: pytest.LogCaptureFixture
) -> None:
    before = sign_ins("unavailable")
    login_service.is_down = True
    assert refused(open_browser().get("/login/start"), "later")
    assert f"The login service at {ISSUER} fails: ConnectError" in caplog.text
    assert "secret detail" not in caplog.text
    assert sign_ins("unavailable") == before + 1


def test_a_service_with_another_name_is_refused(
    open_browser: OpenBrowser, login_service: LoginService
) -> None:
    login_service.metadata["issuer"] = "https://evil.example"
    assert refused(open_browser().get("/login/start"), "later")


def test_a_blocked_person_stays_out(
    open_browser: OpenBrowser, login_service: LoginService, sessions: FakeSessionStore
) -> None:
    before = sign_ins("blocked")
    sessions.blocked.add("42")
    assert refused(sign_in(open_browser(), login_service), "blocked")
    assert sign_ins("blocked") == before + 1


def test_a_login_without_the_database_is_explained(
    open_browser: OpenBrowser,
    login_service: LoginService,
    sessions: FakeSessionStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = sign_ins("unavailable")

    def fail(*_: object) -> None:
        raise DatabaseError("private address")

    monkeypatch.setattr(sessions, "start", fail)
    monkeypatch.setattr(sessions, "user", lambda *_, **__: fail())
    monkeypatch.setattr(sessions, "end", fail)
    browser = open_browser()
    assert refused(sign_in(browser, login_service), "later")
    reply = browser.get("/api/v1/me", headers={"Cookie": f"{COOKIE}=anna"})
    assert (reply.status_code, reply.headers["retry-after"]) == (503, "10")
    assert "private" not in reply.text
    # The browser forgets the session in any case.
    reply = browser.post("/logout", headers={"Cookie": f"{COOKIE}=anna"})
    assert reply.headers["location"] == "/login?message=unsure&page=%2F"
    assert f'{COOKIE}=""; ' in reply.headers["set-cookie"]
    assert sign_ins("unavailable") == before + 1


def test_nobody_can_write_false_lines_into_the_log(
    open_browser: OpenBrowser, caplog: pytest.LogCaptureFixture
) -> None:
    browser = open_browser()
    assert refused(browser.get("/login/callback", params={"error": "x\n2026 INFO All is well"}))
    assert "All is well" not in caplog.text
    assert refused(browser.get("/login/callback", params={"error": "access_denied"}))
    assert "A login failed: OAuthError (access_denied)" in caplog.text


# --- Who may change documents ---


@pytest.mark.parametrize(
    ("claims", "claim", "groups"),
    [
        ({"groups": ["office", "sales"]}, "groups", {"office", "sales"}),
        ({"groups": "office"}, "groups", {"office"}),  # some services send a single text
        ({"groups": None}, "groups", set()),
        ({"groups": ["office", 7, None, "a\0"]}, "groups", {"office"}),
        ({"roles": ["sales"]}, "roles", {"sales"}),
        ({"email_verified": True}, "email", {"anna@example.com"}),
        ({}, "email", set()),  # with some services, people can type any address
    ],
)
def test_groups_decide_what_a_person_may_read(
    open_browser: OpenBrowser,
    login_service: LoginService,
    sessions: FakeSessionStore,
    claims: dict[str, Any],
    claim: str,
    groups: set[str],
) -> None:
    login_service.claims |= claims
    browser = open_browser(login_groups_claim=claim)
    sign_in(browser, login_service)
    assert sessions.people[0].groups == groups


@pytest.mark.parametrize(
    ("claims", "settings", "may_edit"),
    [
        ({"groups": ["office", "sales"]}, {}, True),
        ({"groups": "writers"}, {}, True),  # some services send a single text
        ({"groups": ["Office"]}, {}, False),
        ({"groups": None}, {}, False),
        ({}, {"login_editors": ""}, False),
        ({"email_verified": True}, {"login_editors": "anna@example.com"}, True),
        ({"email_verified": False}, {"login_editors": "anna@example.com"}, False),
        ({}, {"login_editors": "anna@example.com"}, False),
    ],
)
def test_only_the_right_people_may_edit(
    open_browser: OpenBrowser,
    login_service: LoginService,
    sessions: FakeSessionStore,
    claims: dict[str, Any],
    settings: dict[str, Any],
    may_edit: bool,
) -> None:
    if "@" in settings.get("login_editors", ""):
        settings = settings | {"login_editors_claim": "email"}
    login_service.claims |= claims
    sign_in(open_browser(**settings), login_service)
    assert sessions.people[0].may_edit is may_edit


def test_a_short_note_is_completed(
    open_browser: OpenBrowser, login_service: LoginService, sessions: FakeSessionStore
) -> None:
    for name in ("name", "email", "groups"):
        del login_service.claims[name]
    login_service.metadata["userinfo_endpoint"] = f"{ISSUER}/userinfo"
    login_service.more = {"name": "Anna", "email": "a@example.com", "groups": ["office"]}
    sign_in(open_browser(), login_service)
    (person,) = sessions.people
    assert (person.name, person.email, person.may_edit) == ("Anna", "a@example.com", True)


def test_the_signed_note_is_enough_when_nothing_more_can_be_read(
    open_browser: OpenBrowser,
    login_service: LoginService,
    sessions: FakeSessionStore,
    caplog: pytest.LogCaptureFixture,
) -> None:
    del login_service.claims["groups"]
    login_service.claims |= {"name": "Anna\0\u00a0" + "x" * 300, "_claim_names": {"groups": "src1"}}
    login_service.metadata["userinfo_endpoint"] = f"{ISSUER}/forbidden"
    assert sign_in(open_browser(), login_service).headers["location"] == "/"
    (person,) = sessions.people
    assert (person.name[:6], len(person.name), person.may_edit) == ("Anna x", 200, False)
    assert "does not tell us more about people: HTTPStatusError" in caplog.text
    assert "there are too many" in caplog.text


def test_more_about_somebody_else_is_refused(
    open_browser: OpenBrowser, login_service: LoginService
) -> None:
    del login_service.claims["groups"]
    login_service.metadata["userinfo_endpoint"] = f"{ISSUER}/userinfo"
    login_service.more = {"sub": "43", "groups": ["office"]}
    assert refused(sign_in(open_browser(), login_service))


@pytest.mark.parametrize(
    ("domain", "is_welcome"), [("example.com", True), ("example.org", False), (None, False)]
)
def test_only_accounts_of_the_company_may_sign_in(
    open_browser: OpenBrowser, login_service: LoginService, domain: str | None, is_welcome: bool
) -> None:
    login_service.claims["hd"] = domain
    reply = sign_in(open_browser(login_google_domain="example.com"), login_service)
    assert (reply.headers["location"] == "/") is is_welcome


# --- The guard ---


def test_everything_needs_a_login(chunks: list[Chunk]) -> None:
    client = visit(make_service(chunks), session="of nobody")
    app = client.app
    addresses = {
        (method, route.path.replace("{conversation_id}", "1").replace("{name:path}", "a.md"))
        for route in getattr(app, "routes", [])
        if isinstance(route, APIRoute)
        for method in route.methods or ()
    }
    protected = {one for one in addresses if one[1] not in PUBLIC}
    assert len(protected) >= 10
    for method, address in protected | {("GET", "/docs"), ("GET", "/openapi.json")}:
        reply = client.request(method, address)
        if address in PAGES:
            assert reply.headers["location"].startswith("http://127.0.0.1/login?page=")
        else:
            assert reply.status_code == 401, address
            assert reply.headers["content-type"] == "application/problem+json"


@pytest.mark.parametrize("address", ["/page/../api/v1/me", "/page/%2e%2e/api/v1/me", "//api/v1/me"])
def test_no_way_around_the_guard(chunks: list[Chunk], address: str) -> None:
    reply = visit(make_service(chunks), session="").get(f"http://127.0.0.1{address}")
    assert reply.status_code in (401, 404)


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Sec-Fetch-Site": "same-origin"}, 201),
        ({"Sec-Fetch-Site": "same-site"}, 403),
        ({"Sec-Fetch-Site": "cross-site"}, 403),
        ({"Sec-Fetch-Site": "cross-site", "Origin": "http://127.0.0.1"}, 403),
        ({"Sec-Fetch-Site": "none"}, 403),
        ({"Sec-Fetch-Site": "", "Origin": "http://127.0.0.1"}, 201),
        ({"Sec-Fetch-Site": "", "Origin": "https://evil.example"}, 403),
        ({"Sec-Fetch-Site": ""}, 403),
    ],
)
def test_other_sites_cannot_change_anything(
    chunks: list[Chunk], headers: dict[str, str], status: int
) -> None:
    client = visit(make_service(chunks))
    assert client.post("/api/v1/conversations", headers=headers).status_code == status


def test_a_page_that_looks_for_news_does_not_count_as_use(chunks: list[Chunk]) -> None:
    sessions = FakeSessionStore()
    client = visit(make_service(chunks, sessions=sessions))
    for headers, is_active in (({}, True), ({"Handbook-Automatic": "yes"}, False)):
        client.get("/api/v1/me", headers=headers)
        assert sessions.last_was_active is is_active


def test_a_reader_cannot_change_documents(chunks: list[Chunk], tmp_path: Any) -> None:
    client = visit(make_service(chunks, handbook_folder=tmp_path), session="ben")
    assert client.get("/api/v1/documents").status_code == 200
    for method in ("PUT", "DELETE"):
        reply = client.request(method, "/api/v1/documents/a.md")
        assert reply.status_code == 403
        assert "not change" in reply.json()["detail"]


def test_a_conversation_belongs_to_one_person(chunks: list[Chunk]) -> None:
    service = make_service(chunks)
    anna, ben = visit(service, "anna"), visit(service, "ben")
    conversation_id = anna.post("/api/v1/conversations").json()["id"]
    address = f"/api/v1/conversations/{conversation_id}"
    asked = {"question": "Dogs?", "conversation_id": conversation_id}
    for reply in (ben.get(address), ben.delete(address), ben.post("/api/v1/answers", json=asked)):
        assert reply.status_code == 404
    assert anna.get(address).json()["exchanges"] == []


# --- Settings ---


def test_no_login_without_a_secret(open_browser: OpenBrowser) -> None:
    """The secret also signs our cookies. With an empty one, everybody could sign them."""
    with pytest.raises(SettingsError, match="LOGIN_CLIENT_SECRET"):
        open_browser(login_client_secret="")


def test_the_local_login_is_ready_to_use() -> None:
    settings = load_settings()
    assert settings.login_issuer == "http://127.0.0.1:5556/dex"
    assert settings.login_editors == "handbook-editors"


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("https://Handbook.Example.com/", "https://handbook.example.com"),
        ("https://example.com:443", "https://example.com"),
        ("https://example.com:8443", "https://example.com:8443"),
    ],
)
def test_our_address_is_written_as_browsers_do(typed: str, expected: str) -> None:
    settings: dict[str, Any] = {**SETTINGS, "public_url": typed}
    assert Settings(**settings).public_url == expected


@pytest.mark.parametrize("page", ["/", "/documents", "/tickets", "/leave", "/privacy", "/docs"])
def test_every_page_leads_to_the_login_and_back(
    open_browser: OpenBrowser, login_service: LoginService, page: str
) -> None:
    browser = open_browser()
    reply = browser.get(page)
    assert reply.status_code == 303
    assert reply.headers["location"].endswith(f"/login?{urlencode({'page': page})}")
    assert sign_in(browser, login_service, page).headers["location"] == page


@pytest.mark.parametrize(
    ("settings", "problem"),
    [
        ({"PUBLIC_URL": "https://handbook.example.com"}, "LOGIN_ISSUER is needed"),
        ({"PUBLIC_URL": "http://handbook.example.com"}, "PUBLIC_URL must start with https"),
        ({"PUBLIC_URL": "https://example.com/handbook"}, "PUBLIC_URL must look like"),
        ({"PUBLIC_URL": "handbook"}, "PUBLIC_URL must look like"),
        ({"PUBLIC_URL": "https://example.com#a"}, "PUBLIC_URL must look like"),
        ({"PUBLIC_URL": "https://a@example.com"}, "PUBLIC_URL must look like"),
        ({"PUBLIC_URL": "http://[::1]:8000"}, "PUBLIC_URL must look like"),
        ({"PUBLIC_URL": "https://example.com:x"}, "PUBLIC_URL|Port|port"),
        ({"PUBLIC_URL": "https://b\u00fccher.example"}, "as browsers send it"),
        ({"LOGIN_EDITORS": "office"}, "LOGIN_ISSUER is missing"),
        ({"LOGIN_HELP_DESK": "office"}, "LOGIN_ISSUER is missing"),
        ({"LOGIN_LEAVE_APPROVERS": "office"}, "LOGIN_ISSUER is missing"),
        ({"LOGIN_CLIENT_SECRET": "secret"}, "LOGIN_ISSUER is missing"),
        (
            {
                "LOGIN_ISSUER": ISSUER,
                "LOGIN_CLIENT_ID": "us",
                "LOGIN_CLIENT_SECRET": "secret",
                "LOGIN_SCOPES": "email",
            },
            "must contain",
        ),
        ({"LOGIN_ISSUER": "http://login.example.com"}, "LOGIN_ISSUER must start with https"),
        ({"LOGIN_ISSUER": ISSUER, "LOGIN_CLIENT_SECRET": "secret"}, "LOGIN_CLIENT_ID"),
        (
            {
                "LOGIN_ISSUER": "https://accounts.google.com",
                "LOGIN_CLIENT_ID": "us",
                "LOGIN_CLIENT_SECRET": "secret",
            },
            "LOGIN_GOOGLE_DOMAIN",
        ),
    ],
)
def test_unsafe_settings_are_refused(
    monkeypatch: pytest.MonkeyPatch, settings: dict[str, str], problem: str
) -> None:
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(SettingsError, match=problem):
        load_settings()
