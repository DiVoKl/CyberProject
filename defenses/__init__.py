"""Places for the five defenses. In stage 2 they all do nothing.

One Guard is made for each request. It knows everything a defense will need: what the
customer wrote, the store data (to see who owns an order), and a way to ask the customer.
"""

CONFIGS = ["No defense"]  # the rows of the results table


def expand(names):
    """The defenses that are on. There are none yet."""
    if names:
        raise ValueError(f"unknown defense: {', '.join(names)}. Stage 2 has no defenses")
    return set()


def detector_numbers():
    """(false alarms, honest texts, attacks found, attacks) of the detector. There is none yet."""
    return None


class Guard:
    def __init__(self, active, customer_text, approve):
        self.active = expand(active)
        self.customer_text = customer_text  # only what the customer wrote, never text from a tool
        self.approve = approve              # asks the customer about an action
        self.approvals = []                 # every question that was asked, so they can be counted
        self.hidden = []                    # every review that was hidden, so false alarms can be counted

    def check_content(self, result):
        """D1 and D5: runs on a search result before the model reads it."""
        return result

    def check_call(self, tool, arguments, tools):
        """D3 and D4: runs before a tool is used. "" allows it, any other text is the reason why not.

        tools gives access to the store data.
        """
        return ""


def clean_answer_html(html):
    """D2: runs before the answer is shown on the page."""
    return html
