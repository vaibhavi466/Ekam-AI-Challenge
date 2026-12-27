import asyncio
import json
from types import SimpleNamespace

import httpx2 as httpx
import openai

from app.agent import answer, clean
from app.config import ModelLimit
from app.llm import LLM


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


def rate_limited():
    response = httpx.Response(429, request=httpx.Request("POST", "https://example.com"))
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


def test_loop_always_ends_in_handoff():
    client = FakeClient(*[("run_sql", {"sql": "SELECT price FROM items"})] * 4)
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
