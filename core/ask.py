"""Asks the AI and saves the answer. The same question is never asked twice.

This saves free calls, and it gives the same report for the same data every time.
"""

import hashlib
import json

from pydantic import BaseModel

from clients.ai import AiClient, ToolCall
from core.prompts import Prompt
from db.store import Store


class Ask:
    def __init__(self, ai: AiClient, store: Store):
        self._ai = ai
        self._store = store

    def __call__[Answer: BaseModel](
        self,
        prompt: Prompt,
        answer_type: type[Answer],
        *,
        strong: bool = False,
        fresh: bool = False,
        **values: object,
    ) -> Answer:
        """strong=True uses the better model, which has a small daily limit.

        fresh=True does not use a saved answer. It is only for "Try again".
        """
        question = prompt.fill(**values)
        model = self._ai.agent_model if strong else self._ai.reader_model
        key = _key(model, prompt, question)
        if not fresh and (saved := self._store.answer(key)):
            return answer_type.model_validate_json(saved)
        answer = self._ai.read(question, answer_type, step=prompt.step, strong=strong)
        self._store.save_answer(key, prompt.step, answer.model_dump_json())
        return answer

    def for_tool(self, prompt: Prompt, situation: str, tools: list[dict]) -> ToolCall:
        """The agent chooses one of the tools."""
        key = _key(self._ai.agent_model, prompt, f"{situation}\n{json.dumps(tools)}")
        if saved := self._store.answer(key):
            return ToolCall(**json.loads(saved))
        call = self._ai.choose_tool(prompt.text, situation, tools)
        self._store.save_answer(key, prompt.step, json.dumps(vars(call), ensure_ascii=False))
        return call


def _key(model: str, prompt: Prompt, question: str) -> str:
    """Another model gets the question again, because its answer can be different."""
    text = f"{model} {prompt.step} {prompt.version}\n{question}"
    return hashlib.sha256(text.encode()).hexdigest()
