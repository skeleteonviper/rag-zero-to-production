"""Start the whole installation of deploy/, and use it like people and like attackers.

    uv run pytest deploy --no-cov

It takes some minutes, needs Docker and the ports 80 and 443, and removes everything at the end. It
is the same as in compose.try.yaml, with three differences: a small handbook of its own, a lower
limit for requests, and a stand-in for the models. So it needs no Ollama, and we decide when a model
hangs.
"""

import json
import os
import re
import secrets
import shutil
import ssl
import subprocess
import threading
import time
import tomllib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import pytest
from crowd import invent_people, use_together

DEPLOY = Path(__file__).parents[1]
HANDBOOK = "https://handbook.localhost"
NAME = "handbook-test"  # so that it never touches a real installation or a trial
OWN_PAGE = {"Sec-Fetch-Site": "same-origin"}
RELEASES = "ghcr.io/skeleteonviper/rag-zero-to-production"
MOST_REQUESTS = 100  # from one address in a minute

# For the test with many people at the same time. To measure a computer, name other numbers:
#   LOAD_PEOPLE=10,50,100 uv run pytest deploy --no-cov -s -k many_people
LOAD_PEOPLE = [int(number) for number in os.environ.get("LOAD_PEOPLE", "20").split(",")]
LOAD_SECONDS = float(os.environ.get("LOAD_SECONDS", "20"))
LOAD_PLACES = 32  # the most that QUESTIONS_AT_ONCE allows
LOAD_MODEL_SECONDS = 3.0  # like a fast hosted model

# What somebody could try who has broken into the server.
READ_ALL = (
    "from handbook_assistant.settings import load_settings;"
    "from handbook_assistant.database import connect;"
    "c = connect(load_settings()); print(c.execute('SELECT * FROM chunks').fetchall())"
)


class Models(BaseHTTPRequestHandler):
    """Plays the answer model and the embedding model, in the format of Ollama and OpenAI."""

    protocol_version = "HTTP/1.1"  # keeps a connection open for the next question, like real ones
    may_answer = threading.Event()
    is_asked = threading.Event()
    port = 0  # known as soon as it runs
    seconds = 0.0  # how long it thinks

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        reply: dict[str, Any]
        if self.path.endswith("/embeddings"):
            texts = [body["input"]] if isinstance(body["input"], str) else body["input"]
            data = [
                {"index": n, "embedding": [1.0, float(len(text))]} for n, text in enumerate(texts)
            ]
            reply = {"data": data}
        else:
            self.is_asked.set()
            self.may_answer.wait(120)
            time.sleep(self.seconds)
            message = {"role": "assistant", "content": "Dogs may come on Fridays [1]"}
            reply = {"choices": [{"message": message, "finish_reason": "stop"}]}
        content = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        """Say nothing."""


class ModelServer(ThreadingHTTPServer):
    """Lets many come at the same moment. Normally, only 5 may wait, and others are refused."""

    request_queue_size = 128


class Installation:
    """Runs docker compose for our installation."""

    def __init__(self, folder: Path, models: str) -> None:
        self.handbook = folder / "handbook"
        self.handbook.mkdir()
        (self.handbook / "bosses").mkdir()
        (self.handbook / "access.toml").write_text(
            '[readers]\n"." = ["everyone"]\nbosses = ["handbook-managers"]\n'
        )
        (self.handbook / "pets.md").write_text("# Pets\nDogs may come on Fridays.")
        (self.handbook / "bosses" / "pay.md").write_text("# Pay\nThe secret band is B-7000.")
        self._models = models
        self._more = more = folder / "more.yaml"
        self.choose()
        self._command = [
            *("docker", "compose", "--project-name", NAME, "--env-file", "try/env"),
            *("--file", "compose.yaml", "--file", "compose.try.yaml", "--file", str(more)),
        ]
        self._environment = os.environ | {
            "HANDBOOK_FILES": str(self.handbook),
            "KEEP_BACKUPS_DAYS": "30",
        }

    def choose(self, **settings: object) -> None:
        """Choose the settings of our programs. They use them after the next start."""
        # The same stand-in for all programs that talk to models. And a limit that a slow computer
        # can reach too.
        always = {
            "MODEL_URL": self._models,
            "EMBEDDING_MODEL_URL": self._models,
            "REQUESTS_PER_ADDRESS_PER_MINUTE": MOST_REQUESTS,
        }
        programs = {
            name: {"environment": always | settings} for name in ("server", "worker", "admin")
        }
        self._more.write_text(json.dumps({"services": programs}))  # JSON is also right in YAML

    def compose(self, *arguments: str, may_fail: bool = False) -> str:
        """Run a command, and return what it prints."""
        done = subprocess.run(  # noqa: S603 - only our own words
            [*self._command, *arguments],
            cwd=DEPLOY,
            env=self._environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert may_fail or not done.returncode, done.stdout + done.stderr
        return done.stdout + done.stderr

    def describe(self, service: str) -> dict[str, Any]:
        """Return everything that Docker knows about this container."""
        number = self.compose("ps", "--quiet", service).strip()
        done = subprocess.run(  # noqa: S603
            ["docker", "inspect", number],  # noqa: S607
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        description: dict[str, Any] = json.loads(done.stdout)[0]
        return description

    def python(self, service: str, code: str) -> str:
        """Run a few lines inside a container, as somebody who has broken in."""
        return self.compose("exec", "-T", service, "python", "-c", code, may_fail=True)


@pytest.fixture(scope="module")
def installation(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Installation]:
    """Everything is built, started and has the handbook. It is removed at the end."""
    Models.may_answer.set()
    # The containers must reach it. So it listens to more than this computer, but only for the test.
    models = ModelServer(("0.0.0.0", 0), Models)  # noqa: S104
    Models.port = models.server_port
    threading.Thread(target=models.serve_forever, daemon=True).start()
    folder = tmp_path_factory.mktemp("installation")
    # On Linux, the account of the containers must be allowed to write the handbook.
    folder.chmod(0o755)
    installation = Installation(folder, f"http://host.docker.internal:{models.server_port}/v1")
    if os.name == "posix":
        for path in (installation.handbook, *installation.handbook.rglob("*")):
            path.chmod(0o777 if path.is_dir() else 0o666)
    try:
        installation.compose("build")
        installation.compose("run", "--rm", "backup", "create")
        installation.compose("up", "--detach", "--wait", "--wait-timeout", "300")
        installation.compose("run", "--rm", "admin", "ingest")
        yield installation
        print(installation.compose("logs", "--no-color", may_fail=True)[-20_000:])
    finally:
        installation.compose("down", "--volumes", "--timeout", "1")
        models.shutdown()


@pytest.fixture(scope="module")
def trusted(installation: Installation, tmp_path_factory: pytest.TempPathFactory) -> ssl.SSLContext:
    """Trust the certificate that Caddy has made, and check it like a browser would."""
    file = tmp_path_factory.mktemp("certificate") / "root.crt"
    place = "/data/caddy/pki/authorities/local/root.crt"
    file.write_text(installation.compose("exec", "-T", "proxy", "cat", place))
    return ssl.create_default_context(cafile=str(file))


class ThisComputer(httpx.HTTPTransport):
    """Finds names that end in .localhost. Browsers do this by themselves, but not every system."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        # A copy, because the client also uses the real address: for the cookies.
        moved = httpx.Request(
            request.method,
            request.url.copy_with(host="127.0.0.1"),
            headers=request.headers,
            stream=request.stream,
            extensions=request.extensions | {"sni_hostname": request.url.host},
        )
        return super().handle_request(moved)


Browser = Callable[[str], httpx.Client]


@pytest.fixture(scope="module")
def browser(trusted: ssl.SSLContext) -> Iterator[Browser]:
    """Open a browser in which this person has signed in. Without a name, nobody has."""
    open_ones: dict[str, httpx.Client] = {}

    def open_it(name: str) -> httpx.Client:
        if name in open_ones:
            return open_ones[name]
        client = httpx.Client(
            transport=ThisComputer(verify=trusted), base_url=HANDBOOK, headers=OWN_PAGE, timeout=60
        )
        open_ones[name] = client
        if name:
            sign_in(client, name)
        return client

    yield open_it
    for client in open_ones.values():
        client.close()


def sign_in(client: httpx.Client, name: str) -> None:
    page = client.get("/login/start", params={"page": "/"}, follow_redirects=True)
    form = re.search(r'<form[^>]*action="([^"]+)"', page.text)
    assert form, page.text
    address = page.url.join(form.group(1).replace("&amp;", "&"))
    typed = {"login": f"{name}@example.com", "password": "try-the-handbook"}
    assert client.post(address, data=typed, follow_redirects=True).status_code == 200


def ask(client: httpx.Client, question: str = "May dogs come?") -> dict[str, Any]:
    reply = client.post("/api/v1/answers", json={"question": question})
    assert reply.status_code == 200, reply.text
    answer: dict[str, Any] = reply.json()
    return answer


def wait_until(ready: Callable[[], object], seconds: float = 60) -> None:
    end = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < end, "This took too long."
        time.sleep(0.5)


def test_people_only_get_in_with_https(installation: Installation, browser: Browser) -> None:
    with httpx.Client(transport=ThisComputer()) as plain:
        moved = plain.get("http://handbook.localhost/documents")
    assert (moved.status_code, moved.headers["location"]) == (308, f"{HANDBOOK}/documents")
    page = browser("").get("/login")
    assert page.status_code == 200
    assert "max-age=31536000" in page.headers["strict-transport-security"]
    assert "server" not in page.headers
    assert browser("").get("/api/v1/me").status_code == 401


def test_the_first_answer(browser: Browser) -> None:
    answer = ask(browser("ben"))
    assert answer["outcome"] == "answered"
    assert "Fridays" in answer["text"]
    # Ben is no manager, so he does not even learn that this document exists.
    names = [one["name"] for one in browser("ben").get("/api/v1/documents").json()["documents"]]
    assert names == ["pets.md"]
    assert "B-7000" not in json.dumps(answer)


def test_an_upload_goes_through_all_programs(installation: Installation, browser: Browser) -> None:
    anna = browser("anna")
    sent = anna.put("/api/v1/documents/bosses/cars.md", content=b"# Cars\nA manager gets a car.")
    assert sent.status_code == 202, sent.text

    def is_ready() -> bool:
        documents = anna.get("/api/v1/documents").json()["documents"]
        return any(one["name"] == "bosses/cars.md" and one["in_search"] for one in documents)

    wait_until(is_ready)
    assert (installation.handbook / "bosses" / "cars.md").is_file()


def test_the_programs_have_no_special_rights(installation: Installation) -> None:
    for service in ("server", "worker", "proxy", "database", "backup"):
        description = installation.describe(service)
        assert "only-for-a-trial" not in json.dumps(description)  # no password in there
        host = description["HostConfig"]
        assert host["ReadonlyRootfs"], service
        assert host["CapDrop"] == ["ALL"], service
        assert "no-new-privileges:true" in host["SecurityOpt"], service
        assert host["Memory"] > 0, service
        assert host["RestartPolicy"]["Name"] == "unless-stopped", service
        user = installation.compose("exec", "-T", service, "id", "-u").strip()
        assert user not in ("", "0"), service
        assert (service == "proxy") == bool(host["PortBindings"]), service


def test_somebody_who_has_broken_into_the_server_cannot_do_much(
    installation: Installation,
) -> None:
    write = "open('{}', 'a')"
    for place in ("/app/src/handbook_assistant/cli.py", "/handbook/access.toml", "/etc/passwd"):
        result = installation.python("server", write.format(place))
        assert "Read-only file system" in result or "Permission denied" in result, place
    move = "import os; os.rename('/handbook/access.toml', '/handbook/old')"
    assert "busy" in installation.python("server", move)
    # It has its own password, and not the one of the owner.
    secrets = installation.python("server", "import os; print(os.listdir('/run/secrets'))")
    assert "database_server_password" not in secrets
    assert "database_worker_password" not in secrets
    read = "print(open('/run/secrets/database_password').read())"
    assert "trial-database_server" in installation.python("server", read)
    delete = "; c.execute('DELETE FROM audit_events')"
    result = installation.python("server", READ_ALL + delete)
    assert "[]" in result  # it must say who reads
    assert "InsufficientPrivilege" in result


def test_a_link_does_not_open_the_secrets_of_others(installation: Installation) -> None:
    """The server may write into the handbook. The programs that read it have better passwords."""
    link = "import os; os.symlink('/run/secrets/database_password', '/handbook/note.txt')"
    assert "Error" not in installation.python("server", link)
    try:
        report = installation.compose("run", "--rm", "admin", "ingest", may_fail=True)
        assert "note.txt" in report
        assert "only a link" in report
        found = installation.compose("run", "--rm", "admin", "search", "trial-database")
        assert "note.txt" not in found
    finally:
        installation.python("server", "import os; os.unlink('/handbook/note.txt')")


@pytest.mark.usefixtures("installation")  # it builds the image
def test_nobody_can_replace_the_rules() -> None:
    """The commands of docs/DEPLOYMENT.md, tried as root and then as the account of our programs.

    Not in the installation itself, because on Windows and macOS a folder of the computer has no
    such rights.
    """
    guide = (DEPLOY.parent / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    commands = re.search(r"```\n(sudo chown -R 10001.*?)```", guide, re.DOTALL)
    copy = re.search(r"`sudo (setpriv .*? cp leave.md handbook/)`", guide)
    assert commands
    assert copy
    # An administrator also changes the rules later. This program puts a new file in the old place.
    edit = "sed -i s/old/new/ handbook/access.toml"
    prepare = f"""
        set -e; cd /tmp; mkdir handbook; echo old > handbook/access.toml; echo > handbook/pets.md
        {commands.group(1).replace("sudo ", "")}
        {edit}
    """
    attack = """
        cd /tmp/handbook; id -u
        echo x > new.md && mv new.md pets.md && echo upload works
        echo x > access.toml; rm -f access.toml; mv access.toml old.toml
        echo x > other; mv -f other access.toml; cat access.toml
        ln -s access.toml leave.md
    """
    # Later, the administrator adds a document, and there is a link in its place.
    later = f"set +e; echo free > leave.md; {copy.group(1)}; cat handbook/access.toml"
    works = f"rm handbook/leave.md; {copy.group(1)}; cat handbook/leave.md"
    change_account = "setpriv --reuid 10001 --regid 10001 --clear-groups sh -c"
    done = subprocess.run(  # noqa: S603
        [
            *("docker", "run", "--rm", "--user", "0", "handbook-assistant", "sh", "-c"),
            f'{prepare}\n{change_account} "$0"\n{later}\n{works}',
            attack,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    expected = ["10001", "upload works", "new", "new", "free", ""]
    assert done.stdout.split("\n") == expected, done.stderr


def test_the_networks_are_apart(installation: Installation) -> None:
    reach = "import socket; socket.create_connection(('{}', {}), 5); print('reached')"
    assert "reached" in installation.python("server", reach.format("database", 5432))
    # The proxy cannot reach the database, also not when it knows the number of its address.
    networks = installation.describe("database")["NetworkSettings"]["Networks"]
    (address,) = (network["IPAddress"] for network in networks.values())
    look = ("exec", "-T", "proxy", "sh", "-c")
    assert "reached" in installation.compose(*look, "nc -z -w 5 server 8000 && echo reached")
    knock = f"nc -z -w 5 {address} 5432 && echo reached"
    assert "reached" not in installation.compose(*look, knock, may_fail=True)
    assert "reached" in installation.python("worker", reach.format(address, 5432))
    # The database has no way out. The worker shows that the same way is open for others.
    out = (
        "import socket; socket.create_connection(('host.docker.internal', {}), 5); print('reached')"
    )
    port = Models.port
    assert "reached" in installation.python("worker", out.format(port))
    host = installation.python(
        "worker", "import socket; print(socket.gethostbyname('host.docker.internal'))"
    )
    leave = f"timeout 5 bash -c 'echo > /dev/tcp/{host.strip()}/{port}' && echo reached"
    assert "reached" not in installation.compose(
        "exec", "-T", "database", "sh", "-c", leave, may_fail=True
    )
    # From outside, there is only the proxy.
    ports = installation.compose("ps", "--format", "{{.Ports}}")
    assert set(re.findall(r"([\d.]+:\d+)->", ports)) == {"127.0.0.1:80", "127.0.0.1:443"}


def test_nobody_can_choose_their_own_address(browser: Browser) -> None:
    """Otherwise one computer could send as many requests as it likes."""
    stranger = browser("")
    statuses = set()
    for number in range(3 * MOST_REQUESTS):  # the count can start again in between
        forged = {"X-Forwarded-For": f"198.51.100.{number % 250}"}
        statuses.add(stranger.get("/health/live", headers=forged).status_code)
        if 429 in statuses:
            break
    assert statuses == {200, 429}
    assert ask(browser("ben"))["outcome"] == "answered"  # from the same address, but signed in


def test_a_process_that_needs_too_much_memory_does_not_stop_the_worker(
    installation: Installation,
) -> None:
    """At the limit, Linux ends the largest process. In real life, this one reads a document."""
    before = installation.describe("worker")["State"]["StartedAt"]
    read = "x = [b'x' * 10**8 for _ in range(40)]; print('it had enough')"
    assert "it had enough" not in installation.python("worker", read)
    assert installation.describe("worker")["State"]["StartedAt"] == before


def test_a_program_that_crashes_starts_again(installation: Installation, browser: Browser) -> None:
    def is_running() -> bool:
        return bool(browser("ben").get("/api/v1/documents").json()["worker_running"])

    wait_until(is_running)
    # The first process passes the signal on to the worker, and ends with it.
    installation.compose("exec", "-T", "worker", "sh", "-c", "kill -9 -1", may_fail=True)
    wait_until(lambda: not is_running(), 20)
    wait_until(is_running)


def test_stopping_while_a_model_hangs(installation: Installation, browser: Browser) -> None:
    """A model that hangs must not keep the server from stopping, and nothing is damaged."""
    Models.may_answer.clear()
    Models.is_asked.clear()
    results: list[object] = []

    def ask_and_wait() -> None:
        try:
            question = {"question": "Is there another dog?"}
            results.append(browser("ben").post("/api/v1/answers", json=question).status_code)
        except httpx.HTTPError as error:
            results.append(error)

    person = threading.Thread(target=ask_and_wait)
    person.start()
    assert Models.is_asked.wait(30)
    started = time.monotonic()
    installation.compose("stop", "server")
    assert time.monotonic() - started < 60
    Models.may_answer.set()
    person.join(60)
    assert results
    assert results != [200]
    # Meanwhile, the proxy explains what is going on.
    page = browser("ben").get("/")
    assert (page.status_code, "is starting" in page.text) == (502, True)
    installation.compose("up", "--detach", "--wait", "server")
    assert ask(browser("ben"))["outcome"] == "answered"  # the session is still there


def test_an_update_keeps_everything(installation: Installation, browser: Browser) -> None:
    answers = len(browser("ben").post("/api/v1/me/data").json()["record"])
    installation.compose("up", "--detach", "--wait", "--force-recreate")
    # One line more, because this download is written down too.
    assert len(browser("ben").post("/api/v1/me/data").json()["record"]) == answers + 1


def test_the_way_back_after_an_update(installation: Installation, browser: Browser) -> None:
    """The commands for the database are those of docs/DEPLOYMENT.md. The program stays the same."""
    ben = browser("ben")
    before = len(ben.post("/api/v1/me/data").json()["record"])
    in_database = ("exec", "-T", "database", "sh", "-c")
    copy = "pg_dump --username handbook --format custom handbook > /tmp/copy"
    installation.compose(*in_database, copy)
    ben.post("/api/v1/me/data")  # this is lost
    installation.compose("stop", "server", "worker")
    installation.compose(
        *in_database,
        "dropdb --username handbook --force handbook && createdb --username handbook handbook"
        " && pg_restore --username handbook --dbname handbook --exit-on-error /tmp/copy",
    )
    installation.compose("run", "--rm", "admin", "ingest")
    installation.compose("up", "--detach", "--wait", "--force-recreate")
    assert len(ben.post("/api/v1/me/data").json()["record"]) == before + 1
    assert ask(ben)["outcome"] == "answered"
    # The second lock is back too.
    assert "[]" in installation.python("server", READ_ALL)


def test_an_older_version_works_with_a_newer_database(
    installation: Installation, browser: Browser
) -> None:
    """After a bad update, people go back to the version before. Their data must stay.

    We play a newer version: it has added a table and a column, and remembers a change that this
    program does not know.
    """
    query = ("exec", "-T", "database", "psql", "--username", "handbook", "--quiet")
    known = installation.compose(
        *query, "--tuples-only", "--command", "SELECT version_num FROM alembic_version"
    ).strip()
    newer = """
        CREATE TABLE later (id int); ALTER TABLE exchanges ADD COLUMN mood text;
        UPDATE alembic_version SET version_num = '9999'
    """
    installation.compose(*query, "--command", newer)
    try:
        installation.compose("up", "--detach", "--wait", "--force-recreate")
        assert "The database is newer than this program" in installation.compose("logs", "prepare")
        assert ask(browser("ben"))["outcome"] == "answered"
    finally:
        installation.compose(
            *query,
            "--command",
            "DROP TABLE later; ALTER TABLE exchanges DROP COLUMN mood;"  # noqa: S608 - our number
            f"UPDATE alembic_version SET version_num = '{known}'",
        )


def test_the_command_for_administrators(installation: Installation) -> None:
    assert "ben@example.com" in installation.compose("run", "--rm", "admin", "users")


# --- Many people at the same time ---


@contextmanager
def prepared_for_many(installation: Installation) -> Iterator[None]:
    """All people come from one address here, and ask much. So these limits must not count.

    And there is a real handbook to search in. With a single page, the reranker has nothing to do.
    Afterwards, everything is as before, because the tests of the backups follow.
    """
    pages = [
        installation.handbook / page.name
        for page in (DEPLOY.parent / "data" / "handbook").glob("*.md")
    ]
    for page in pages:
        shutil.copy(DEPLOY.parent / "data" / "handbook" / page.name, page)
    installation.compose("run", "--rm", "admin", "ingest")
    installation.choose(
        QUESTIONS_AT_ONCE=LOAD_PLACES,
        REQUESTS_PER_ADDRESS_PER_MINUTE=1_000_000,
        QUESTIONS_PER_PERSON_PER_HOUR=1_000_000,  # also counts new conversations
        QUESTIONS_PER_PERSON_PER_DAY=1_000_000,
        QUESTIONS_PER_DAY=0,
    )
    installation.compose("up", "--detach", "--wait")
    Models.seconds = LOAD_MODEL_SECONDS
    try:
        yield
    finally:
        Models.seconds = 0.0
        # The next start makes new containers, and with the old ones, their log is gone.
        log = installation.compose("logs", "--no-color", "server", "proxy", may_fail=True)
        problems = [
            line for line in log.splitlines() if re.search(r" (WARNING|ERROR) |\"error\"", line)
        ]
        print("\n".join(problems)[:20_000])  # the first one is the cause of the others
        for page in pages:
            page.unlink()
        installation.choose()
        installation.compose("run", "--rm", "admin", "ingest", "--remove-many")
        installation.compose("up", "--detach", "--wait")


def test_many_people(installation: Installation, trusted: ssl.SSLContext) -> None:
    """The model always needs the same time here. So whatever is slow is our own."""
    with prepared_for_many(installation):
        for people in LOAD_PEOPLE:
            measure(installation, trusted, people)


def measure(installation: Installation, trusted: ssl.SSLContext, people: int) -> None:
    """Let so many people use the assistant, print what they notice, and check it."""
    tokens = [secrets.token_urlsafe(32) for _ in range(people)]
    installation.compose(
        *("exec", "-T", "database", "psql", "--username", "handbook", "--command"),
        invent_people(tokens),
    )
    with httpx.Client(
        transport=ThisComputer(verify=trusted, limits=httpx.Limits(max_connections=None)),
        base_url=HANDBOOK,
        headers=OWN_PAGE,
        timeout=60,
    ) as client:
        result = use_together(client, tokens, LOAD_SECONDS)

    page, answer = result.most("page"), result.most("answer")
    half = result.most("answer", 0.5)
    print(
        f"\n{people} people: {len(result.seconds['answer'])} answers, and {result.replies[503]}"
        f" times all places were taken. 19 of 20 pages came in {page:.2f} s. Half of the answers"
        f" came in {half:.2f} s, and 19 of 20 in {answer:.2f} s. The model alone needs"
        f" {LOAD_MODEL_SECONDS:.0f} s."
    )
    # When all places are taken, people are asked to try again. Nothing else may go wrong.
    assert result.replies.keys() <= {200, 201, 503}
    # Each person asks one question at a time, so here there is a place for everybody.
    if people <= LOAD_PLACES:
        assert result.replies[503] == 0
    # Far more than it needs, because this also runs on slow computers that do other things.
    assert page < 5
    assert half < LOAD_MODEL_SECONDS + 10


# --- Backups. The last one damages them, so nothing comes after it ---

# To use the program below our own "backup" directly, in the container for backups.
RESTIC = (
    "export RESTIC_REPOSITORY=/backups RESTIC_PASSWORD_FILE=/run/secrets/backup_password "
    "RESTIC_CACHE_DIR=/work/cache;"
)


def test_the_first_backup_comes_by_itself(installation: Installation) -> None:
    """We ask for the measurement, because the alert uses it too."""

    def is_made() -> bool:
        page = installation.python(
            "server",
            "from urllib.request import urlopen; "
            "print(urlopen('http://127.0.0.1:9464/metrics').read().decode())",
        )
        made_at = re.search(r"^handbook_last_backup_timestamp_seconds (\S+)", page, re.MULTILINE)
        assert made_at
        return time.time() - float(made_at[1]) < 3600

    wait_until(is_made)


def test_somebody_who_has_broken_into_the_backups_cannot_do_much(
    installation: Installation,
) -> None:
    """This program may read everything. So it must not be able to send it away or to change it."""
    for service, may_get_out in (("worker", True), ("backup", False)):
        # The worker shows that this computer has the internet. Otherwise the test says nothing.
        send = "timeout 10 bash -c 'echo > /dev/tcp/1.1.1.1/443' && echo reached"
        out = installation.compose("exec", "-T", service, "bash", "-c", send, may_fail=True)
        assert ("reached" in out.split()) == may_get_out, service
    change = (
        "PGPASSWORD=$(cat /run/secrets/database_password) "
        "psql --host database --username handbook_backup handbook --command 'DELETE FROM users'"
    )
    result = installation.compose("exec", "-T", "backup", "bash", "-c", change, may_fail=True)
    assert "permission denied for table users" in result
    # Nobody can read a backup without the password, and the folder has nothing readable in it.
    search = "grep --recursive --files-with-matches B-7000 /handbook /backups"
    found = installation.compose("exec", "-T", "backup", "bash", "-c", search).split()
    assert found == ["/handbook/bosses/pay.md"]


def test_the_folder_for_backups_is_missing(installation: Installation) -> None:
    """A disk is not connected. We must not quietly begin a new folder on the wrong one."""
    empty = ("run", "--rm", "--volume", "/backups", "backup", "now")
    result = installation.compose(*empty, may_fail=True)
    assert "No backups in this folder yet. Is the right disk connected?" in result


def test_cleaning_up_keeps_the_last_one_that_works(installation: Installation) -> None:
    """The newer ones have all failed their test. Then an old one is all we have."""
    command = (
        f"{RESTIC} backup create; "
        "old='restic backup --quiet --host handbook --time'; "
        "$old '2020-01-01 00:00:00' --tag tested /etc/hosts; "
        "$old '2020-01-02 00:00:00' /etc/hosts; "
        "restic backup --quiet --host handbook /etc/hosts; backup clean; restic snapshots"
    )
    empty = ("run", "--rm", "--volume", "/backups", "--entrypoint", "bash", "backup")
    left = installation.compose(*empty, "-c", command)
    assert "2020-01-01" in left
    assert "2020-01-02" not in left


def test_a_backup_without_the_handbook_does_not_count(installation: Installation) -> None:
    empty = ("run", "--rm", "--volume", "/handbook", "backup", "now")
    result = installation.compose(*empty, may_fail=True)
    assert "The handbook in the backup has no access.toml" in result


def test_everything_is_lost_and_comes_back(installation: Installation, browser: Browser) -> None:
    ben = browser("ben")
    conversation = ben.post("/api/v1/conversations").json()["id"]
    body = {"question": "May dogs come?", "conversation_id": conversation}
    assert ben.post("/api/v1/answers", json=body).status_code == 200
    installation.compose("exec", "-T", "backup", "backup", "now")
    # A newer one has not passed its test. The restore must not take it.
    untested = f"{RESTIC} restic backup --quiet --host handbook /etc/hostname"
    installation.compose("exec", "-T", "backup", "bash", "-c", untested)

    # While people use the assistant, a restore must not start.
    refused = installation.compose("run", "--rm", "restore", may_fail=True)
    assert "Somebody still uses the database" in refused

    # The disk with the database breaks. We have only the folder with the backups.
    installation.compose("rm", "--stop", "--force", "server", "worker", "backup", "database")
    subprocess.run(  # noqa: S603
        ["docker", "volume", "rm", f"{NAME}_database-data"],  # noqa: S607
        check=True,
        capture_output=True,
    )
    result = installation.compose("run", "--rm", "restore")
    assert "The database is back" in result
    installation.compose("up", "--detach", "--wait")

    # Whoever was signed in must do it again. Then everything is there.
    assert ben.get("/api/v1/me").status_code == 401
    sign_in(ben, "ben")
    kept = ben.get(f"/api/v1/conversations/{conversation}").json()
    assert "May dogs come?" in json.dumps(kept)
    assert ask(ben)["outcome"] == "answered"
    # The handbook of that time is there too, beside the real one.
    look = ("run", "--rm", "--entrypoint", "find", "restore", "/restored", "-name", "*.md")
    assert "/bosses/pay.md" in installation.compose(*look)


def test_the_new_backup_works_but_an_old_one_is_damaged(installation: Installation) -> None:
    """This must not count, or nobody would get an alert, and the disk would go on breaking."""
    count = ("exec", "-T", "database", "psql", "--username", "handbook", "--tuples-only")
    before = installation.compose(*count, "--command", "SELECT count(*) FROM backups")
    # An old backup has a file that no other has, and the disk loses it. Afterwards, it is back.
    command = (
        f"{RESTIC} touch /work/now; head -c 1000000 /dev/urandom > /work/old; "
        "restic backup --quiet --host handbook /work/old; "
        "lost=$(find /backups/data -type f -newer /work/now -size +500k); "
        "mv $lost /work/lost; backup now; code=$?; mv /work/lost $lost; "
        "rm /work/now /work/old; exit $code"
    )
    result = installation.compose("exec", "-T", "backup", "bash", "-c", command, may_fail=True)
    assert "does not exist" in result
    assert "Backup made and tested" not in result
    after = installation.compose(*count, "--command", "SELECT count(*) FROM backups")
    assert after == before


def test_two_backups_at_once_wait_for_each_other(installation: Installation) -> None:
    """Somebody makes one before an update, while the daily one is running."""
    command = "backup now & backup now; code=$?; wait $! && exit $code"
    result = installation.compose("exec", "-T", "backup", "bash", "-c", command)
    assert "Another backup is running. Waiting for it" in result
    tables = installation.compose(
        *("exec", "-T", "database", "psql", "--username", "handbook", "--tuples-only"),
        *("--command", "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"),
    )
    assert result.count(f"Backup made and tested: {int(tables)} tables") == 2
    # Nothing that everybody could read stays behind.
    assert installation.compose("exec", "-T", "backup", "ls", "/work").split() == [
        *("cache", "changed", "last", "lock", "rows", "rows-again"),
    ]


def test_a_damaged_backup_is_noticed(installation: Installation) -> None:
    """Some bytes change on the disk. Without the test, we would find out in an emergency."""
    damage = (
        "for file in $(find /backups/data -type f); do "
        "chmod u+w $file; printf 'damage' | dd of=$file bs=1 seek=100 conv=notrunc 2>/dev/null; "
        "done; backup now"
    )
    result = installation.compose("exec", "-T", "backup", "bash", "-c", damage, may_fail=True)
    assert "ciphertext verification failed" in result
    assert "Backup made and tested" not in result


def test_the_trial_uses_the_same_versions_as_development() -> None:
    """The same images are named in several files. Otherwise we would test something else."""
    versions: dict[str, set[str]] = {}
    files = ("compose.yaml", "deploy/compose.yaml", "deploy/compose.try.yaml")
    for file in (*files, "deploy/database/Dockerfile", "deploy/proxy/Dockerfile"):
        text = (DEPLOY.parent / file).read_text(encoding="utf-8")
        for name, version in re.findall(r"(?:image:|FROM) (?:\$\{\w+:-)?([^\s:]+):([^\s}]+)", text):
            versions.setdefault(name, set()).add(version)
    assert {name: len(found) for name, found in versions.items()} == {
        "ghcr.io/dexidp/dex": 1,
        "pgvector/pgvector": 1,
        "golang": 1,
        "alpine": 1,
        f"{RELEASES}/assistant": 1,
        f"{RELEASES}/proxy": 1,
        f"{RELEASES}/database": 1,
    }
    # The installation uses the release that it belongs to.
    project = tomllib.loads((DEPLOY.parent / "pyproject.toml").read_text(encoding="utf-8"))
    for name in ("assistant", "proxy", "database"):
        assert versions[f"{RELEASES}/{name}"] == {project["project"]["version"]}
    # And the instructions install this release, not an older one.
    instructions = (DEPLOY.parent / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    installed = re.search(r"git switch --detach v(\S+)", instructions)
    assert installed and installed[1] == project["project"]["version"]


@pytest.mark.skipif(not shutil.which("docker"), reason="needs Docker")
def test_nothing_runs_without_an_address() -> None:
    """Whoever forgets deploy/.env gets a clear message."""
    done = subprocess.run(  # noqa: S603
        ["docker", "compose", "--env-file", os.devnull, "config", "--quiet"],  # noqa: S607
        cwd=DEPLOY,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert "Write the address of your assistant into deploy/.env" in done.stderr
