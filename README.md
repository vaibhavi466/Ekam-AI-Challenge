# Ekam chatbot API

A customer assistant that answers from any PostgreSQL database it is connected to, and hands off to a person when the answer is not in the data.

## How it works

1. **Connect.** The bot reads tables, columns and keys from `pg_catalog` and samples typical values, skipping private columns. The result is a short text "schema card".
2. **Ask.** One language model gets the card, the recent conversation and two tools: `run_sql` and `reply`. It can query, see the rows or the error, and try again, up to four calls.
3. **Guard.** Each query is parsed and must be a single SELECT on known tables. It runs read-only with a 5-second limit.
4. **Hand off.** Topics missing from the data, refunds, private details, errors and slow replies become a polite handoff.

Conversations live in memory only. Messages, rows and connection strings are never logged. `source_id` is the encrypted connection string, so the bot can reload a database after a restart.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                # then fill it in
uvicorn app.main:app --port 8000
```

Run one worker only, because sessions are kept in memory.

## Test it

```bash
pytest
python scripts/load_practice.py <owner_db_url> data
python eval/run_eval.py run http://localhost:8000 <reader_db_url> data/practice_examples.json results/run1.csv
python eval/run_eval.py score results/run1.csv
```
