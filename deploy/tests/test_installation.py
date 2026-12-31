"""Start the whole installation of deploy/, and use it like people and like attackers.

    uv run pytest deploy --no-cov

It takes some minutes, needs Docker and the ports 80 and 443, and removes everything at the end. It
is the same as in try.yaml, with two differences: a copy of a small handbook, and a stand-in for the
models. So it needs no Ollama, and we decide when a model hangs.
"""

import json
import os
import re
import shutil
import ssl
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
import pytest

DEPLOY = Path(__file__).parents[1]
HANDBOOK = "https://handbook.localhost"
NAME = "handbook-test"  # so that it never touches a real installation or a trial
OWN_PAGE = {"Sec-Fetch-Site": "same-origin"}


class Models(BaseHTTPRequestHandler):
    """Plays the answer model and the embedding model, in the format of Ollama and OpenAI."""

    may_answer = threading.Event()
    is_asked = threading.Event()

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
            message = {"role": "assistant", "content": "Dogs may come on Fridays [1]"}
            reply = {"choices": [{"message": message, "finish_reason": "stop"}]}
        content = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        """Say nothing."""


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
        more = folder / "more.yaml"
        # The same stand-in for both programs that talk to models.
        programs = {
            name: {"environment": {"MODEL_URL": models, "EMBEDDING_MODEL_URL": models}}
            for name in ("server", "worker", "admin")
        }
        more.write_text(json.dumps({"services": programs}))  # JSON is also right in YAML
        self._command = [
            *("docker", "compose", "--project-name", NAME, "--env-file", "try/env"),
            *("--file", "compose.yaml", "--file", "try.yaml", "--file", str(more)),
        ]
        self._environment = os.environ | {"HANDBOOK_FILES": str(self.handbook)}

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

    def python(self, service: str, code: str) -> str:
        """Run a few lines inside a container, as somebody who has broken in."""
        return self.compose("exec", "-T", service, "python", "-c", code, may_fail=True)


@pytest.fixture(scope="module")
def installation(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Installation]:
    """Everything is built, started and has the handbook. It is removed at the end."""
    Models.may_answer.set()
    # The containers must reach it. So it listens to more than this computer, but only for the test.
    models = ThreadingHTTPServer(("0.0.0.0", 0), Models)  # noqa: S104
    threading.Thread(target=models.serve_forever, daemon=True).start()
    folder = tmp_path_factory.mktemp("installation")
    # On Linux, the account of the containers must be allowed to write the handbook.
    folder.chmod(0o755)
    installation = Installation(folder, f"http://host.docker.internal:{models.server_port}/v1")
    if os.name == "posix":
        for path in (installation.handbook, *installation.handbook.rglob("*")):
            path.chmod(0o777 if path.is_dir() else 0o666)
    try:
        installation.compose("up", "--detach", "--build", "--wait", "--wait-timeout", "300")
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
            page = client.get("/login/start", params={"page": "/"}, follow_redirects=True)
            form = re.search(r'<form[^>]*action="([^"]+)"', page.text)
            assert form, page.text
            address = page.url.join(form.group(1).replace("&amp;", "&"))
            typed = {"login": f"{name}@example.com", "password": "try-the-handbook"}
            assert client.post(address, data=typed, follow_redirects=True).status_code == 200
        return client

    yield open_it
    for client in open_ones.values():
        client.close()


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
    for service in ("server", "worker", "proxy", "database"):
        number = installation.compose("ps", "--quiet", service).strip()
        shown = subprocess.run(  # noqa: S603
            ["docker", "inspect", number],  # noqa: S607
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout
        assert "only-for-a-trial" not in shown  # no password in the description
        host = json.loads(shown)[0]["HostConfig"]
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
    change = (
        "from handbook_assistant.settings import load_settings;"
        "from handbook_assistant.database import connect;"
        "c = connect(load_settings()); print(c.execute('SELECT * FROM chunks').fetchall());"
        "c.execute('DELETE FROM audit_events')"
    )
    result = installation.python("server", change)
    assert "[]" in result  # it must say who reads
    assert "InsufficientPrivilege" in result


def test_the_networks_are_apart(installation: Installation) -> None:
    reach = "import socket; socket.create_connection(('{}', {}), 5); print('reached')"
    assert "reached" in installation.python("server", reach.format("database", 5432))
    find = ("exec", "-T", "proxy", "nslookup", "database")
    assert "can't find" in installation.compose(*find, may_fail=True)
    out = ("exec", "-T", "database", "timeout", "5", "bash", "-c", "echo > /dev/tcp/1.1.1.1/443")
    assert installation.compose(*out, may_fail=True)  # it has an error to report
    # From outside, there is only the proxy. And it does not show the measurements.
    ports = installation.compose("ps", "--format", "{{.Ports}}")
    assert set(re.findall(r"([\d.]+):\d+->", ports)) == {"127.0.0.1"}


def test_nobody_can_choose_their_own_address(browser: Browser) -> None:
    """Otherwise one computer could send as many requests as it likes."""
    stranger = browser("")
    statuses = set()
    for number in range(1300):
        forged = {"X-Forwarded-For": f"198.51.{number // 250}.{number % 250}"}
        statuses.add(stranger.get("/health/live", headers=forged).status_code)
        if 429 in statuses:
            break
    assert statuses == {200, 429}
    assert ask(browser("ben"))["outcome"] == "answered"  # from the same address, but signed in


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
    assert len(browser("ben").post("/api/v1/me/data").json()["record"]) == answers + 1


def test_the_command_for_administrators(installation: Installation) -> None:
    assert "ben@example.com" in installation.compose("run", "--rm", "admin", "users")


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
