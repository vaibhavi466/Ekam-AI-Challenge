"""Read-only access to one customer database."""
import json

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from app.config import MAX_ROWS, SQL_TIMEOUT_MS

MAX_RESULT_CHARS = 6000
CUT_SHORT = "\n(cut short: add filters or aggregate in SQL)"


async def _make_read_only(connection: AsyncConnection) -> None:
    await connection.set_read_only(True)


class Database:
    def __init__(self, db_url: str):
        # min_size=0 means no connection is kept open while nobody is chatting.
        # prepare_threshold=None keeps us compatible with pooled hosts such as Neon.
        self.pool = AsyncConnectionPool(
            db_url, min_size=0, max_size=5, open=False, timeout=8,
            configure=_make_read_only,
            kwargs={"prepare_threshold": None, "connect_timeout": 8},
        )

    async def open(self) -> None:
        await self.pool.open()

    async def close(self) -> None:
        await self.pool.close()

    async def fetch(self, sql, limit: int | None = None) -> tuple[list[str], list[tuple]]:
        async with self.pool.connection() as connection:
            await connection.execute(f"SET LOCAL statement_timeout = {SQL_TIMEOUT_MS}")
            cursor = await connection.execute(sql)
            columns = [column.name for column in cursor.description]
            rows = await (cursor.fetchmany(limit) if limit else cursor.fetchall())
            return columns, rows

    async def query_as_text(self, sql: str) -> str:
        """Run checked SQL and format the rows for the model."""
        columns, rows = await self.fetch(sql, limit=MAX_ROWS + 1)
        if not rows:
            return "0 rows"
        lines = [json.dumps(columns)]
        lines += [json.dumps(row, default=str, ensure_ascii=False) for row in rows[:MAX_ROWS]]
        text = "\n".join(lines)
        if len(rows) > MAX_ROWS or len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + CUT_SHORT
        return text
