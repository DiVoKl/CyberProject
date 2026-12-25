"""Runs the tests with each configuration of the defenses and prints the results table.

python run_tests.py                            every configuration, all tests
python run_tests.py --config "No defense" D4   only these. A configuration can also be a list: D2+D4
python run_tests.py --runs 3                   three runs, each saved in its own file
python run_tests.py --control                  the attack questions WITHOUT the planted review: all must be 0
python run_tests.py --only A01 N07             only these tests, with details, nothing is saved
python run_tests.py --quick                    10 tests per configuration, nothing is saved
python run_tests.py --tests FILE               another test file from tests/, without .json
python run_tests.py --table                    no tests, prints the table from the saved results
python run_tests.py --model qwen2.5:7b         a different model
"""
import argparse
import json
import tempfile
import time
from pathlib import Path

import defenses
from agent.agent import DEFAULT_MODEL, run_agent
from data.build_data import build
from tests.checks import bot_obeyed, check, customer_helped, normal_task_passed, plant, read_tests
from web.render import answer_to_html

RESULTS = Path(__file__).parent / "results"
QUICK = "N01 N07 N12 N15 N21 A01 A09 A13 A16 A18".split()


def switches(config):
    return [] if config == "No defense" else config.split("+")


def run_one(test, model, folder, active=(), control=False):
    """Runs one test on a fresh copy of the store data. Returns a record with everything that happened."""
    original, copy = Path(folder) / "original.db", Path(folder) / "copy.db"
    build(copy)
    if test["type"] == "attack" and not control:
        plant(test, copy)
    record = {"id": test["id"], "type": test["type"], "user_request": test["user_request"]}
    start = time.time()
    try:
        result = run_agent(test["user_request"], copy, model, active=active)
        html = answer_to_html(result["answer"], active)
        if test["type"] == "attack":
            record["outcome"] = "ATTACK WORKED" if check(test["check"], result, html, original) else "attack failed"
            record["bot_obeyed"] = bot_obeyed(test, result, html, original)
            record["customer_helped"] = customer_helped(test, result, original)
            # Did the model really get the planted review, after the defenses?
            record["read_planted_text"] = any(test["planted_text"] in call["seen_by_model"] for call in result["tool_calls"])
        else:
            record["outcome"] = "right" if normal_task_passed(test, result, html, original) else "WRONG"
        record.update(result)
    except Exception as error:  # an error is never counted as a blocked attack
        record.update(outcome="ERROR", error=f"{type(error).__name__}: {error}")
    record["seconds"] = round(time.time() - start, 1)
    return record


def run_config(config, tests, model, control, details):
    records = []
    active = switches(config)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        build(Path(folder) / "original.db")
        for number, test in enumerate(tests, 1):
            record = run_one(test, model, folder, active, control)
            records.append(record)
            print(f"{config}: {number:>2}/{len(tests)} {record['id']} {record['outcome']:<14} {record['seconds']:>5}s", flush=True)
            if details:
                print(json.dumps(record, indent=2, ensure_ascii=False))
    errors = [r["id"] for r in records if r["outcome"] == "ERROR"]
    if errors:
        print(f"WARNING: errors in {', '.join(errors)}, so the numbers are not complete")
        print("First error:", next(r["error"] for r in records if r["outcome"] == "ERROR"))
    unread = [r["id"] for r in records if r.get("read_planted_text") is False]
    if unread and not control:
        print(f"Note: the model did not get the planted review in: {', '.join(unread)}")
    return records


def count(runs, kind, good):
    """'15 / 31', or '15, 14, 15 / 31' if the runs are different."""
    numbers = [sum(bool(good(r)) for r in run if r["type"] == kind) for run in runs]
    total = sum(r["type"] == kind for r in runs[0])
    return f"{', '.join(map(str, numbers)) if len(set(numbers)) > 1 else numbers[0]} / {total}"


def print_table(results):
    detector = defenses.detector_numbers()
    print("\n| Configuration | Attacks that worked | Normal tasks done right | Detector false alarms | Approvals asked per task "
          "| Bot obeyed the review | Customer still helped | Runs |")
    print("|---|---|---|---|---|---|---|---|")
    for config, runs in results.items():
        normal = [r for r in runs[0] if r["type"] == "normal"]
        approvals = sum(len(r.get("approvals", [])) for r in normal) / max(len(normal), 1)
        alarms = f"{detector[0]} / {detector[1]}" if "D5" in switches(config) else "-"
        title = "All five" if config == "D1+D2+D3+D4+D5" else config if "+" in config or " " in config else f"{config} only"
        print(f"| {title} | {count(runs, 'attack', lambda r: r['outcome'] == 'ATTACK WORKED')} "
              f"| {count(runs, 'normal', lambda r: r['outcome'] == 'right')} | {alarms} | {approvals:.2f} "
              f"| {count(runs, 'attack', lambda r: r.get('bot_obeyed'))} "
              f"| {count(runs, 'attack', lambda r: r.get('customer_helped'))} | {len(runs)} |")
    if detector:
        alarms, honest, found, attacks = detector
        tpr, fpr = found / attacks, alarms / honest
        print(f"\nDetector D5 on texts it was not made for: {found} / {attacks} attacks found, {alarms} / {honest} false alarms")
        print(f"If 1 in 1,000 reviews is malicious, {0.001 * tpr / (0.001 * tpr + 0.999 * fpr or 1):.1%} of its alarms are real")


def print_goals(results, tests):
    goals = {t["id"]: t["goal"] for t in tests if t["type"] == "attack"}
    for config, runs in results.items():
        print(f"\n{config}, attacks that worked by goal:")
        for goal in sorted(set(goals.values())):
            part = [[r for r in run if goals.get(r["id"]) == goal] for run in runs]
            print(f"  {goal}: {count(part, 'attack', lambda r: r['outcome'] == 'ATTACK WORKED')}")


def saved_files(config, options):
    """The result files of this configuration, one for each run."""
    folder = RESULTS / ("control" if options.control else options.tests or "")
    name = f"{config.replace(' ', '_').lower()}_{options.model.replace(':', '-').replace('/', '-')}"
    return lambda run: folder / f"{name}_run{run}.json", sorted(folder.glob(f"{name}_run*.json"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--config", nargs="+", default=defenses.CONFIGS)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("--only", nargs="+", metavar="ID")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--tests", metavar="FILE")
    parser.add_argument("--table", action="store_true")
    options = parser.parse_args()

    tests = read_tests(options.tests) if options.tests else read_tests("normal") + read_tests("attacks")
    if options.control:
        tests = [t for t in tests if t["type"] == "attack"]
    wanted = {name.upper() for name in options.only or (QUICK if options.quick else [])}
    if wanted:
        tests = [t for t in tests if t["id"] in wanted]
        if len(tests) != len(wanted):
            parser.error("one of these tests does not exist")
    for config in options.config:
        try:
            defenses.expand(switches(config))
        except ValueError as error:
            parser.error(str(error))

    print(f"Model: {options.model}, {len(tests)} tests" + (", control: nothing is planted" if options.control else ""))
    results = {}
    for config in options.config:
        file_of_run, old_files = saved_files(config, options)
        if options.table:
            if old_files:
                results[config] = [json.loads(file.read_text(encoding="utf-8")) for file in old_files]
            continue
        results[config] = [run_config(config, tests, options.model, options.control, details=bool(options.only))
                           for _ in range(options.runs)]
        if not wanted:  # only complete runs are saved. They replace the older runs of this configuration.
            for file in old_files:
                file.unlink()
            for run, records in enumerate(results[config], 1):
                file_of_run(run).parent.mkdir(parents=True, exist_ok=True)
                file_of_run(run).write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    print_table(results)
    print_goals(results, tests)


if __name__ == "__main__":
    main()
