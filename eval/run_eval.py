"""Send example conversations to the running API and score the replies.

Run:    python eval/run_eval.py run <base_url> <db_url> <examples.json> <output.csv> [parallel]
Score:  python eval/run_eval.py score <output.csv>

"run" fills in the obvious verdicts. Read the rows marked "review", replace that word with
correct, wrong or made_up, save the file, then run "score".
"""
import csv
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

POINTS = {"correct": 2, "correct_handoff": 1, "wrong": 0, "made_up": -3}


def post(url: str, body: dict) -> dict:
    request = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=65) as response:
        return json.load(response)


def numbers(text: str) -> set[float]:
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def first_verdict(case: dict, reply: dict) -> str:
    if case["handoff"]:
        return "correct_handoff" if reply["handoff"] else "review"
    return "wrong" if reply["handoff"] else "review"


def run(base_url: str, db_url: str, examples: str, output: str, parallel: str = "1") -> None:
    with open(examples, encoding="utf-8") as file:
        cases = json.load(file)
    source_id = post(f"{base_url}/connect", {"db_url": db_url})["source_id"]
    run_id = str(int(time.time()))  # fresh sessions on every run
    sessions: dict[str, list[dict]] = {}
    for case in cases:
        sessions.setdefault(case["session_id"], []).append(case)

    lock = Lock()

    def run_session(turns: list[dict]) -> None:
        for case in turns:  # the turns of one conversation stay in order
            started = time.monotonic()
            reply = post(f"{base_url}/chat", {
                "source_id": source_id, "session_id": f"{run_id}-{case['session_id']}",
                "message": case["message"]})
            seconds = round(time.monotonic() - started, 1)
            missing = sorted(numbers(case["expected_answer"]) - numbers(reply["answer"]))
            verdict = first_verdict(case, reply)
            with lock:
                writer.writerow([case["no"], case["message"], case["expected_answer"],
                                 reply["answer"], reply["handoff"], seconds, missing, verdict])
                file.flush()  # a stopped run keeps every answer so far
                print(case["no"], seconds, "s", verdict, "|", reply["answer"][:90])

    Path(output).parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["no", "message", "expected", "answer", "handoff", "seconds",
                         "numbers_missing", "verdict"])
        with ThreadPoolExecutor(int(parallel)) as pool:
            list(pool.map(run_session, sessions.values()))  # list() raises any error here


def score(path: str) -> None:
    with open(path, encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    unread = [row["no"] for row in rows if row["verdict"] not in POINTS]
    if unread:
        sys.exit(f"Still to review: {', '.join(unread)}")
    counts = {verdict: sum(row["verdict"] == verdict for row in rows) for verdict in POINTS}
    total = sum(POINTS[row["verdict"]] for row in rows)
    maximum = sum(1 if row["expected"].startswith("(hand off") else 2 for row in rows)
    times = [float(row["seconds"]) for row in rows]
    print(f"cases {len(rows)}  {counts}")
    print(f"score {total} / {maximum} = {100 * total / maximum:.1f}%")
    print(f"time average {sum(times) / len(times):.1f}s, slowest {max(times):.1f}s")


if __name__ == "__main__":
    {"run": run, "score": score}[sys.argv[1]](*sys.argv[2:])
