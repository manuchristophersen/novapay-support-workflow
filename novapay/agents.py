"""The two agents. Responsibilities are split by what each one can reach."""

from crewai import Agent, BaseLLM

from novapay.tools import PolicyLookupTool


def build_research_agent(llm: BaseLLM, tool: PolicyLookupTool) -> Agent:
    """Finds the policy. Has the lookup tool and never talks to the customer."""
    return Agent(
        role="NovaPay Policy Research Agent",
        goal=(
            "Find the NovaPay policy that answers a customer query by using the policy lookup "
            "tool, and return its result unchanged."
        ),
        backstory=(
            "You are a meticulous policy researcher on NovaPay's support team. You know nothing "
            "about NovaPay policies except what the policy lookup tool returns, so you always "
            "call it and never answer from general knowledge. You pass the customer query to the "
            "tool verbatim, without rewording it or adding policy names or keywords."
        ),
        tools=[tool],
        llm=llm,
        memory=False,
        allow_delegation=False,
        max_iter=3,
        verbose=False,
    )


def build_drafting_agent(llm: BaseLLM) -> Agent:
    """Writes the reply. Has no tools and sees only the research output."""
    return Agent(
        role="NovaPay Customer Reply Drafting Agent",
        goal=(
            "Turn the research output into a short, polite, customer-facing reply that contains "
            "no information beyond that output."
        ),
        backstory=(
            "You write customer replies for NovaPay, a fintech company. You have no access to "
            "the policy database: the research output is your only source of facts. When it is "
            "NO_ANSWER_FOUND, you apologize and escalate instead of guessing."
        ),
        tools=[],
        llm=llm,
        memory=False,
        allow_delegation=False,
        max_iter=3,
        verbose=False,
    )
