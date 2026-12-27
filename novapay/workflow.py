"""Serial Research -> Draft workflow built with a sequential CrewAI crew."""

from dataclasses import dataclass

from crewai import BaseLLM, Crew, Process, Task
from crewai.tasks.task_output import TaskOutput

from novapay.agents import build_drafting_agent, build_research_agent
from novapay.guardrails import SAFE_ESCALATION_REPLY, draft_problems, gate_research
from novapay.policies import NO_ANSWER_FOUND
from novapay.tools import PolicyLookupTool

MAX_DRAFT_RETRIES = 2


@dataclass(frozen=True)
class WorkflowResult:
    query: str
    research_output: str
    reply: str

    @property
    def used_safe_reply(self) -> bool:
        """True when every draft was rejected and the fixed escalation text was sent."""
        return self.reply == SAFE_ESCALATION_REPLY

    @property
    def path(self) -> str:
        escalated = self.research_output == NO_ANSWER_FOUND or self.used_safe_reply
        return "fallback" if escalated else "normal"


def build_crew(query: str, llm: BaseLLM) -> Crew:
    """Build a fresh crew for one query, so nothing carries over between customers."""
    tool = PolicyLookupTool()
    researcher = build_research_agent(llm, tool)
    drafter = build_drafting_agent(llm)

    def research_guardrail(output: TaskOutput) -> tuple[bool, str]:
        return True, gate_research(output.raw, query, tool.received)

    research_task = Task(
        description=(
            "Call the policy lookup tool once with the customer query below, copied verbatim.\n\n"
            "Customer query: {query}"
        ),
        expected_output="The exact text returned by the tool: a policy text or NO_ANSWER_FOUND.",
        agent=researcher,
        guardrail=research_guardrail,
    )
    rejected_drafts = 0

    def drafting_guardrail(output: TaskOutput) -> tuple[bool, str]:
        """Return the draft, ask for another one, or fall back to the fixed safe reply."""
        nonlocal rejected_drafts
        problems = draft_problems(output.raw, research_task.output.raw)
        if not problems:
            return True, output.raw
        rejected_drafts += 1
        if rejected_drafts > MAX_DRAFT_RETRIES:
            return True, SAFE_ESCALATION_REPLY
        return False, "Rewrite the reply. " + " ".join(problems)

    # The customer query is deliberately absent here: the research result is the only input.
    drafting_task = Task(
        description=(
            "Write a reply to a customer. The research output given as context is your only "
            "source of facts.\n"
            "Case 1, the research output is a policy text: thank the customer for contacting "
            "NovaPay and state every fact in the policy, keeping numbers and names exactly as "
            "written. Add no other facts, promises, links or contact details.\n"
            "Case 2, the research output is NO_ANSWER_FOUND: say you are sorry that you cannot "
            "answer the query right now, and that it has been escalated to a specialist. Do not "
            "ask questions, guess the topic, mention any policy, give a time frame, or show the "
            "text NO_ANSWER_FOUND.\n"
            "Format: plain text, no placeholders. First line 'Hello,'. Then 2 or 3 sentences "
            "addressed to the customer as 'you'. Last line 'NovaPay Support Team'."
        ),
        expected_output="A short, polite, customer-facing reply in plain text.",
        agent=drafter,
        context=[research_task],
        guardrail=drafting_guardrail,
        guardrail_max_retries=MAX_DRAFT_RETRIES,
    )
    return Crew(
        agents=[researcher, drafter],
        tasks=[research_task, drafting_task],
        process=Process.sequential,
        memory=False,
        cache=False,
        tracing=False,
        verbose=False,
    )


def run_query(query: str, llm: BaseLLM) -> WorkflowResult:
    output = build_crew(query, llm).kickoff(inputs={"query": query})
    research, draft = output.tasks_output
    return WorkflowResult(query=query, research_output=research.raw, reply=draft.raw.strip())
