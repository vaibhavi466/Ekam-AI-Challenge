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


@dataclass(frozen=True)
class ModelLimit:
    name: str
    per_minute: int


def model_limits() -> list[ModelLimit]:
    raw = os.getenv("MODELS", "gemini-3.5-flash-lite:15,gemini-3.1-flash-lite:15")
    limits = []
    for item in raw.split(","):
        name, _, per_minute = item.strip().partition(":")
        limits.append(ModelLimit(name, int(per_minute or 15)))
    return limits


API_KEY = os.getenv("GEMINI_API_KEY", "")
BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
SOURCE_KEY = os.getenv("SOURCE_KEY", "")
