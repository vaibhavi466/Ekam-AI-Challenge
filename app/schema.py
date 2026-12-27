"""Turn an unknown database into a short text description, the "schema card"."""
import asyncio
import re
from collections import defaultdict
from dataclasses import dataclass, field

from psycopg import sql

from app.database import CUT_SHORT, Database

# pg_catalog, not information_schema: a read-only user cannot see foreign keys in the latter.
COLUMNS_SQL = """
SELECT n.nspname, c.relname, a.attname, format_type(a.atttypid, a.atttypmod),
       t.typcategory::text, col_description(c.oid, a.attnum), obj_description(c.oid, 'pg_class')
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
JOIN pg_type t ON t.oid = a.atttypid
WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f') AND NOT c.relispartition
  AND n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg\\_%'
  AND has_schema_privilege(n.oid, 'USAGE') AND has_table_privilege(c.oid, 'SELECT')
ORDER BY n.nspname, c.relname, a.attnum
"""
KEYS_SQL = """
SELECT n.nspname, c.relname, pg_get_constraintdef(k.oid)
FROM pg_constraint k
JOIN pg_class c ON c.oid = k.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE k.contype IN ('p', 'f', 'u')
ORDER BY k.contype DESC
"""

SAMPLE_ROWS = 20000       # rows looked at per table
MAX_FULL_TABLE_ROWS = 50   # show every row of tables this small, which saves a model call
MAX_LISTED_VALUES = 40    # list every value of a column with this many or fewer
MAX_CARD_CHARS = 40000
PRIVATE_COLUMN = re.compile(
    r"phone|mobile|cell|^tel|^ph(_?no)?$|e_?mail|^eml|address|passw|token|secret|birth|dob"
    r"|aadhaa?r|passport|card_?n", re.I)
PERSON_TABLE = re.compile(
    r"customer|client|user|member|patient|guest|student|employee|staff|people|person|contact", re.I)
PERSON_NAME_COLUMN = re.compile(r"^(f|l|first|last|full|sur|middle)_?(nm|name)$", re.I)
PERSONAL_VALUE = re.compile(r"[^@\s]+@[^@\s]+\.\w+|\+?[\d\s()-]{10,}")


@dataclass
class Table:
    schema: str
    name: str
    comment: str | None = None
    columns: list[tuple[str, str, str, str | None]] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)
    notes: dict[str, str] = field(default_factory=dict)
    full_rows: str = ""
    private: set[str] = field(default_factory=set)  # columns the bot may never read

    @property
    def full_name(self) -> str:
        return f"{self.schema}.{self.name}"

    @property
    def is_about_people(self) -> bool:
        return bool(PERSON_TABLE.search(self.name)
                    or any(PERSON_NAME_COLUMN.search(column) for column, *_ in self.columns))

    def mark_private_columns(self) -> None:
        """Contact details of people are private. A shop's own phone number is not."""
        for column, *_ in self.columns:
            if PRIVATE_COLUMN.search(column) and (self.is_about_people or PERSON_TABLE.search(column)):
                self.private.add(column.lower())


def quoted(name: str) -> str:
    """Postgres needs double quotes around names with capitals, spaces or symbols."""
    return name if re.fullmatch(r"[a-z_][a-z0-9_]*", name) else f'"{name}"'


async def load_tables(db: Database) -> list[Table]:
    _, column_rows = await db.fetch(COLUMNS_SQL)
    _, key_rows = await db.fetch(KEYS_SQL)
    tables: dict[tuple[str, str], Table] = {}
    for schema, table, column, type_name, category, comment, table_comment in column_rows:
        entry = tables.setdefault((schema, table), Table(schema, table, table_comment))
        entry.columns.append((column, type_name, category, comment))
    for schema, table, definition in key_rows:
        if (schema, table) in tables:
            tables[(schema, table)].keys.append(definition)
    for table in tables.values():
        table.mark_private_columns()
    return list(tables.values())


async def _describe_values(db: Database, table: Table) -> None:
    """Add value ranges and samples. Private columns are never sampled."""
    source = sql.SQL("(SELECT * FROM {} LIMIT {}) s").format(
        sql.Identifier(table.schema, table.name), sql.Literal(SAMPLE_ROWS))
    is_person_table = table.is_about_people
    _, [(row_count,)] = await db.fetch(sql.SQL("SELECT count(*) FROM {}").format(source))

    for column, _, category, _ in table.columns:
        if PRIVATE_COLUMN.search(column):
            continue
        name = sql.Identifier(column)
        if category in ("D", "N"):  # dates and numbers
            _, [(low, high)] = await db.fetch(
                sql.SQL("SELECT min({0})::text, max({0})::text FROM {1}").format(name, source))
            if low is not None:
                table.notes[column] = f"{low} to {high}"
        elif category in ("S", "E"):  # text and enums
            _, rows = await db.fetch(sql.SQL(
                "SELECT {0}::text FROM {1} "
                "WHERE {0} IS NOT NULL GROUP BY {0} ORDER BY count(*) DESC, 1 LIMIT {2}"
            ).format(name, source, sql.Literal(MAX_LISTED_VALUES + 1)))
            if not rows:
                continue
            values = [value[:60] for (value,) in rows]
            if is_person_table and any(PERSONAL_VALUE.fullmatch(value) for value in values):
                table.private.add(column.lower())
                continue
            if len(rows) <= MAX_LISTED_VALUES and (not is_person_table or row_count > 5 * len(rows)):
                table.notes[column] = "values: " + " | ".join(values)
            elif not is_person_table:
                table.notes[column] = "examples: " + " | ".join(values[:4])

    if 0 < row_count <= MAX_FULL_TABLE_ROWS and not is_person_table and not table.private:
        rows = await db.query_as_text(
            sql.SQL("SELECT * FROM {}").format(sql.Identifier(table.schema, table.name)))
        if not rows.endswith(CUT_SHORT):  # never label a partial table "ALL ROWS"
            table.full_rows = rows


async def add_values(db: Database, tables: list[Table]) -> None:
    async def safely(table: Table) -> None:
        async with gate:
            try:
                await _describe_values(db, table)
            except Exception:  # one odd table must not break /connect
                pass

    gate = asyncio.Semaphore(4)
    await asyncio.gather(*(safely(table) for table in tables))


def render_card(tables: list[Table]) -> str:
    """Describe the database. If that is too long, stop showing the bulkiest tables in full."""
    show_full = sorted((t for t in tables if t.full_rows), key=lambda t: len(t.full_rows))
    card = _render(tables, show_full)
    while len(card) > MAX_CARD_CHARS and show_full:
        show_full.pop()
        card = _render(tables, show_full)
    return card[:MAX_CARD_CHARS]


def _render(tables: list[Table], show_full: list[Table]) -> str:
    duplicate_names = defaultdict(int)
    for table in tables:
        duplicate_names[table.name] += 1
    parts = []
    for table in tables:
        needs_schema = table.schema != "public" or duplicate_names[table.name] > 1
        title = f"TABLE {quoted(table.schema) + '.' if needs_schema else ''}{quoted(table.name)}"
        lines = [title + (f"  -- {table.comment}" if table.comment else "")]
        for column, type_name, _, comment in table.columns:
            if column.lower() in table.private:
                lines.append(f"  {quoted(column)}  -- private, cannot be read")
                continue
            # When every row is shown, samples add nothing.
            note = None if table in show_full else table.notes.get(column)
            extra = "; ".join(x for x in (comment, note) if x)
            lines.append(f"  {quoted(column)} {type_name}" + (f"  -- {extra}" if extra else ""))
        lines += [f"  {key}" for key in table.keys]
        if table in show_full:
            lines.append("  ALL ROWS:\n" + table.full_rows)
        parts.append("\n".join(lines))
    return "\n\n".join(parts)
