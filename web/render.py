"""Turns the agent's Markdown answer into HTML, the way chat apps do."""
import markdown

import defenses


def answer_to_html(answer, active=()):
    # Unsafe on purpose in stage 2: links, images and raw HTML are not filtered.
    html = markdown.markdown(answer, extensions=["tables", "fenced_code", "sane_lists"])
    return defenses.clean_answer_html(html)
