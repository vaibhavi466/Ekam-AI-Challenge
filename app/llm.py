"""Call the language model while staying inside free-tier limits."""
import asyncio
import logging
import time
from collections import deque

import openai

from app import config

log = logging.getLogger("ekam")


class NoModelAvailable(Exception):
    pass


class PacedModel:
    """Remembers recent call times so we wait instead of being refused."""

    def __init__(self, limit: config.ModelLimit):
        self.name = limit.name
        self.per_minute = limit.per_minute
        self.calls: deque[float] = deque()
        self.blocked_until = 0.0

    def wait_time(self) -> float:
        now = time.monotonic()
        while self.calls and now - self.calls[0] >= 60:
            self.calls.popleft()
        window = 60 - (now - self.calls[0]) if len(self.calls) >= self.per_minute else 0.0
        return max(window, self.blocked_until - now, 0.0)


class LLM:
    def __init__(self, client=None, limits: list[config.ModelLimit] | None = None):
        self.client = client or openai.AsyncOpenAI(
            api_key=config.API_KEY or "missing", base_url=config.BASE_URL,
            max_retries=0, timeout=15)
        self.models = [PacedModel(limit) for limit in limits or config.model_limits()]

    async def ask(self, messages: list[dict], tools: list[dict]):
        """Return the model's message. The caller's deadline cancels us if we wait too long."""
        for _ in range(2 * len(self.models)):
            model = min(self.models, key=PacedModel.wait_time)  # ties keep the listed order
            while (wait := model.wait_time()) > 0:
                await asyncio.sleep(min(wait, 1))
                model = min(self.models, key=PacedModel.wait_time)
            model.calls.append(time.monotonic())
            try:
                response = await self.client.chat.completions.create(
                    model=model.name, messages=messages, tools=tools, tool_choice="required")
                if response.choices:
                    return response.choices[0].message
                log.warning("model=%s returned no choices", model.name)
            except openai.APIError as error:
                log.warning("model=%s error=%s", model.name, type(error).__name__)
                pause = 30 if isinstance(error, openai.RateLimitError) else 5
                model.blocked_until = time.monotonic() + pause
        raise NoModelAvailable
