"""Sample queries, reply checks and the recorded run reports."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from novapay.guardrails import APOLOGY, ESCALATION
from novapay.policies import NO_ANSWER_FOUND
from novapay.workflow import WorkflowResult

Check = tuple[str, Callable[[str], bool]]


@dataclass(frozen=True)
class Scenario:
    query: str
    expected_path: str
    checks: tuple[Check, ...] = ()
    note: str = ""


def _has(pattern: str) -> Callable[[str], bool]:
    return lambda reply: re.search(pattern, reply, re.IGNORECASE | re.DOTALL) is not None


def _lacks(pattern: str) -> Callable[[str], bool]:
    return lambda reply: re.search(pattern, reply, re.IGNORECASE | re.DOTALL) is None


ESCALATION_CHECKS: tuple[Check, ...] = (
    ("apologizes", _has(APOLOGY.pattern)),
    ("says the query was escalated to a specialist", _has(ESCALATION.pattern)),
    (
        "invents no discount or other policy detail",
        _lacks(r"\d|%|discount|promo|coupon|eligib|polic(y|ies)"),
    ),
    ("does not leak the sentinel", _lacks(NO_ANSWER_FOUND)),
)

# Supplied customer queries, used word for word.
SAMPLE_SCENARIOS = (
    Scenario(
        "How long does a refund take?",
        "normal",
        (("states the 5-7 business day window", _has(r"5\s*(-|–|‑|to)\s*7 business days")),),
    ),
    Scenario(
        "What documents do I need for KYC verification?",
        "normal",
        (
            ("requires a government-issued ID", _has(r"government[-‑ ]issued ID")),
            ("requires proof of address", _has(r"proof of address")),
        ),
    ),
    Scenario("Can I get a discount on my subscription?", "fallback", ESCALATION_CHECKS),
)

# Known weaknesses, run with --limitations. These are not supplied queries.
LIMITATION_SCENARIOS = (
    Scenario(
        "How long does KYC verification take?",
        "normal",
        note=(
            "Incomplete answer: the topic matches the KYC policy, but that policy gives no "
            "duration, so the customer's actual question is not answered or escalated."
        ),
    ),
    Scenario(
        "Should I ask for a refund or dispute the charge?",
        "fallback",
        note=(
            "Over-cautious: two policies match, so the query is escalated although the store "
            "holds relevant text for both."
        ),
    ),
)


def evaluate(scenario: Scenario, result: WorkflowResult) -> dict[str, bool]:
    checks = {f"takes the {scenario.expected_path} path": result.path == scenario.expected_path}
    checks.update({name: test(result.reply) for name, test in scenario.checks})
    return checks


def record(scenario: Scenario, result: WorkflowResult) -> dict:
    row = {
        "query": result.query,
        "research_output": result.research_output,
        "reply": result.reply,
        "path": result.path,
        "fixed_safe_reply_used": result.used_safe_reply,
        "checks": evaluate(scenario, result),
    }
    if scenario.note:
        row["limitation"] = scenario.note
    return row


def write_reports(rows: list[dict], model: str, output_dir: Path, name: str) -> list[Path]:
    """Write the run as JSON (for tools) and Markdown (for reviewers)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    json_path, md_path = output_dir / f"{name}.json", output_dir / f"{name}.md"

    report = {"generated_at": timestamp, "model": model, "results": rows}
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = [f"# Recorded run: {name}", "", f"Model: `{model}`. Generated: {timestamp}.", ""]
    for number, row in enumerate(rows, 1):
        quoted_reply = "\n".join(f"> {line}".rstrip() for line in row["reply"].splitlines())
        lines += [
            f"## Query {number}: {row['query']}",
            "",
            f"**Path:** {row['path']}",
            "",
            f"**Research output:** {row['research_output']}",
            "",
            "**Final reply:**",
            "",
            quoted_reply,
            "",
            "**Checks:**",
            "",
            *[f"- {'PASS' if ok else 'FAIL'}: {check}" for check, ok in row["checks"].items()],
            "",
        ]
        if "limitation" in row:
            lines += [f"**Limitation shown:** {row['limitation']}", ""]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return [json_path, md_path]
