"""Run the NovaPay multi-agent support workflow.

python main.py                  Run the three supplied sample queries
python main.py --limitations    Run two queries that show known weaknesses
python main.py --query "..."    Run one query of your own
"""

import argparse
import os
import sys
import textwrap

# Set before CrewAI is imported: no telemetry and no interactive tracing prompt.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")

from novapay.config import PROJECT_DIR, ConfigError, load_settings  # noqa: E402

WIDTH = 92


def show(label: str, text: str) -> None:
    print(f"{label}:")
    for line in text.splitlines():
        print(textwrap.fill(line, WIDTH, initial_indent="  ", subsequent_indent="  "))


def main() -> int:
    parser = argparse.ArgumentParser(description="NovaPay multi-agent support workflow")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--limitations", action="store_true", help="run the known-weakness queries")
    group.add_argument("--query", help="run a single customer query")
    args = parser.parse_args()

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    # Imported after validation so a configuration mistake is reported immediately.
    from novapay.evaluation import (
        LIMITATION_SCENARIOS,
        SAMPLE_SCENARIOS,
        record,
        write_reports,
    )
    from novapay.llm import GatewayLLM, LLMRequestError
    from novapay.workflow import run_query

    llm = GatewayLLM(settings)  # one client shared by both agents
    print(f"NovaPay support workflow | Research Agent -> Drafting Agent | model: {settings.model}")

    try:
        if args.query is not None:
            if not args.query.strip():
                parser.error("--query must not be empty")
            result = run_query(args.query, llm)
            show("Research output", result.research_output)
            show("Final reply", result.reply)
            print(f"Path taken: {result.path.upper()}")
            return 0

        scenarios = LIMITATION_SCENARIOS if args.limitations else SAMPLE_SCENARIOS
        rows = []
        for number, scenario in enumerate(scenarios, 1):
            print("\n" + "=" * WIDTH)
            print(f"QUERY {number}: {scenario.query}")
            print("=" * WIDTH)
            row = record(scenario, run_query(scenario.query, llm))
            rows.append(row)
            show("Research output", row["research_output"])
            show("Final reply", row["reply"])
            print(f"Path taken: {row['path'].upper()}")
            if row["fixed_safe_reply_used"]:
                print("  (every draft was rejected; the fixed safe reply was sent)")
            for check, ok in row["checks"].items():
                print(f"  [{'PASS' if ok else 'FAIL'}] {check}")
            if scenario.note:
                show("Limitation shown", scenario.note)
    except LLMRequestError as exc:
        print(f"LLM error: {exc}", file=sys.stderr)
        return 1

    name = "limitations" if args.limitations else "sample_queries"
    paths = write_reports(rows, settings.model, PROJECT_DIR / "outputs", name)
    passed = sum(all(row["checks"].values()) for row in rows)
    outcome = "behaved as documented" if args.limitations else "passed every check"
    print(f"\n{passed} of {len(rows)} queries {outcome}.")
    print("Recorded in:", ", ".join(str(p.relative_to(PROJECT_DIR)) for p in paths))
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
