"""Send example conversations to the running API and score the replies.

Run:    python eval/run_eval.py run <base_url> <db_url> <examples.json> <output.csv>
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


def run(base_url: str, db_url: str, examples: str, output: str) -> None:
    with open(examples, encoding="utf-8") as file:
        cases = json.load(file)
    source_id = post(f"{base_url}/connect", {"db_url": db_url})["source_id"]
    run_id = str(int(time.time()))  # fresh sessions on every run
    with open(output, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["no", "message", "expected", "answer", "handoff", "seconds",
                         "numbers_missing", "verdict"])
        for case in cases:
            started = time.monotonic()
            reply = post(f"{base_url}/chat", {
                "source_id": source_id, "session_id": f"{run_id}-{case['session_id']}",
                "message": case["message"]})
            seconds = round(time.monotonic() - started, 1)
            missing = sorted(numbers(case["expected_answer"]) - numbers(reply["answer"]))
            writer.writerow([case["no"], case["message"], case["expected_answer"], reply["answer"],
                             reply["handoff"], seconds, missing, first_verdict(case, reply)])
            print(case["no"], seconds, "s", first_verdict(case, reply), "|", reply["answer"][:90])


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
