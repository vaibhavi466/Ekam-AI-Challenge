"""Call free language models, staying inside their limits and surviving slow or failed calls."""
import asyncio
import json
import logging
import re
import time
from collections import deque

import openai

from app import config

log = logging.getLogger("ekam")

# A healthy call takes about one second. After this long we also ask another model.
HEDGE_SECONDS = 2.5
HEDGE_MAX_LOAD = 0.8  # but only while that model has some of its minute left
CALL_TIMEOUT_SECONDS = 8
DAILY_QUOTA_PAUSE_SECONDS = 900  # a spent daily quota will not return soon, but look now and then
CHARS_PER_TOKEN = 3.5  # rough, on the safe side


def messages_for(provider: str, messages: list[dict]) -> list[dict]:
    """Adapt earlier model turns, which another provider may have written, to this provider."""
    adapted = []
    for message in messages:
        if message.get("tool_calls"):
            if provider == "gemini":
                # Gemini wants its signature on every tool call; this value is Google's stand-in
                # for calls that another model made.
                stand_in = {"google": {"thought_signature": "skip_thought_signature_validator"}}
                calls = [{"extra_content": stand_in, **call} for call in message["tool_calls"]]
                dropped = {"reasoning"}
            else:
                calls = [{key: value for key, value in call.items() if key != "extra_content"}
                         for call in message["tool_calls"]]
                dropped = {"extra_content"}
            message = {key: value for key, value in message.items() if key not in dropped}
            message["tool_calls"] = calls
        adapted.append(message)
    return adapted


def read_rate_limit(error: openai.RateLimitError) -> tuple[str, float]:
    """Return which quota was hit, and how many seconds to leave the model alone."""
    text = error.response.text  # Gemini sends a list here, which the SDK leaves out of str(error)
    names = re.findall(r"quotaId\W+([\w-]+)", text) or re.findall(r"quota_?[mM]etric\W+([\w./-]+)", text)
    if re.search(r"per[_ ]?day", " ".join(names) or text, re.I):
        return ",".join(names) or "daily", DAILY_QUOTA_PAUSE_SECONDS
    delay = re.search(r"(?:retryDelay\W+|retry in )([\d.]+)", text)
    header = error.response.headers.get("retry-after", "")
    seconds = float(delay[1].rstrip(".")) if delay else float(header) if header.isdigit() else 5
    # Providers name the worst case. Room comes back sooner, and asking again costs nothing.
    return ",".join(names) or "unnamed", min(seconds, 3)


class PacedModel:
    """Remembers the last minute of calls so we wait instead of being refused."""

    def __init__(self, limit: config.ModelLimit):
        self.name = limit.name
        self.limit = limit
        self.calls: deque[tuple[float, float]] = deque()  # (time, tokens)
        self.blocked_until = 0.0

    def wait_time(self, tokens: float) -> float:
        """Seconds until this model may be called with `tokens` more tokens."""
        now = time.monotonic()
        while self.calls and now - self.calls[0][0] >= 60:
            self.calls.popleft()
        calls_left = len(self.calls)
        tokens_used = sum(used for _, used in self.calls)
        wait = 0.0
        for called_at, used in self.calls:  # oldest first: how many must expire to make room?
            if (calls_left < self.limit.requests_per_minute
                    and tokens_used + tokens <= self.limit.tokens_per_minute):
                break
            wait = called_at + 60 - now
            calls_left -= 1
            tokens_used -= used
        return max(wait, self.blocked_until - now, 0.0)

    def load(self) -> float:
        return len(self.calls) / self.limit.requests_per_minute


class LLM:
    def __init__(self, client=None, limits: list[config.ModelLimit] | None = None):
        self.clients = {name: client or openai.AsyncOpenAI(
            api_key=provider.api_key or "missing", base_url=provider.base_url,
            max_retries=0, timeout=CALL_TIMEOUT_SECONDS)
            for name, provider in config.PROVIDERS.items()}
        self.models = [PacedModel(limit) for limit in limits or config.model_limits()]
        self.waiting: list[float] = []  # arrival times of messages waiting for a free slot

    async def _call(self, model: PacedModel, messages: list[dict], tools: list[dict]):
        """Return the model's message, or None if the call failed."""
        started = time.monotonic()
        try:
            provider = model.limit.provider
            response = await self.clients[provider].chat.completions.create(
                model=model.name, messages=messages_for(provider, messages), tools=tools,
                tool_choice="required", **config.PROVIDERS[provider].options)
        except openai.APIError as error:
            quota, pause = "-", 1.0
            if isinstance(error, openai.RateLimitError):
                quota, pause = read_rate_limit(error)
            elif getattr(error, "status_code", None) in (401, 402, 403):
                quota, pause = "no access or credit", DAILY_QUOTA_PAUSE_SECONDS
            log.warning("model=%s error=%s status=%s quota=%s pause=%.0f provider_says=%.150s",
                        model.name, type(error).__name__, getattr(error, "status_code", None),
                        quota, pause, getattr(error, "message", "").replace("\n", " "))
            model.blocked_until = time.monotonic() + pause
            return None
        usage = getattr(response, "usage", None)
        cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", None)
        log.info("model=%s seconds=%.1f tokens_in=%s cached=%s tokens_out=%s", model.name,
                 time.monotonic() - started, getattr(usage, "prompt_tokens", None), cached,
                 getattr(usage, "completion_tokens", None))
        return response.choices[0].message if response.choices else None

    async def ask(self, messages: list[dict], tools: list[dict], arrived: float | None = None):
        """Return the first good reply, retrying until the caller's deadline cancels us.

        Returns None at once if every model is out of quota for longer than a chat may take.

        When calls run short the customer who has waited longest goes first. Otherwise every
        message in a burst gets one call, none gets its last one, and all of them time out.
        """
        arrived = arrived or time.monotonic()
        tokens = len(json.dumps([messages, tools], ensure_ascii=False)) / CHARS_PER_TOKEN
        running: dict[asyncio.Task, PacedModel] = {}
        self.waiting.append(arrived)
        try:
            while True:
                idle = [model for model in self.models if model not in running.values()]
                ready = [model for model in idle if model.wait_time(tokens) == 0]
                if running:
                    ready = [model for model in ready if model.load() < HEDGE_MAX_LOAD]
                elif arrived > min(self.waiting):
                    ready = []
                if ready:
                    model = min(ready, key=lambda m: (m.limit.tier, m.load()))
                    model.calls.append((time.monotonic(), tokens))
                    if running:
                        log.info("model=%s hedge", model.name)
                    else:
                        self.waiting.remove(arrived)
                    running[asyncio.create_task(self._call(model, messages, tools))] = model
                elif not running:
                    give_up_at = time.monotonic() + config.CHAT_DEADLINE_SECONDS
                    if all(model.blocked_until > give_up_at for model in self.models):
                        return None
                    await asyncio.sleep(0.2)
                    continue
                done, _ = await asyncio.wait(
                    running, timeout=HEDGE_SECONDS, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    del running[task]
                    if message := task.result():
                        return message
                if not running:
                    self.waiting.append(arrived)
        finally:
            if arrived in self.waiting:
                self.waiting.remove(arrived)
            for task in running:
                task.cancel()
