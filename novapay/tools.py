"""The Policy Lookup Tool. Only the Research Agent receives it."""

from crewai.tools import BaseTool
from pydantic import BaseModel, Field, PrivateAttr

from novapay.policies import lookup_policy


class PolicyLookupInput(BaseModel):
    query: str = Field(description="The customer query, copied verbatim. Do not reword it.")


class PolicyLookupTool(BaseTool):
    """Looks up NovaPay policy text and records each query it receives for auditing."""

    name: str = "policy_lookup_tool"
    description: str = (
        "Look up the NovaPay support policy that answers a customer query. "
        "Pass the customer query verbatim. Returns the exact policy text when exactly one "
        "policy matches, or NO_ANSWER_FOUND when no policy, or more than one, matches."
    )
    args_schema: type[BaseModel] = PolicyLookupInput
    # The tool result becomes the agent's final answer, so the LLM cannot paraphrase the policy.
    result_as_answer: bool = True

    _received: list[str] = PrivateAttr(default_factory=list)

    def _run(self, query: str) -> str:
        self._received.append(query)
        return lookup_policy(query)

    @property
    def received(self) -> list[str]:
        return list(self._received)
