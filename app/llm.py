"""Call the language model while staying inside free-tier limits."""
import asyncio
import logging
import time
from collections import deque

import openai

from app import config

log = logging.getLogger("ekam")

# Healthy calls take one to three seconds. Giving up early leaves time to try the other model.
CALL_TIMEOUT_SECONDS = 5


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

    def load(self) -> tuple[float, float]:
        """Sort key: the soonest free model first, then the least used one."""
        return self.wait_time(), len(self.calls) / self.per_minute


class LLM:
    def __init__(self, client=None, limits: list[config.ModelLimit] | None = None):
        self.client = client or openai.AsyncOpenAI(
            api_key=config.API_KEY or "missing", base_url=config.BASE_URL,
            max_retries=0, timeout=CALL_TIMEOUT_SECONDS)
        self.models = [PacedModel(limit) for limit in limits or config.model_limits()]

    async def ask(self, messages: list[dict], tools: list[dict]):
        """Return the model's message, retrying until the caller's deadline cancels us."""
        while True:
            model = min(self.models, key=PacedModel.load)
            if (wait := model.wait_time()) > 0:
                await asyncio.sleep(min(wait, 0.5))
                continue
            started = time.monotonic()
            model.calls.append(started)
            try:
                response = await self.client.chat.completions.create(
                    model=model.name, messages=messages, tools=tools, tool_choice="required")
                log.info("model=%s seconds=%.1f", model.name, time.monotonic() - started)
                if response.choices:
                    return response.choices[0].message
                log.warning("model=%s returned no choices", model.name)
            except openai.APIError as error:
                log.warning("model=%s error=%s status=%s", model.name, type(error).__name__,
                            getattr(error, "status_code", None))
                pause = 10 if isinstance(error, openai.RateLimitError) else 1
                model.blocked_until = time.monotonic() + pause
