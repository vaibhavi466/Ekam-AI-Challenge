"""Load the practice Excel file into Postgres and create a read-only user for the bot.

Usage: python scripts/load_practice.py <owner_db_url> <folder with the organizer's files>
"""
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
import psycopg
from psycopg import sql

READER = "ekam_reader"


def main(db_url: str, folder: str) -> None:
    workbook = openpyxl.load_workbook(Path(folder) / "grihasta_practice_data.xlsx", read_only=True)
    with psycopg.connect(db_url) as connection:
        connection.execute((Path(folder) / "practice_schema.sql").read_text())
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
        password = input(f"Choose a password for the read-only user {READER}: ")
        connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
            sql.Identifier(READER), sql.Literal(password)))
        connection.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(READER)))
        connection.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA public TO {}").format(
            sql.Identifier(READER)))
    print("done: point the bot at the same address, but with user", READER)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
