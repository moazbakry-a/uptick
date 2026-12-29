"""AI services that are called with normal web requests.

ChatAi works with OpenAI, OpenRouter and every other service with the same kind of address, for
example Mistral, Groq or Ollama on your own computer. ClaudeAi works with Claude.
"""

import json
import re
import time
from collections.abc import Callable, Mapping
from types import MappingProxyType

import requests
from pydantic import BaseModel, SecretStr, ValidationError

from clients.ai import ToolCall, Turns
from clients.errors import BadAnswer, KeyProblem, LimitReached, ServiceError
from clients.raw_store import RawStore
from clients.web import LONGEST_WAIT, detail_of, seconds_to_wait

TRIES = 4
TIMEOUT = 300  # seconds. A strong model can think for some minutes.
FORM = "\n\nAnswer only with JSON that follows this JSON schema:\n"
ONE_TOOL = "\n\nAnswer with exactly one tool call."
# Parts of the error codes and texts of the services. Waiting some seconds does not help here.
NO_MONEY = ("insufficient_quota", "credit_balance", "spend_limit", "usage_limit")
DAILY = ("perday", "daily")


class NotAccepted(ServiceError):
    """The service refused the form of a request. A simpler request can still work."""


class WebAi:
    """The common part. The two services below say only how their requests and answers look."""

    path = ""
    version: Mapping[str, str] = MappingProxyType({})  # more headers of this service
    can_force_a_tool = True

    def __init__(
        self,
        key: SecretStr | None,
        raw: RawStore,
        *,
        service: str,
        address: str,
        reader_model: str,
        agent_model: str,
        reader_calls_per_minute: int,
        agent_calls_per_minute: int,
        sleep: Callable[[float], None] = time.sleep,
        session: requests.Session | None = None,
    ):
        self.service = service
        self.reader_model = reader_model
        self.agent_model = agent_model
        self.label = f"{service}: {', '.join(dict.fromkeys((reader_model, agent_model)))}"
        self._key = key or SecretStr("")  # a service on your own computer needs no key
        self._url = address.rstrip("/") + self.path
        self._raw = raw
        self._sleep = sleep
        self._session = session or requests.Session()
        self._turns = Turns(
            {agent_model: agent_calls_per_minute, reader_model: reader_calls_per_minute}, sleep
        )
        self._without_form: set[str] = set()  # models that don't know the setting for a form

    def read[Answer: BaseModel](
        self, prompt: str, answer_type: type[Answer], *, step: str, strong: bool = False
    ) -> Answer:
        """First the service checks the form. The second try also explains it in the prompt."""
        model = self.agent_model if strong else self.reader_model
        form = closed_form(answer_type)
        for is_second_try in (False, True):
            with_setting = model not in self._without_form
            explained = is_second_try or not with_setting
            question = prompt + FORM + json.dumps(form) if explained else prompt
            try:
                answer = self._send(step, self._question(model, question, form, with_setting))
            except NotAccepted:
                if is_second_try or not with_setting:
                    raise
                self._without_form.add(model)
                continue
            try:
                return answer_type.model_validate_json(only_json(self._text(answer)))
            except ValidationError:
                continue
        raise BadAnswer(f"{model} gave an answer that the app can't read (step: {step}).")

    def choose_tool(self, instructions: str, situation: str, tools: list[dict]) -> ToolCall:
        if self.can_force_a_tool:
            try:
                return self._choose(instructions, situation, tools, forced=True)
            except NotAccepted:
                self.can_force_a_tool = False
        return self._choose(instructions, situation + ONE_TOOL, tools, forced=False)

    def _choose(
        self, instructions: str, situation: str, tools: list[dict], *, forced: bool
    ) -> ToolCall:
        body = self._tool_question(self.agent_model, instructions, situation, tools, forced)
        return self._tool_call(self._send("agent", body))

    # --- The two kinds of services --------------------------------------------------------

    def _question(self, model: str, prompt: str, form: dict, with_setting: bool) -> dict:
        raise NotImplementedError

    def _tool_question(
        self, model: str, instructions: str, situation: str, tools: list[dict], forced: bool
    ) -> dict:
        raise NotImplementedError

    def _text(self, answer: dict) -> str:
        raise NotImplementedError

    def _tool_call(self, answer: dict) -> ToolCall:
        raise NotImplementedError

    # --- Sending --------------------------------------------------------------------------

    def _send(self, step: str, body: dict) -> dict:
        model = body["model"]
        for turn in range(1, TRIES + 1):
            self._turns.wait(model)
            try:
                response = self._session.post(
                    self._url, json=body, headers=self._all_headers(), timeout=TIMEOUT
                )
            except requests.RequestException:
                self._sleep(5.0 * 2 ** (turn - 1))
                continue
            answer = _json(response)
            code = response.status_code
            if code < 400 and "error" not in answer:
                self._raw.save("ai", {"step": step, "url": self._url, **body}, answer)
                return answer
            if code < 400:  # OpenRouter can send an error with the code 200
                error = answer["error"]
                code = error.get("code") if isinstance(error, dict) else None
            self._sleep(self._time_to_wait(response, code, model, turn))
        raise ServiceError(f"{self.service} does not answer right now. Try again in a few minutes.")

    def _all_headers(self) -> dict[str, str]:
        key = self._key.get_secret_value()
        return {**self.version, **({"Authorization": f"Bearer {key}"} if key else {})}

    def _time_to_wait(self, response, code: object, model: str, turn: int) -> float:
        """Seconds before the next try, or a clear error if waiting does not help."""
        detail = detail_of(response, self._key)
        words = re.sub(r"[\s-]", "", response.text.lower())
        if code == 402 or (code == 429 and any(word in words for word in NO_MONEY)):
            raise LimitReached(f"{self.service} has no credit left for this key. {detail}")
        if code == 429:
            wait = seconds_to_wait(response.headers, 20.0 * turn)
            if any(word in words for word in DAILY) or wait > LONGEST_WAIT or turn == TRIES:
                raise LimitReached(f"The limit of {model} is reached. Continue later. {detail}")
            return wait
        if code in (401, 403):
            raise KeyProblem(f"{self.service} refused the key. Check it on the AI model page.")
        if code == 404:
            raise NotAccepted(f"{self.service} did not find {model}. Check its name. {detail}")
        if isinstance(code, int) and 400 <= code < 500 and code not in (408, 409):
            raise NotAccepted(f"{self.service} did not accept the request. {detail}")
        return 5.0 * 2 ** (turn - 1)  # busy server


class ChatAi(WebAi):
    path = "/chat/completions"

    def _question(self, model: str, prompt: str, form: dict, with_setting: bool) -> dict:
        body = {"model": model, "messages": [{"role": "user", "content": prompt}]}
        if with_setting:
            schema = {"name": "answer", "schema": form, "strict": True}
            body["response_format"] = {"type": "json_schema", "json_schema": schema}
        return body

    def _tool_question(
        self, model: str, instructions: str, situation: str, tools: list[dict], forced: bool
    ) -> dict:
        return {
            "model": model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": situation},
            ],
            "tools": [{"type": "function", "function": tool} for tool in tools],
            "tool_choice": "required" if forced else "auto",
        }

    def _message(self, answer: dict) -> dict:
        choices = answer.get("choices") or [{}]
        return choices[0].get("message") or {}

    def _text(self, answer: dict) -> str:
        return self._message(answer).get("content") or ""

    def _tool_call(self, answer: dict) -> ToolCall:
        """If the model asks for several tools at once, only the first one counts."""
        for call in self._message(answer).get("tool_calls") or []:
            try:
                arguments = json.loads(call["function"].get("arguments") or "{}")
            except ValueError:
                arguments = {}  # the agent then hears that the arguments are not complete
            return ToolCall(call["function"]["name"], arguments if arguments else {})
        return ToolCall("", {})


class ClaudeAi(WebAi):
    path = "/messages"
    version = MappingProxyType({"anthropic-version": "2026-10-21"})
    can_force_a_tool = False  # the newest models refuse it
    longest_answer = 32_000  # tokens, together with the thinking of the model

    def _question(self, model: str, prompt: str, form: dict, with_setting: bool) -> dict:
        body = {
            "model": model,
            "max_tokens": self.longest_answer,
            "messages": [{"role": "user", "content": prompt}],
        }
        if with_setting:
            body["output_config"] = {"format": {"type": "json_schema", "schema": form}}
        return body

    def _tool_question(
        self, model: str, instructions: str, situation: str, tools: list[dict], forced: bool
    ) -> dict:
        return {
            "model": model,
            "max_tokens": self.longest_answer,
            "system": instructions,
            "messages": [{"role": "user", "content": situation}],
            "tools": [
                {
                    "name": tool["name"],
                    "description": tool["description"],
                    "input_schema": tool["parameters"],
                }
                for tool in tools
            ],
        }

    def _text(self, answer: dict) -> str:
        parts = answer.get("content") or []
        return "".join(part["text"] for part in parts if part.get("type") == "text")

    def _tool_call(self, answer: dict) -> ToolCall:
        for part in answer.get("content") or []:
            if part.get("type") == "tool_use":
                return ToolCall(part["name"], dict(part.get("input") or {}))
        return ToolCall("", {})


def closed_form(answer_type: type[BaseModel]) -> dict:
    """The JSON schema in the strict form: every field is needed, and no other one is allowed."""
    return _closed(answer_type.model_json_schema())


def _closed(schema):
    if isinstance(schema, list):
        return [_closed(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    # "title" is only a label from Pydantic, but it can also be the name of a field.
    result = {
        key: _closed(value)
        for key, value in schema.items()
        if key != "default" and not (key == "title" and isinstance(value, str))
    }
    if schema.get("type") == "object" and "properties" in schema:
        result |= {"additionalProperties": False, "required": list(schema["properties"])}
    return result


def only_json(text: str) -> str:
    """Some models write their thoughts or a sentence around the JSON."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    return text[text.find("{") : text.rfind("}") + 1]


def _json(response) -> dict:
    try:
        answer = response.json()
    except ValueError:
        return {"error": {"message": "The answer is not JSON."}}
    return answer if isinstance(answer, dict) else {"error": {"message": "Strange answer."}}
