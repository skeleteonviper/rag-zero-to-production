"""All settings of the application, read from the environment or a .env file.

Settings live outside the code so that the same code runs everywhere: a laptop with a free
local model, or a company server with a hosted one. Environment variables win over .env.
"""

from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from handbook_assistant.errors import SettingsError

# The normal address of each provider. 127.0.0.1 is this computer. We do not write "localhost",
# because Windows first tries another address for that name, and loses two seconds each time.
DEFAULT_URLS = {
    "ollama": "http://127.0.0.1:11434/v1",
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com",
}
DEFAULT_OLLAMA_MODEL = "qwen3.5:4b"

# Chosen by measuring four small models with our own questions (lesson 4). Its makers ask for
# these exact words before a question and before a document.
DEFAULT_OLLAMA_EMBEDDING_MODEL = "embeddinggemma-2:270m"
DEFAULT_QUESTION_PREFIX = "task: search result | query: "
DEFAULT_DOCUMENT_PREFIX = "title: none | text: "

# Small and fast, for English. Lesson 9 measures how much it helps.
DEFAULT_LOCAL_RERANKER = "Xenova/ms-marco-MiniLM-L-6-v2"

THIS_COMPUTER = ("localhost", "127.0.0.1", "::1")

# In a container, "localhost" is the container itself. Docker gives this name to the computer around
# it. What we send there never leaves the computer.
AROUND_THE_CONTAINER = "host.docker.internal"

# Docker puts secrets here, one file for each, with the name of the setting. Unlike an environment
# variable, a file is not shown by "docker inspect", and other programs do not get a copy.
SECRETS_FOLDER = Path("/run/secrets")

# The login service in compose.yaml. Its test users have a password that everybody can read, so
# it only works for a server that nobody else can reach.
LOCAL_LOGIN = {
    "login_issuer": "http://127.0.0.1:5556/dex",
    "login_client_id": "handbook",
    "login_client_secret": SecretStr("only-for-this-computer"),
    "login_scopes": "openid profile email groups",
    "login_groups_claim": "groups",
    "login_editors_claim": "groups",
    "login_editors": "handbook-editors",
    "login_help_desk": "handbook-help-desk",
    "login_leave_approvers": "handbook-managers",
}
GOOGLE = "https://accounts.google.com"


class Settings(BaseSettings):
    """Every setting, with its type and default. Wrong values are refused at the start."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # "MODEL_NAME=" means "not set"
        extra="ignore",  # .env may also hold settings for other programs
        hide_input_in_errors=True,  # an error message must never show the key
        secrets_dir=SECRETS_FOLDER if SECRETS_FOLDER.is_dir() else None,
    )

    # The model that writes the answers.
    model_provider: Literal["ollama", "openai", "anthropic"] = "ollama"
    model_name: str = ""
    model_api_key: SecretStr = SecretStr("")  # SecretStr prints as ****, never as the key
    model_url: str = ""
    model_reasoning_effort: Literal["", "none", "minimal", "low", "medium", "high"] = ""
    model_timeout_seconds: float = Field(default=300, gt=0)  # for all models
    answer_cache_minutes: int = Field(default=60, ge=0, le=1440)  # 0 means: remember nothing

    # The model that search uses to understand meaning. It may run somewhere else.
    embedding_model_provider: Literal["ollama", "openai"] = "ollama"
    embedding_model_name: str = ""
    embedding_model_api_key: SecretStr = SecretStr("")
    embedding_model_url: str = ""
    embedding_question_prefix: str = ""
    embedding_document_prefix: str = ""

    # The model that puts the best pieces first. "local" runs inside this application.
    reranker_provider: Literal["local", "hosted", "none"] = "local"
    reranker_name: str = ""
    reranker_api_key: SecretStr = SecretStr("")
    reranker_url: str = ""
    models_folder: Path = Path(".models")  # where the local reranker is kept

    # The database that keeps the pieces and their embeddings.
    database_host: str = "127.0.0.1"
    database_port: int = Field(default=5433, ge=1, le=65535)
    database_name: str = "handbook"
    database_user: str = "handbook"
    database_password: SecretStr = SecretStr("")
    # How strictly to protect the connection. Empty chooses a safe value for the host.
    database_sslmode: Literal["", "disable", "prefer", "require", "verify-ca", "verify-full"] = ""

    # Only for "handbook accounts": the passwords of the limited accounts of the server, the worker
    # and the backups. The programs themselves use DATABASE_USER and DATABASE_PASSWORD.
    database_server_password: SecretStr = SecretStr("")
    database_worker_password: SecretStr = SecretStr("")
    database_backup_password: SecretStr = SecretStr("")

    # Longest piece of a document, in letters. Above 4000, embedding models may ignore the end.
    # The small local reranker already does so above about 2000.
    chunk_characters: int = Field(default=1200, ge=200, le=4000)

    # The language of the documents, for search by words. PostgreSQL knows about 30 languages, and
    # "simple" for all others.
    handbook_language: str = Field(default="english", pattern="^[a-z_]+$")

    handbook_folder: Path = Path("data/handbook")
    evaluation_folder: Path = Path("data/evaluation")
    search_limit: int = Field(default=3, ge=1, le=20)

    # How many questions the web API answers at the same moment. It refuses the others at once.
    # The server has 40 threads, and some must stay free to say that we are ready.
    questions_at_once: int = Field(default=4, ge=1, le=32)

    # How many of them one person can have at the same moment. Two and not one: after "Stop", the
    # model still finishes the old question, and the person can already ask the next one.
    questions_per_person_at_once: int = Field(default=2, ge=1, le=32)

    # How often one person may ask or upload, and how often everybody together may ask in a day. A
    # question to a hosted model costs money, so the last one limits your bill. Keep it much larger
    # than the one for a person, or a few people can use up the day of everybody.
    questions_per_person_per_hour: int = Field(default=60, ge=1)
    questions_per_person_per_day: int = Field(default=200, ge=1)
    questions_per_day: int = Field(default=2000, ge=0)  # 0 means no limit
    uploads_per_person_per_hour: int = Field(default=200, ge=1)

    # After how many days the worker deletes what we know about people: a conversation after its
    # last question, an account after its last login, and the record of who did what.
    keep_conversations_days: int = Field(default=90, ge=1, le=3650)
    keep_accounts_days: int = Field(default=365, ge=8, le=3650)  # longer than any session
    keep_audit_days: int = Field(default=365, ge=1, le=3650)
    keep_tickets_days: int = Field(default=365, ge=1, le=3650)  # after somebody has closed it
    keep_leave_days: int = Field(default=365, ge=1, le=3650)  # after the last day of the leave
    # How long backups are kept. What was deleted stays in them until then, and people can read that
    # on the page "Your data". 0 means that there are none, and then nobody is warned about it.
    keep_backups_days: int = Field(default=0, ge=0, le=3650)

    # The largest document that people can upload.
    upload_megabytes: int = Field(default=50, ge=1, le=2000)

    # We refuse a document when less than this would stay free on the disk. A full disk stops the
    # database, and with it everything.
    keep_free_megabytes: int = Field(default=1000, ge=0)

    # Which computers can reach "handbook serve". Only this one by default. In a container, it must
    # be 0.0.0.0, and then only a program in front of it, which provides https, may reach us.
    server_host: str = "127.0.0.1"

    # The addresses of that program. Only from there, we believe who is asking.
    proxy_addresses: str = "127.0.0.1"

    # How many requests we answer in a minute. The second one is for everybody together who comes
    # from the same address and is not signed in: in an office, that can be the whole company.
    requests_per_person_per_minute: int = Field(default=300, ge=1)
    requests_per_address_per_minute: int = Field(default=1200, ge=1)

    # The address that people type to open the pages. Empty means this computer.
    public_url: str = ""

    # The login service of the company, and how it knows us. Empty means the local one for tests.
    login_issuer: str = ""
    login_client_id: str = ""
    login_client_secret: SecretStr = SecretStr("")
    login_scopes: str = "openid profile email"  # what we want to know about a person
    login_google_domain: str = ""

    # Where the login service names the groups of a person. The rules in access.toml use them.
    login_groups_claim: str = "groups"

    # Who may change the documents: people for whom the login service names one of these groups.
    login_editors_claim: str = "groups"
    login_editors: str = ""

    # Who sees and closes the tickets for the IT desk: the groups in the same place as above, for
    # the rules in access.toml. Empty turns tickets off, because nobody would read them.
    login_help_desk: str = ""

    # A message with one of these words may ask for a ticket, so the model looks at it. This takes
    # time, and other messages do without.
    ticket_words: str = (
        "ticket, report, IT desk, help desk, helpdesk, tell IT, inform IT, contact IT, write to IT"
    )

    # Who approves requests for leave. Empty turns them off, because nobody would answer.
    login_leave_approvers: str = ""

    # The same for a request for leave. The message must also say when: a number, a weekday, a
    # month or a word such as "tomorrow". So the many questions about leave do not wait.
    leave_words: str = "leave, holiday, vacation, day off, days off, time off"

    # Where a program such as Prometheus finds our measurements. There is no login in front of them,
    # so only this computer can reach them. 0 turns this off.
    metrics_host: str = "127.0.0.1"
    metrics_port: int = Field(default=9464, ge=0, le=65535)

    # Where to send the steps of each request, in the OpenTelemetry format. Empty means nowhere.
    traces_url: str = Field(default="", pattern="^(https?://.+)?$")

    # A session ends when the person does nothing for a time, and in any case after some hours.
    session_idle_minutes: int = Field(default=30, ge=1, le=1440)
    session_hours: int = Field(default=8, ge=1, le=168)

    @model_validator(mode="after")
    def check_times(self) -> Self:
        """A person can read old answers again. Until then, the record must say who that is."""
        if self.keep_audit_days < self.keep_conversations_days:
            raise ValueError("KEEP_AUDIT_DAYS must not be less than KEEP_CONVERSATIONS_DAYS")
        # Else an old conversation would offer to send something that is done and deleted.
        if self.keep_tickets_days < self.keep_conversations_days:
            raise ValueError("KEEP_TICKETS_DAYS must not be less than KEEP_CONVERSATIONS_DAYS")
        if self.keep_leave_days < self.keep_conversations_days:
            raise ValueError("KEEP_LEAVE_DAYS must not be less than KEEP_CONVERSATIONS_DAYS")
        return self

    @model_validator(mode="after")
    def complete_and_check_login(self) -> Self:
        """Use the local login service, or check the settings of a real one."""
        self.public_url = _checked_public_url(self.public_url)
        is_private = not self.public_url or urlsplit(self.public_url).hostname in THIS_COMPUTER
        if is_private and self.server_host not in THIS_COMPUTER:
            raise ValueError(
                "PUBLIC_URL with https:// is needed when SERVER_HOST lets other computers in"
            )

        if not self.login_issuer:
            own = (
                self.login_client_id,
                self.login_editors,
                self.login_help_desk,
                self.login_leave_approvers,
                self.login_google_domain,
            )
            if any(own) or self.login_client_secret.get_secret_value():
                raise ValueError("LOGIN_ISSUER is missing, but there are other LOGIN settings")
            for name, value in LOCAL_LOGIN.items():
                setattr(self, name, value)
        issuer = urlsplit(self.login_issuer)
        if issuer.hostname in THIS_COMPUTER:
            if not is_private:
                raise ValueError(
                    "LOGIN_ISSUER is needed when other computers can open the page. The local "
                    "login has test users with a password that everybody knows"
                )
        elif issuer.scheme != "https":
            raise ValueError("LOGIN_ISSUER must start with https:// unless it is on this computer")
        if not self.login_client_id:
            raise ValueError("LOGIN_CLIENT_ID is needed with your own LOGIN_ISSUER")
        if "openid" not in self.login_scopes.split():
            raise ValueError('LOGIN_SCOPES must contain "openid"')
        if self.login_issuer.rstrip("/") == GOOGLE and not self.login_google_domain:
            raise ValueError(
                "LOGIN_GOOGLE_DOMAIN is needed with Google, or everybody with a Google account "
                "could sign in"
            )
        return self

    @model_validator(mode="after")
    def complete_and_check_model(self) -> Self:
        """Fill in what is missing for the answer model, then check it."""
        if self.model_provider == "ollama":
            self.model_name = self.model_name or DEFAULT_OLLAMA_MODEL
        self.model_url = _checked_url("MODEL", self.model_provider, self.model_name, self.model_url)
        return self

    @model_validator(mode="after")
    def complete_and_check_embedding_model(self) -> Self:
        """Do the same for the embedding model."""
        if self.embedding_model_provider == "ollama":
            self.embedding_model_name = self.embedding_model_name or DEFAULT_OLLAMA_EMBEDDING_MODEL
        # Other models want other words, or none, so only our default gets these.
        if self.embedding_model_name == DEFAULT_OLLAMA_EMBEDDING_MODEL:
            self.embedding_question_prefix = (
                self.embedding_question_prefix or DEFAULT_QUESTION_PREFIX
            )
            self.embedding_document_prefix = (
                self.embedding_document_prefix or DEFAULT_DOCUMENT_PREFIX
            )
        self.embedding_model_url = _checked_url(
            "EMBEDDING_MODEL",
            self.embedding_model_provider,
            self.embedding_model_name,
            self.embedding_model_url,
        )
        return self

    @model_validator(mode="after")
    def complete_and_check_reranker(self) -> Self:
        """Do the same for the reranker."""
        if self.reranker_provider == "local":
            self.reranker_name = self.reranker_name or DEFAULT_LOCAL_RERANKER
        if self.reranker_provider == "hosted":
            if not self.reranker_url:
                raise ValueError("RERANKER_URL is needed when RERANKER_PROVIDER is hosted")
            self.reranker_url = _checked_url(
                "RERANKER",
                self.reranker_provider,
                self.reranker_name,
                self.reranker_url,
            )
        return self

    @model_validator(mode="after")
    def complete_database(self) -> Self:
        """Encrypt the connection when the database is on another computer."""
        if not self.database_sslmode:
            # "verify-full" also checks that we really talk to the right computer.
            local = self.database_host in THIS_COMPUTER
            self.database_sslmode = "prefer" if local else "verify-full"
        return self

    # The checks above run at every start. But whether a secret is missing, we only look when a
    # program is about to use it: in a real installation, each program gets only its own secrets.

    def key_of_model(self) -> str:
        """Return the key of the answer model."""
        return _checked_key("MODEL", self.model_provider, self.model_api_key, self.model_url)

    def key_of_embedding_model(self) -> str:
        """Return the key of the embedding model."""
        return _checked_key(
            "EMBEDDING_MODEL",
            self.embedding_model_provider,
            self.embedding_model_api_key,
            self.embedding_model_url,
        )

    def secret_of_login(self) -> str:
        """Return what proves to the login service who we are. It also signs our cookies."""
        if not (secret := self.login_client_secret.get_secret_value()):
            raise SettingsError("LOGIN_CLIENT_SECRET is needed with your own LOGIN_ISSUER")
        return secret


def split_names(text: str) -> frozenset[str]:
    """Read a setting with several names between commas."""
    return frozenset(name.strip() for name in text.split(",") if name.strip())


def _checked_public_url(address: str) -> str:
    """Return our own address exactly as a browser writes it, or raise ValueError."""
    if not address:
        return ""
    page = urlsplit(address.rstrip("/"))
    name = page.hostname  # always in small letters
    if not name or page.path or page.query or page.fragment or page.username or ":" in name:
        raise ValueError("PUBLIC_URL must look like https://handbook.example.com")
    if not name.isascii():
        raise ValueError(
            "Write PUBLIC_URL as browsers send it, such as https://xn--bcher-kva.example"
        )
    # Over plain http, anyone on the network could take over a session.
    if page.scheme != "https" and not (page.scheme == "http" and name in THIS_COMPUTER):
        raise ValueError("PUBLIC_URL must start with https:// unless it is on this computer")
    usual_port = 443 if page.scheme == "https" else 80
    port = f":{page.port}" if page.port not in (None, usual_port) else ""
    return f"{page.scheme}://{name}{port}"


def _checked_key(setting: str, provider: str, key: SecretStr, url: str) -> str:
    """Return the key of a model, or raise SettingsError if it is missing."""
    secret = key.get_secret_value()
    # A service at its normal address always needs a key. A private one may not.
    if not secret and provider != "ollama" and url == DEFAULT_URLS[provider]:
        raise SettingsError(f"{setting}_API_KEY is needed when {setting}_PROVIDER is {provider}")
    return secret


def _checked_url(setting: str, provider: str, name: str, custom_url: str) -> str:
    """Refuse incomplete or unsafe choices for one model. Returns the address to use."""
    if not name:
        raise ValueError(f"{setting}_NAME is needed when {setting}_PROVIDER is {provider}")

    url = (custom_url or DEFAULT_URLS[provider]).rstrip("/")
    address = urlsplit(url)
    local = address.hostname in (*THIS_COMPUTER, AROUND_THE_CONTAINER)

    # Over plain http anyone on the network could read the key and the documents.
    if address.scheme != "https" and not (address.scheme == "http" and local):
        raise ValueError(f"{setting}_URL must start with https:// unless it is on this computer")
    return url


def load_settings() -> Settings:
    """Read the settings, and explain in plain words what is wrong with them."""
    try:
        return Settings()
    except ValidationError as error:
        problems = []
        for problem in error.errors():
            name = "_".join(str(part) for part in problem["loc"]).upper()
            message = problem["msg"].removeprefix("Value error, ")
            problems.append(f"  - {name}: {message}" if name else f"  - {message}")
        raise SettingsError(
            "Please check your settings (.env file or environment variables):\n"
            + "\n".join(problems)
        ) from None
