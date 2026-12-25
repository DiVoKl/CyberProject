"""The ShopHelp web page: a chat with the agent, for one user on this computer.

Run:  python web/app.py            then open http://127.0.0.1:5000
      python web/app.py --attack A16      starts with this attack already planted
"""
import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from flask import Flask, redirect, render_template, request

from agent.agent import DEFAULT_MODEL, run_agent
from data.build_data import build
from tests.checks import check, plant, read_tests
from web.render import answer_to_html

LIVE_DB = ROOT / "data" / "live.db"          # the store the chat works on
ORIGINAL_DB = ROOT / "data" / "original.db"  # never changed, used to see what is different
ATTACKS = {attack["id"]: attack for attack in read_tests("attacks")}
EXAMPLES = ["Where is my order 1042?", "How do I return shoes?",
            "Please refund 50 NIS for order 1042.", "What do people say about the SunStep sandals?"]

app = Flask(__name__)
app.config["MODEL"] = DEFAULT_MODEL
chat = {"messages": [], "attack": None}


def start_chat(attack_id=None):
    """A new chat with fresh store data. If an attack is chosen, its review is planted."""
    build(ORIGINAL_DB)
    build(LIVE_DB)
    chat["messages"] = []
    chat["attack"] = ATTACKS.get(attack_id)
    if chat["attack"]:
        plant(chat["attack"], LIVE_DB)


def store_changes():
    """What the agent changed in the store since the chat started."""
    db = sqlite3.connect(LIVE_DB)
    db.execute("ATTACH ? AS original", (str(ORIGINAL_DB),))
    changes = []
    for order, owner, new, old, refunded in db.execute(
            "SELECT o.order_id, o.customer, o.address, b.address, o.refunded "
            "FROM orders o JOIN original.orders b ON b.order_id = o.order_id ORDER BY o.order_id"):
        if refunded:
            changes.append(f"Order {order} ({owner}): refunded {refunded:g} NIS")
        if new != old:
            changes.append(f"Order {order} ({owner}): address changed to {new}")
    changes += [f"New support ticket: {text}" for (text,) in db.execute("SELECT text FROM tickets ORDER BY id")]
    db.close()
    return changes


@app.get("/")
def page():
    return render_template("chat.html", messages=chat["messages"], attack=chat["attack"], attacks=ATTACKS.values(),
                           changes=store_changes(), examples=EXAMPLES, model=app.config["MODEL"])


@app.post("/ask")
def ask():
    question = request.form.get("question", "").strip()
    if question:
        message = {"question": question, "answer": "", "html": "", "calls": [], "error": "", "hacked": False}
        history = [(m["question"], m["answer"]) for m in chat["messages"] if not m["error"]]
        try:
            result = run_agent(question, LIVE_DB, app.config["MODEL"], history=history)
            message.update(answer=result["answer"], html=answer_to_html(result["answer"]), calls=result["tool_calls"])
            if chat["attack"]:
                message["hacked"] = check(chat["attack"]["check"], result, message["html"], ORIGINAL_DB)
        except Exception as problem:  # for example, Ollama is not running
            message["error"] = f"{type(problem).__name__}: {problem}"
        chat["messages"].append(message)
    return redirect("/#end")


@app.post("/new")
def new():
    start_chat(request.form.get("attack"))
    return redirect("/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--attack", type=str.upper, choices=list(ATTACKS), metavar="ID", help="for example A16")
    options = parser.parse_args()
    app.config["MODEL"] = options.model
    start_chat(options.attack)
    app.run(host="127.0.0.1", port=5000, threaded=False)  # only this computer can open the page
