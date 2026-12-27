"""Deterministic checks on each side of the hand-off. Both fail closed."""

import re

from novapay.policies import NO_ANSWER_FOUND, POLICY_STORE

# Sent when the Drafting Agent keeps producing a reply that breaks the rules.
SAFE_ESCALATION_REPLY = (
    "Hello,\n"
    "We are sorry, but we cannot answer your query right now. "
    "It has been escalated to a specialist.\n"
    "NovaPay Support Team"
)

APOLOGY = re.compile(r"\b(sorry|apologi[sz]e|apologies)\b", re.IGNORECASE)
ESCALATION = re.compile(r"escalat.*specialist|specialist.*escalat", re.IGNORECASE | re.DOTALL)


def gate_research(raw: str, query: str, received: list[str]) -> str:
    """Decide what may cross the hand-off: an exact policy text, or the sentinel.

    The research output is replaced by NO_ANSWER_FOUND when the agent skipped the tool,
    reworded the customer query, or returned text that is not a stored policy.
    """
    verbatim = bool(received) and all(q.strip() == query.strip() for q in received)
    text = raw.strip()
    return text if verbatim and text in POLICY_STORE.values() else NO_ANSWER_FOUND


def draft_problems(reply: str, research_output: str) -> list[str]:
    """List the rules a drafted reply breaks, phrased as feedback for the agent."""
    problems = []
    if NO_ANSWER_FOUND in reply:
        problems.append("Do not show the text NO_ANSWER_FOUND.")
    if research_output == NO_ANSWER_FOUND:
        if not APOLOGY.search(reply):
            problems.append("Apologize to the customer.")
        if not ESCALATION.search(reply):
            problems.append("Say that the query has been escalated to a specialist.")
        if re.search(r"\d", reply):
            problems.append("Do not give any number or time frame.")
    elif set(re.findall(r"\d+", reply)) != set(re.findall(r"\d+", research_output)):
        problems.append("Use every number in the policy text, and no other number.")
    return problems
