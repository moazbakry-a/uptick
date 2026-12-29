"""The connection to Google Gemini.

It uses the Interactions API, which Google recommends for new projects. Two important settings:
- store=False: Google does not keep the request, because it can contain CV text.
- attempts=1: the package repeats failed calls up to 5 times by default. That can use up the
  small daily limit, so this file decides itself when to wait and try again.
"""

import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel, SecretStr, ValidationError

from clients.ai import ToolCall, Turns
from clients.errors import BadAnswer, KeyProblem, LimitReached, ServiceError
from clients.raw_store import RawStore
from clients.web import hide_key

LONGEST_WAIT = 65  # seconds. The minute limit is always free again after this time.
TRIES = 4


class GeminiClient:
    def __init__(
        self,
        key: SecretStr,
        raw: RawStore,
        *,
        reader_model: str,
        agent_model: str,
        reader_calls_per_minute: int = 10,
        agent_calls_per_minute: int = 5,
        sleep: Callable[[float], None] = time.sleep,
        transport=None,
    ):
        # Imported here because the package loads slowly and demo mode doesn't need it.
        from google import genai
        from google.genai import types

        self.reader_model = reader_model
        self.agent_model = agent_model
        models = dict.fromkeys((reader_model, agent_model))
        self.label = f"Google Gemini: {', '.join(models)}"
        self._key = key
        self._raw = raw
        self._sleep = sleep
        self._turns = Turns(
            {agent_model: agent_calls_per_minute, reader_model: reader_calls_per_minute}, sleep
        )
        self._client = genai.Client(
            api_key=key.get_secret_value(),
            http_options=types.HttpOptions(
                timeout=180_000,
                retry_options=types.HttpRetryOptions(attempts=1),
                client_args={"transport": transport} if transport else None,
            ),
        )

    def read[Answer: BaseModel](
        self, prompt: str, answer_type: type[Answer], *, step: str, strong: bool = False
    ) -> Answer:
        """Sends one prompt and returns the answer as a Pydantic object."""
        model = self.agent_model if strong else self.reader_model
        answer_format = {
            "type": "text",
            "mime_type": "application/json",
            "schema": answer_type.model_json_schema(),
        }
        for _ in range(2):
            interaction = self._send(model, step, input=prompt, response_format=answer_format)
            try:
                return answer_type.model_validate_json(interaction.output_text or "")
            except ValidationError:
                continue
        raise BadAnswer(f"Gemini gave an answer that the app can't read (step: {step}).")

    def choose_tool(self, instructions: str, situation: str, tools: list[dict]) -> ToolCall:
        """Asks the model for its next step. It must answer with one of the tools."""
        interaction = self._send(
            self.agent_model,
            "agent",
            system_instruction=instructions,
            input=situation,
            tools=[{"type": "function", **tool} for tool in tools],
            generation_config={"tool_choice": "any"},
        )
        # If the model asks for several tools at once, only the first one counts.
        # It can choose again after it sees the result.
        for step in interaction.steps or []:
            if step.type == "function_call":
                return ToolCall(step.name, dict(step.arguments or {}))
        return ToolCall("", {})

    def _send(self, model: str, step: str, **request):
        for turn in range(1, TRIES + 1):
            self._turns.wait(model)
            try:
                interaction = self._client.interactions.create(model=model, store=False, **request)
            except Exception as error:
                # The package keeps its error classes private, but all of them have status_code.
                if not hasattr(error, "status_code"):
                    raise
                self._sleep(self._time_to_wait(error, model, turn))
                continue
            answer = interaction.model_dump(mode="json", exclude_none=True, warnings=False)
            asked = {"step": step, "model": model, "input": request["input"]}
            self._raw.save("gemini", asked, answer)
            return interaction
        raise ServiceError("Gemini does not answer right now. Try again in a few minutes.")

    def _time_to_wait(self, error: Exception, model: str, turn: int) -> float:
        """Seconds before the next try, or a clear error if waiting does not help."""
        code = error.status_code
        text = hide_key(str(error), self._key)
        if code == 429:
            if _is_daily_limit(text) or turn == TRIES:
                resets_at = next_daily_reset()
                raise LimitReached(
                    f"The free daily limit of {model} is used up. "
                    f"It starts again at {resets_at:%H:%M on %d %B}.",
                    resets_at,
                ) from None
            return _suggested_wait(error, text) or 20.0 * turn
        if code in (401, 403) or "api key not valid" in text.lower():
            raise KeyProblem(
                "Google Gemini refused the key. Check it on the AI model page."
            ) from None
        if code == 404:
            raise ServiceError(
                f"Google Gemini does not know {model}. Check its name on the AI model page."
            ) from None
        if code is not None and code < 500:
            raise ServiceError(f"Gemini did not accept the request: {text[:200]}") from None
        return 5.0 * 2 ** (turn - 1)  # busy server or lost connection


def _is_daily_limit(text: str) -> bool:
    words = re.sub(r"[\s_-]", "", text.lower())
    return "perday" in words or "daily" in words


def _suggested_wait(error: Exception, text: str) -> float | None:
    """Google can say how long to wait, in a header or in the text ("retryDelay": "34s")."""
    response = getattr(error, "response", None)
    header = response.headers.get("retry-after", "") if response is not None else ""
    match = re.search(r"retry_?delay\W+(\d+(?:\.\d+)?)s", text, re.IGNORECASE)
    value = header if re.fullmatch(r"\d+(\.\d+)?", header) else (match[1] if match else None)
    return min(float(value) + 1, LONGEST_WAIT) if value else None


def next_daily_reset(now: datetime | None = None) -> datetime:
    """The daily limits start again at midnight Pacific time. Returned in local time."""
    now = now or datetime.now().astimezone()
    pacific = now.astimezone(ZoneInfo("America/Los_Angeles"))
    midnight = (pacific + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(now.tzinfo)
