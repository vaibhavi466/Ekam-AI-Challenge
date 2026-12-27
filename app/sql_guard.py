"""Reject any SQL that is not a single, plain SELECT on known tables."""
import sqlglot
from sqlglot import exp

FORBIDDEN_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop,
    exp.Alter, exp.Command, exp.Into, exp.Lock,
)
BLOCKED_FUNCTIONS = {"dblink", "set_config", "current_setting", "nextval", "setval"}
BLOCKED_PREFIXES = ("pg_", "lo_", "dblink_")


class UnsafeSQL(ValueError):
    """The message is safe to show to the model so it can fix its query."""


def _is_blocked(function: exp.Func) -> bool:
    name = (function.name if isinstance(function, exp.Anonymous) else function.sql_name()).lower()
    return name in BLOCKED_FUNCTIONS or name.startswith(BLOCKED_PREFIXES) or "_to_xml" in name


def check_sql(sql: str, allowed_tables: set[str]) -> None:
    """Raise UnsafeSQL unless `sql` is safe. `allowed_tables` holds lowercase "schema.table"."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.SqlglotError as error:
        raise UnsafeSQL("the SQL could not be parsed") from error
    if len(statements) != 1:
        raise UnsafeSQL("send exactly one statement")
    tree = statements[0]
    if not isinstance(tree, exp.Query) or any(tree.find(node) for node in FORBIDDEN_NODES):
        raise UnsafeSQL("only a plain SELECT is allowed")
    if any(_is_blocked(function) for function in tree.find_all(exp.Func)):
        raise UnsafeSQL("that function is not allowed")

    bare_names = {name.split(".", 1)[1] for name in allowed_tables}
    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if isinstance(table.this, exp.Func):  # e.g. generate_series(...), checked above
            continue
        name, schema = table.name.lower(), table.db.lower()
        known = f"{schema}.{name}" in allowed_tables if schema else name in bare_names | cte_names
        if not known:
            raise UnsafeSQL(f"unknown table: {name}")
