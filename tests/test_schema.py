import asyncio

from app.database import CUT_SHORT
from app.schema import MAX_CARD_CHARS, Table, _describe_values, render_card


class FakeDatabase:
    def __init__(self, rows_text: str):
        self.rows_text = rows_text

    async def fetch(self, query, limit=None):
        return ["count"], [(40,)]

    async def query_as_text(self, query):
        return self.rows_text


def card_for(rows_text: str) -> str:
    table = Table("public", "faq")
    asyncio.run(_describe_values(FakeDatabase(rows_text), table))
    return render_card([table])


def test_all_rows_is_only_claimed_when_nothing_was_cut():
    assert "ALL ROWS" in card_for('["answer"]\n["yes"]')
    assert "ALL ROWS" not in card_for('["answer"]\n["ye' + CUT_SHORT)


def test_long_card_drops_bulky_rows_but_keeps_every_table():
    tables = [Table("public", f"t{n}", full_rows="x" * (MAX_CARD_CHARS // 4 + n)) for n in range(6)]
    for table in tables:
        table.columns.append(("name", "text", "S", None))
        table.notes["name"] = "examples: a"
    card = render_card(tables)
    assert len(card) <= MAX_CARD_CHARS
    assert all(f"TABLE t{n}\n" in card for n in range(6))
    assert card.count("ALL ROWS") == 3 and card.count("examples: a") == 3
