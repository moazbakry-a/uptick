"""Settings from the .env file.

Keys are stored as SecretStr: if one is printed by mistake, Python shows only stars.
"""

from os import environ
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel, SecretStr

from core.ai_services import SERVICES, AiChoice, choice_from

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_FOLDER / ".env"


class Settings(BaseModel):
    jsearch_key: SecretStr | None = None
    theirstack_key: SecretStr | None = None
    ai_service: str = "gemini"
    ai: dict[str, AiChoice]  # every service, also the ones that are not chosen
    data_folder: Path = PROJECT_FOLDER / "data"

    @property
    def chosen_ai(self) -> AiChoice:
        return self.ai[self.ai_service]

    @property
    def has_ads_key(self) -> bool:
        return bool(self.jsearch_key or self.theirstack_key)

    @property
    def can_search(self) -> bool:
        """A real report needs an AI service and at least one source of ads."""
        return self.has_ads_key and self.chosen_ai.missing is None


def load_settings(env_file: Path = ENV_FILE) -> Settings:
    """Reads .env. Lines without a value are ignored, so the defaults stay."""
    values = {**environ, **{k: v for k, v in dotenv_values(env_file).items() if v}}
    found = {
        "jsearch_key": values.get("JSEARCH_API_KEY"),
        "theirstack_key": values.get("THEIRSTACK_API_KEY"),
        "ai_service": values.get("AI_SERVICE", "").lower(),
        "data_folder": values.get("DATA_FOLDER"),
    }
    found = {name: value.strip() for name, value in found.items() if value and value.strip()}
    if found.get("ai_service", "gemini") not in SERVICES:
        raise ValueError(f"AI_SERVICE in .env must be one of: {', '.join(SERVICES)}.")
    return Settings(
        ai={name: choice_from(service, values) for name, service in SERVICES.items()}, **found
    )
