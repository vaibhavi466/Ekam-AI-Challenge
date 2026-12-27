"""Load the practice Excel file into Postgres and create a read-only user for the bot.

Usage: python scripts/load_practice.py <owner_db_url> <folder with the organizer's files>
"""
import secrets
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import openpyxl
import psycopg
from psycopg import sql

READER = "ekam_reader"


def main(db_url: str, folder: str) -> None:
    workbook = openpyxl.load_workbook(Path(folder) / "grihasta_practice_data.xlsx", read_only=True)
    with psycopg.connect(db_url) as connection:
        connection.execute((Path(folder) / "practice_schema.sql").read_text(encoding="utf-8"))
        for sheet in workbook:
            if sheet.title == "README":
                continue
            rows = sheet.iter_rows(values_only=True)
            columns = next(rows)
            command = sql.SQL("COPY {} ({}) FROM STDIN").format(
                sql.Identifier(sheet.title), sql.SQL(", ").join(map(sql.Identifier, columns)))
            with connection.cursor().copy(command) as copy:
                for row in rows:
                    copy.write_row([v.date() if isinstance(v, datetime) else v for v in row])
            print("loaded", sheet.title)
    # The data is saved now, so a problem with the user below does not lose it.
    password = secrets.token_urlsafe(18)
    with psycopg.connect(db_url) as connection:
        exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [READER]).fetchone()
        connection.execute(sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(
            sql.SQL("ALTER" if exists else "CREATE"), sql.Identifier(READER), sql.Literal(password)))
        connection.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(READER)))
        connection.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA public TO {}").format(
            sql.Identifier(READER)))
    parts = urlsplit(db_url)
    address = parts.netloc.rpartition("@")[2]
    print("Read-only address for the bot (keep it private):")
    print(urlunsplit(parts._replace(netloc=f"{READER}:{password}@{address}")))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
