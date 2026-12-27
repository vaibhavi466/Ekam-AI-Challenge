import asyncio
import json
import time
from types import SimpleNamespace

import httpx2 as httpx
import openai
import pytest

from app.agent import answer, clean
from app.config import MAX_MODEL_CALLS, ModelLimit
from app.llm import LLM, PacedModel, messages_for, read_rate_limit


class FakeDatabase:
    async def query_as_text(self, sql):
        return '["price"]\n[3519]'


class FakeClient:
    """Plays back scripted model turns and records what it was sent."""

    def __init__(self, *turns):
        self.turns, self.requests = list(turns), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    async def create(self, **request):
        self.requests.append(request | {"messages": list(request["messages"])})
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        name, arguments = turn
        message = openai.types.chat.ChatCompletionMessage.model_validate({
            "role": "assistant", "tool_calls": [{
                "id": "c1", "type": "function",
                "extra_content": {"google": {"thought_signature": "keep-me"}},
                "function": {"name": name, "arguments": json.dumps(arguments)}}]})
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def ask(client):
    llm = LLM(client, [ModelLimit("first", 10), ModelLimit("second", 10)])
    return asyncio.run(answer(llm, FakeDatabase(), "card", {"public.items": set()}, [], "lamp price?"))


def rate_limited(text="slow down"):
    response = httpx.Response(429, text=text, request=httpx.Request("POST", "https://example.com"))
    return openai.RateLimitError("slow down", response=response, body=None)


def test_query_then_reply():
    client = FakeClient(("run_sql", {"sql": "SELECT price FROM items"}),
                        ("reply", {"answer": "It is Rs 3,519.", "basis": "found"}))
    reply = ask(client)
    assert (reply.answer, reply.handoff) == ("It is Rs 3,519.", False)
    assert "3519" in client.requests[1]["messages"][-1]["content"]
    assert "keep-me" in json.dumps(client.requests[1]["messages"])


def test_rejected_sql_goes_back_to_the_model():
    client = FakeClient(("run_sql", {"sql": "DROP TABLE items"}),
                        ("reply", {"answer": "ok", "basis": "found"}))
    ask(client)
    assert client.requests[1]["messages"][-1]["content"].startswith("REJECTED")


def test_rate_limit_switches_model():
    client = FakeClient(rate_limited(), ("reply", {"answer": "ok", "basis": "found"}))
    assert ask(client).answer == "ok"
    assert [r["model"] for r in client.requests] == ["first", "second"]


DAILY = json.dumps([{"error": {"code": 429, "details": [
    {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
    {"retryDelay": "7s"}]}}], indent=2)


def test_rate_limit_message_tells_daily_from_minute():
    assert read_rate_limit(rate_limited(DAILY)) == (
        "GenerateRequestsPerDayPerProjectPerModel-FreeTier", 900)
    minute = DAILY.replace("PerDay", "PerMinute")
    assert read_rate_limit(rate_limited(minute))[1] == 3
    assert read_rate_limit(rate_limited("Please retry in 12.5s.")) == ("unnamed", 3)
    assert read_rate_limit(rate_limited()) == ("unnamed", 3)


def test_spent_daily_quota_hands_off_at_once_without_more_calls():
    client = FakeClient(rate_limited(DAILY), rate_limited(DAILY))
    llm = LLM(client, [ModelLimit("first", 10), ModelLimit("second", 10)])
    started = time.monotonic()
    for _ in range(2):  # the second message must not call any model
        assert asyncio.run(answer(llm, FakeDatabase(), "card", {}, [], "hi")).handoff is True
    assert time.monotonic() - started < 1
    assert len(client.requests) == 2


def test_loop_always_ends_in_handoff():
    client = FakeClient(*[("run_sql", {"sql": "SELECT price FROM items"})] * MAX_MODEL_CALLS)
    assert ask(client).handoff is True


def test_clean_removes_markdown_and_limits_length():
    assert clean("**Yes**, `A` has 14.") == "Yes, A has 14."
    assert len(clean("a" * 2000)) == 1000


def test_code_sets_handoff_from_the_basis():
    for basis, handoff in [("not_listed", False), ("not_covered", True), ("needs_person", True)]:
        assert ask(FakeClient(("reply", {"basis": basis, "answer": "ok"}))).handoff is handoff


def test_handoff_never_sends_the_models_wording():
    reply = ask(FakeClient(("reply", {"basis": "needs_person", "answer": "Her email is a@b.com"})))
    assert "a@b.com" not in reply.answer


def test_invented_number_gets_one_repair_then_handoff():
    bad = ("reply", {"basis": "found", "answer": "It is Rs 9,999."})
    fixed = ask(FakeClient(bad, ("reply", {"basis": "found", "answer": "No price listed."})))
    assert (fixed.answer, fixed.handoff) == ("No price listed.", False)
    assert ask(FakeClient(bad, bad)).handoff is True


def test_slow_model_is_overtaken_by_the_other(monkeypatch):
    monkeypatch.setattr("app.llm.HEDGE_SECONDS", 0.05)
    client = FakeClient(("reply", {"basis": "found", "answer": "fast"}))
    quick_create = client.create

    async def create(**request):
        if request["model"] == "first":
            await asyncio.sleep(5)
        return await quick_create(**request)

    client.chat.completions.create = create
    assert ask(client).answer == "fast"


def test_oldest_message_gets_the_next_free_call():
    llm = LLM(FakeClient(("reply", {"basis": "found", "answer": "ok"})), [ModelLimit("only", 5)])
    llm.waiting.append(1.0)  # an older message is already waiting

    async def newer_then_older():
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.5):
                await llm.ask([], [], arrived=2.0)
        llm.waiting.clear()
        assert await llm.ask([], [], arrived=1.0)

    asyncio.run(newer_then_older())
    assert llm.waiting == []


def test_token_limit_makes_a_model_wait():
    model = PacedModel(ModelLimit("small", 30, 1000))
    model.calls.append((time.monotonic(), 700))
    assert model.wait_time(200) == 0
    assert 59 < model.wait_time(400) <= 60


def test_second_tier_is_used_only_when_the_first_is_full():
    client = FakeClient(*[("reply", {"basis": "found", "answer": "ok"})] * 3)
    llm = LLM(client, [ModelLimit("backup", 9, tier=1), ModelLimit("main", 2)])
    for _ in range(3):
        asyncio.run(answer(llm, FakeDatabase(), "card", {}, [], "hi"))
    assert [r["model"] for r in client.requests] == ["main", "main", "backup"]


def test_provider_out_of_credit_falls_back_to_the_other():
    response = httpx.Response(402, request=httpx.Request("POST", "https://example.com"))
    broke = openai.APIStatusError("payment required", response=response, body=None)
    client = FakeClient(broke, *[("reply", {"basis": "found", "answer": "ok"})] * 2)
    llm = LLM(client, [ModelLimit("paid", 300, provider="cerebras"), ModelLimit("free", 15, tier=1)])
    for _ in range(2):
        assert asyncio.run(answer(llm, FakeDatabase(), "card", {}, [], "hi")).answer == "ok"
    assert [r["model"] for r in client.requests] == ["paid", "free", "free"]


def test_turns_are_adapted_when_the_provider_changes():
    call = {"id": "c1", "type": "function", "function": {"name": "reply", "arguments": "{}"}}
    signed = call | {"extra_content": {"google": {"thought_signature": "real"}}}
    history = [{"role": "assistant", "reasoning": "hmm", "tool_calls": [call]},
               {"role": "assistant", "tool_calls": [signed]}]
    other, own = messages_for("gemini", history)
    assert "reasoning" not in other
    assert "skip_thought" in json.dumps(other["tool_calls"])
    assert "real" in json.dumps(own) and "skip_thought" not in json.dumps(own)
    assert "extra_content" not in json.dumps(messages_for("cerebras", history))
