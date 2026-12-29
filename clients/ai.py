"""What the app needs from an AI service. Every service gives the same two answers.

read:         the AI fills in a form, for example the facts of an ad.
choose_tool:  the AI chooses the next step of the agent.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel


@dataclass(frozen=True)
class ToolCall:
    """The tool that the model chose. An empty name means that it chose nothing."""

    name: str
    arguments: dict


class AiClient(Protocol):
    label: str  # the name of the service and of its models, for the report
    reader_model: str  # reads the CV and the ads
    agent_model: str  # plans the search and writes the roadmap

    def read[Answer: BaseModel](
        self, prompt: str, answer_type: type[Answer], *, step: str, strong: bool = False
    ) -> Answer:
        """Sends one prompt and returns the answer as a Pydantic object."""

    def choose_tool(self, instructions: str, situation: str, tools: list[dict]) -> ToolCall:
        """Asks the model for its next step. It must answer with one of the tools."""


def tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    """Describes one tool. Each service puts these four parts into its own form."""
    parameters = {"type": "object", "properties": properties, "required": required}
    return {"name": name, "description": description, "parameters": parameters}


class Turns:
    """Keeps the calls of one model far enough apart for the limit per minute.

    A report runs in the background, so two parts of the app can ask at the same time.
    """

    def __init__(self, calls_per_minute: dict[str, int], sleep: Callable[[float], None]):
        self.pause = {model: 60 / calls for model, calls in calls_per_minute.items()}
        self._sleep = sleep
        self._lock = threading.Lock()
        self._last_call: dict[str, float] = {}

    def wait(self, model: str) -> None:
        with self._lock:
            if model in self._last_call:
                wait = self._last_call[model] + self.pause[model] - time.monotonic()
                if wait > 0:
                    self._sleep(wait)
            self._last_call[model] = time.monotonic()
