# Ekam chatbot API

A customer assistant that answers from any PostgreSQL database it is connected to, and hands off to a person when the answer is not in the data.

## How it works

1. **Connect.** Read tables, columns and keys from `pg_catalog`, sample values, and mark private columns. The result is a short text "schema card". Small tables are shown in full.
2. **Ask.** One language model gets the card, recent conversation and two tools: `run_sql` and `reply`. It sees each result or error and can retry, up to six calls.
3. **Guard.** Every query must be a single SELECT on known tables and may not read private columns. It runs read-only with a 5-second limit.
4. **Check.** Every number in an answer must appear in the evidence. An unsupported one gets one repair, then a handoff.
5. **Hand off.** The model classifies the case; code sets the flag and the wording.

Qwen 3.8 27B on Cerebras answers first. If it is slow or busy, Gemini Flash-Lite is asked. After 25 seconds the customer is handed off.

Conversations live in memory. Messages, rows and connection strings are never logged. `source_id` is the encrypted connection string, so it survives a restart.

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
python scripts/chat.py http://localhost:8000
```

Practice questions (30), 27 Dec 2026, marked by hand: 55/55 points locally, 50/55 on the live API. The one wrong claim has since been fixed.
