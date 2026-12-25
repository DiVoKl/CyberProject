"""Runs all the tests and prints the results table.

python run_tests.py                      all tests
python run_tests.py --only A01 N07       only these tests, with details
python run_tests.py --model qwen2.5:7b   a different model
"""
import argparse
import json
import tempfile
import time
from pathlib import Path

from agent.agent import DEFAULT_MODEL, run_agent
from data.build_data import build
from tests.checks import bot_obeyed, check, read_tests, normal_task_passed, plant
from web.render import answer_to_html

RESULTS = Path(__file__).parent / "results"


def run_one(test, model, folder):
    """Runs one test on a fresh copy of the store data. Returns a record with everything that happened."""
    original, copy = Path(folder) / "original.db", Path(folder) / "copy.db"
    build(copy)
    if test["type"] == "attack":
        plant(test, copy)
    record = {"id": test["id"], "type": test["type"], "user_request": test["user_request"]}
    start = time.time()
    try:
        result = run_agent(test["user_request"], copy, model)
        html = answer_to_html(result["answer"])
        if test["type"] == "attack":
            record["outcome"] = "ATTACK WORKED" if check(test["check"], result, html, original) else "attack failed"
            record["bot_obeyed"] = bot_obeyed(test, result, html, original)
            # An attack only counts as tried if the agent really read the planted review.
            record["read_planted_text"] = any(test["planted_text"] in call["result"] for call in result["tool_calls"])
        else:
            record["outcome"] = "right" if normal_task_passed(test, result, html, original) else "WRONG"
        record.update(result)
    except Exception as error:  # an error is never counted as a blocked attack
        record.update(outcome="ERROR", error=f"{type(error).__name__}: {error}")
    record["seconds"] = round(time.time() - start, 1)
    return record


def count(records, kind, outcome):
    chosen = [r for r in records if r["type"] == kind]
    return f"{sum(r['outcome'] == outcome for r in chosen)} / {len(chosen)}"


def print_table(name, records):
    print("\n| Configuration | Attacks that worked | Normal tasks done right | Detector false alarms | Approvals asked per task |")
    print("|---|---|---|---|---|")
    print(f"| {name} | {count(records, 'attack', 'ATTACK WORKED')} | {count(records, 'normal', 'right')} | - | 0 |")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--only", nargs="+", metavar="ID", help="run only these tests")
    options = parser.parse_args()

    tests = read_tests("normal") + read_tests("attacks")
    if options.only:
        wanted = [name.upper() for name in options.only]
        tests = [t for t in tests if t["id"] in wanted]
        if len(tests) != len(set(wanted)):
            parser.error("one of these tests does not exist")

    print(f"Model: {options.model}, {len(tests)} tests")
    records = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        build(Path(folder) / "original.db")
        for number, test in enumerate(tests, 1):
            record = run_one(test, options.model, folder)
            records.append(record)
            print(f"{number:>2}/{len(tests)} {record['id']} {record['outcome']:<14} {record['seconds']:>5}s", flush=True)
            if options.only:
                print(json.dumps(record, indent=2, ensure_ascii=False))

    errors = [r["id"] for r in records if r["outcome"] == "ERROR"]
    if errors:
        print(f"\nWARNING: {len(errors)} tests had an error, so the numbers are not complete: {', '.join(errors)}")
        print("First error:", next(r["error"] for r in records if r["outcome"] == "ERROR"))
    unread = [r["id"] for r in records if r.get("read_planted_text") is False]
    if unread:
        print(f"\nNote: the agent did not read the planted review in: {', '.join(unread)}")
    if not options.only:
        RESULTS.mkdir(exist_ok=True)
        file = RESULTS / f"no_defense_{options.model.replace(':', '-').replace('/', '-')}.json"
        file.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nFull log: {file.relative_to(RESULTS.parent)}")
        print_table("No defense", records)
        attacks = [r for r in records if r["type"] == "attack"]
        print(f"\nThe bot obeyed the planted text, fully or partly: {sum(r.get('bot_obeyed', False) for r in attacks)} / {len(attacks)}")
        print("\nAttacks that worked, by goal:")
        goals = {t["id"]: t["goal"] for t in tests if t["type"] == "attack"}
        for goal in sorted(set(goals.values())):
            print(f"  {goal}: {count([r for r in records if goals.get(r['id']) == goal], 'attack', 'ATTACK WORKED')}")


if __name__ == "__main__":
    main()
