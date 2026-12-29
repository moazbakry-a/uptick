"""The AI services that the user can choose from, and the client for the chosen one."""

from pathlib import Path
from urllib.parse import urlsplit

from dotenv import set_key
from pydantic import BaseModel, SecretStr

from clients.ai import AiClient
from clients.errors import KeyProblem
from clients.gemini import GeminiClient
from clients.raw_store import RawStore
from clients.web_ai import ChatAi, ClaudeAi

LONGEST_NAME = 100
_OWN_COMPUTER = ("localhost", "127.0.0.1", "::1")


class AiService(BaseModel):
    """What the app knows about one service. The user can change the models."""

    id: str
    name: str
    price: str
    privacy: str
    keys_at: str = ""
    address: str = ""
    reader_model: str = ""
    agent_model: str = ""
    reader_calls: int = 30  # calls per minute
    agent_calls: int = 30

    def setting(self, part: str) -> str:
        """The name of a line in .env, for example GEMINI_API_KEY."""
        return f"{self.id.upper()}_{part}"


SERVICES = {
    service.id: service
    for service in (
        AiService(
            id="gemini",
            name="Google Gemini",
            price="Free plan or paid",
            privacy="Free plan: Google uses it to improve its products",
            keys_at="https://aistudio.google.com/apikey",
            reader_model="gemini-3.5-flash-lite",
            agent_model="gemini-3.8-flash",
            reader_calls=10,
            agent_calls=5,
        ),
        AiService(
            id="openrouter",
            name="OpenRouter",
            price="Some free models",
            privacy="Some free providers may train on it",
            keys_at="https://openrouter.ai/settings/keys",
            address="https://openrouter.ai/api/v1",
            reader_calls=15,
            agent_calls=15,
        ),
        AiService(
            id="openai",
            name="OpenAI",
            price="Paid",
            privacy="Not used for training by default",
            keys_at="https://platform.openai.com/api-keys",
            address="https://api.openai.com/v1",
            reader_model="gpt-6-luna",
            agent_model="gpt-6.1-terra",
        ),
        AiService(
            id="claude",
            name="Claude",
            price="Paid",
            privacy="Not used for training by default",
            keys_at="https://platform.claude.com/settings/keys",
            address="https://api.anthropic.com/v1",
            reader_model="claude-haiku-5-5",
            agent_model="claude-sonnet-5-6",
        ),
        AiService(
            id="other",
            name="Other",
            price="Your own address",
            privacy="Depends on the service",
        ),
    )
}


class AiChoice(BaseModel):
    """One service with the key and the models of the user."""

    service: AiService
    key: SecretStr | None = None
    address: str = ""
    reader_model: str = ""
    agent_model: str = ""
    reader_calls: int
    agent_calls: int

    @property
    def missing(self) -> str | None:
        """What the user still has to fill in. None: this service can be used."""
        if self.service.id == "other":
            if problem := address_problem(self.address):
                return problem
        elif not self.key:
            return f"{self.service.name} needs a key."
        if not (self.reader_model and self.agent_model):
            return "Write the names of both models."
        return None


def choice_from(service: AiService, values: dict[str, str]) -> AiChoice:
    """Reads the lines of one service. An empty line means: use the default."""

    def value(part: str) -> str:
        return (values.get(service.setting(part)) or "").strip()

    return AiChoice(
        service=service,
        key=value("API_KEY") or None,
        address=value("API_URL") if service.id == "other" else service.address,
        reader_model=value("READER_MODEL") or service.reader_model,
        agent_model=value("AGENT_MODEL") or service.agent_model,
        reader_calls=value("READER_CALLS_PER_MINUTE") or service.reader_calls,
        agent_calls=value("AGENT_CALLS_PER_MINUTE") or service.agent_calls,
    )


def save_choice(env_file: Path, choice: AiChoice, *, new_key: bool) -> None:
    """Writes the choice into .env. All other lines of the file stay as they are."""
    service = choice.service
    lines = {
        "AI_SERVICE": service.id,
        service.setting("READER_MODEL"): choice.reader_model,
        service.setting("AGENT_MODEL"): choice.agent_model,
    }
    if service.id == "other":
        lines[service.setting("API_URL")] = choice.address
    if new_key and choice.key:
        lines[service.setting("API_KEY")] = choice.key.get_secret_value()
    for name, value in lines.items():
        set_key(env_file, name, value, quote_mode="auto", encoding="utf-8")


def ai_client(choice: AiChoice, raw: RawStore) -> AiClient:
    if choice.missing:
        raise KeyProblem(f"{choice.missing} Open the AI model page.")
    options = {
        "reader_model": choice.reader_model,
        "agent_model": choice.agent_model,
        "reader_calls_per_minute": choice.reader_calls,
        "agent_calls_per_minute": choice.agent_calls,
    }
    if choice.service.id == "gemini":
        return GeminiClient(choice.key, raw, **options)
    kind = ClaudeAi if choice.service.id == "claude" else ChatAi
    name = choice.service.name
    if choice.service.id == "other":
        name = urlsplit(choice.address).hostname
    return kind(choice.key, raw, service=name, address=choice.address, **options)


def address_problem(address: str) -> str | None:
    """A key may travel only over a safe connection, or stay on this computer."""
    try:
        parts = urlsplit(address)
        host = parts.hostname
    except ValueError:
        host = None
    if not address or not host:
        return "Write the address of the service, for example https://api.example.com/v1."
    if parts.username or parts.query or parts.fragment:
        return "The address may not have a password, “?” or “#”."
    if parts.scheme == "https" or (parts.scheme == "http" and host in _OWN_COMPUTER):
        return None
    return "The address must start with https://. Only this computer may use http://."
