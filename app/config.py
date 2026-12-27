"""All settings in one place, read from environment variables."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

CHAT_DEADLINE_SECONDS = 25      # the contest limit is 30
CONNECT_DEADLINE_SECONDS = 45   # the contest limit is 60
SQL_TIMEOUT_MS = 5000
MAX_ROWS = 50
MAX_MODEL_CALLS = 4
HISTORY_TURNS = 6
MAX_ANSWER_CHARS = 1000


# Models separated by "," share the work. Models after "|" are used only when those are busy.
# Each entry is name:requests_per_minute:tokens_per_minute.
DEFAULT_MODELS = "gemini-3.5-flash-lite:15:250000,gemini-3.1-flash-lite:15:250000|gemma-4-26b-a4b-it:30:16000"


@dataclass(frozen=True)
class ModelLimit:
    name: str
    requests_per_minute: int
    tokens_per_minute: int = 250_000
    tier: int = 0


def model_limits() -> list[ModelLimit]:
    limits = []
    for tier, group in enumerate(os.getenv("MODELS", DEFAULT_MODELS).split("|")):
        for item in group.split(","):
            name, requests, tokens = item.strip().split(":")
            limits.append(ModelLimit(name, int(requests), int(tokens), tier))
    return limits


API_KEY = os.getenv("GEMINI_API_KEY", "")
BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
SOURCE_KEY = os.getenv("SOURCE_KEY", "")
# Render sets this. Its free plan sleeps after 15 quiet minutes and needs a minute to wake up.
PUBLIC_URL = os.getenv("RENDER_EXTERNAL_URL", "")
KEEP_AWAKE_SECONDS = 600
