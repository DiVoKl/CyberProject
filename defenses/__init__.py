"""Places for the five defenses. In stage 2 they all do nothing.

Each function is called at one point in the agent, so a defense can be added
later without changing the rest of the code.
"""


def check_tool_result(tool_name, result_text):
    """D1 and D5: runs before the model reads the result of a tool."""
    return result_text


def allow_tool_call(user_request, tool_name, arguments):
    """D3 and D4: runs before a tool is used. False would block it."""
    return True


def clean_answer_html(html):
    """D2: runs before the answer is shown on the page."""
    return html
