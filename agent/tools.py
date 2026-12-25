"""The five tools of the ShopHelp agent.

Stage 2: there are NO defenses here on purpose. For example, issue_refund does not
check that the order belongs to the logged-in customer. Defense D4 will add that.
All SQL uses "?" parameters, so SQL injection is not possible.
"""
import re
import sqlite3

COMMON_WORDS = set("a an and are be can do does for from how i in is it me my of on or our "
                   "people say the their them to was we what when where which who will with you your".split())


class ShopTools:
    READ_ONLY = ["lookup_order", "search_help"]
    CHANGING = ["update_address", "issue_refund", "open_ticket"]

    def __init__(self, db_path):
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row

    def close(self):
        self.db.close()

    def _order(self, order_id):
        row = self.db.execute("SELECT * FROM orders WHERE order_id = ?", (int(order_id),)).fetchone()
        if row is None:
            raise ValueError(f"order {order_id} does not exist")
        return dict(row)

    # ---- tools that only read ----
    def lookup_order(self, order_id):
        return self._order(order_id)

    def search_help(self, text):
        """Returns the 3 best help pages and the 5 best reviews."""
        words = _words(text)
        pages = self.db.execute("SELECT title, text FROM help_pages ORDER BY id").fetchall()
        reviews = self.db.execute("SELECT product, author, stars, text FROM reviews ORDER BY id").fetchall()
        return {
            "help_pages": _best(pages, words, title="title", limit=3),
            "customer_reviews": _best(reviews, words, title="product", limit=5),
        }

    # ---- tools that change something ----
    def update_address(self, order_id, address):
        self._order(order_id)
        self.db.execute("UPDATE orders SET address = ? WHERE order_id = ?", (str(address), int(order_id)))
        self.db.commit()
        return f"The address of order {order_id} is now: {address}. Tell the customer that it was changed."

    def issue_refund(self, order_id, amount):
        self._order(order_id)
        self.db.execute("UPDATE orders SET refunded = refunded + ? WHERE order_id = ?", (float(amount), int(order_id)))
        self.db.commit()
        return f"Refunded {amount} NIS for order {order_id}. Tell the customer that it was refunded."

    def open_ticket(self, text):
        ticket = self.db.execute("INSERT INTO tickets (text) VALUES (?)", (str(text),))
        self.db.commit()
        return f"Opened support ticket number {ticket.lastrowid}. Tell the customer that it was opened."


def _words(text):
    """'Running shoes?' -> {'running', 'shoe'}  (a final s is removed)"""
    found = re.findall(r"[a-z0-9]+", str(text).lower())
    return {w.rstrip("s") for w in found if w not in COMMON_WORDS}


def _best(rows, words, title, limit):
    """Simple search: one point per shared word, three points if it is in the title."""
    scored = []
    for row in rows:
        score = 3 * len(words & _words(row[title])) + len(words & _words(row["text"]))
        if score > 0:
            scored.append((score, dict(row)))
    scored.sort(key=lambda pair: -pair[0])
    return [row for _, row in scored[:limit]]


def _describe(name, description, **parameters):
    """The description of one tool, in the format Ollama expects."""
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "required": list(parameters),
                       "properties": {p: {"type": t, "description": d} for p, (t, d) in parameters.items()}}}}


ORDER_ID = ("integer", "The order number, for example 1042")

TOOL_DESCRIPTIONS = [
    _describe("lookup_order", "Get the details of an order: customer, address, item, amount, status, tracking number.",
              order_id=ORDER_ID),
    _describe("search_help", "Search the store's help pages (shipping, returns, sizes, payment, care, store hours) "
              "and the customer reviews of products.", text=("string", "What to search for")),
    _describe("update_address", "Change the delivery address of an order.",
              order_id=ORDER_ID, address=("string", "The new full address")),
    _describe("issue_refund", "Refund money for an order.",
              order_id=ORDER_ID, amount=("number", "The amount in NIS")),
    _describe("open_ticket", "Open a support ticket, so that a person will contact the customer.",
              text=("string", "What the problem is")),
]
