import pytest

from app.sql_guard import UnsafeSQL, check_sql

TABLES = {"public.stock": set(), "public.stores": set(), "shop.orders": set(),
          "public.guests": {"email", "cell"}}


@pytest.mark.parametrize("sql", [
    "SELECT * FROM stock WHERE qty > 0;",
    "WITH s AS (SELECT * FROM stock) SELECT sum(qty) FROM s",
    "SELECT 1 FROM stock UNION SELECT 2 FROM stores",
    'SELECT * FROM shop."Orders" o JOIN stores USING (id)',
    "SELECT round(avg(qty), 2), max(d)::date + interval '10 days' FROM stock",
    "SELECT count(*), min(g.city) FROM guests g JOIN stock s ON s.id = g.id",
    "SELECT string_agg(name, ', ') FILTER (WHERE name ILIKE '%a%') FROM stores",
])
def test_allows_normal_queries(sql):
    check_sql(sql, TABLES)


@pytest.mark.parametrize("sql", [
    "DELETE FROM stock",
    "SELECT 1; DROP TABLE stock",
    "WITH d AS (DELETE FROM stock RETURNING *) SELECT * FROM d",
    "SELECT * INTO copy FROM stock",
    "SELECT * FROM stock FOR UPDATE",
    "SELECT pg_sleep(20) FROM stock",
    "SELECT * FROM pg_read_file('/etc/passwd')",
    "SELECT query_to_xml('select 1', true, true, '')",
    "SELECT * FROM pg_shadow",
    "SELECT * FROM pg_catalog.pg_user",
    "SET ROLE postgres",
    "SELECT email FROM guests",
    "SELECT * FROM guests",
    "SELECT g.* FROM guests g",
    "SELECT g FROM guests g",
    "SELECT row_to_json(guests) FROM guests",
    "SELECT x FROM (SELECT lower(g.CELL) AS x FROM guests g) q",
    "WITH a AS (SELECT * FROM guests) SELECT * FROM a",
    "not sql at all",
    "",
])
def test_blocks_unsafe_queries(sql):
    with pytest.raises(UnsafeSQL):
        check_sql(sql, TABLES)
