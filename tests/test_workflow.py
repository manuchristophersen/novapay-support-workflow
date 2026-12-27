"""Offline tests: the LLM endpoint is replaced, CrewAI itself runs for real."""

import json
import os

os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["CREWAI_TRACING_ENABLED"] = "false"

import pytest
import requests

from novapay import llm as llm_module
from novapay.config import ConfigError, Settings, load_settings
from novapay.guardrails import SAFE_ESCALATION_REPLY, draft_problems
from novapay.llm import GatewayLLM, LLMRequestError
from novapay.policies import NO_ANSWER_FOUND, POLICY_STORE, lookup_policy
from novapay.workflow import build_crew, run_query

REFUND_QUERY = "How long does a refund take?"
DISCOUNT_QUERY = "Can I get a discount on my subscription?"


def respond(body, status=200):
    response = requests.Response()
    response.status_code = status
    response._content = (body if isinstance(body, str) else json.dumps(body)).encode()
    return response


def text_reply(text):
    return respond({"choices": [{"message": {"role": "assistant", "content": text}}]})


def tool_reply(query):
    call = {
        "id": "call_1",
        "type": "function",
        "function": {"name": "policy_lookup_tool", "arguments": json.dumps({"query": query})},
    }
    return respond(
        {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [call]}}]}
    )


@pytest.fixture
def endpoint(monkeypatch):
    """Queue fake HTTP responses and capture the requests that were sent."""
    queue, sent = [], []

    def post(url, headers, json, timeout):
        sent.append({"url": url, "headers": headers, "payload": json})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(llm_module.requests, "post", post)
    monkeypatch.setattr(llm_module.time, "sleep", lambda _: None)
    return queue, sent


def make_llm(url="https://example.test/v1/chat/completions"):
    return GatewayLLM(Settings(api_key="secret", endpoint_url=url, model="test-model"))


# Policy lookup
@pytest.mark.parametrize(
    ("query", "category"),
    [
        (REFUND_QUERY, "refund"),
        ("  REFUND,   please!! ", "refund"),
        ("What documents do I need for KYC verification?", "kyc"),
        ("Is a government-issued ID enough?", "kyc"),
        ("How do I dispute a payment?", "chargeback"),
    ],
)
def test_single_match_returns_exact_policy(query, category):
    assert lookup_policy(query) == POLICY_STORE[category]


@pytest.mark.parametrize(
    "query",
    [
        DISCOUNT_QUERY,
        "",
        "What are your opening hours?",
        "Should I ask for a refund or dispute the charge?",  # two categories
        "Is there a discount on the refund fee?",  # uncovered topic wins
        "I need prerefunding advice",  # no substring matches
    ],
)
def test_no_or_ambiguous_match_returns_sentinel(query):
    assert lookup_policy(query) == NO_ANSWER_FOUND


# Agent boundaries
def test_agents_are_isolated():
    crew = build_crew(REFUND_QUERY, make_llm())
    researcher, drafter = crew.agents
    assert [tool.name for tool in researcher.tools] == ["policy_lookup_tool"]
    assert drafter.tools == []
    assert researcher.llm is drafter.llm
    assert not crew.memory and not researcher.memory and not drafter.memory
    assert not researcher.allow_delegation and not drafter.allow_delegation


# Workflow
def test_normal_path_hands_over_only_the_policy(endpoint):
    queue, sent = endpoint
    queue += [
        tool_reply(REFUND_QUERY),
        text_reply("Refunds take 5-7 business days within 30 days."),
    ]
    result = run_query(REFUND_QUERY, make_llm())
    assert result.path == "normal"
    assert result.research_output == POLICY_STORE["refund"]
    research, draft = (request["payload"] for request in sent)
    assert research["tools"][0]["function"]["name"] == "policy_lookup_tool"
    assert "tools" not in draft
    assert POLICY_STORE["refund"] in json.dumps(draft)
    assert REFUND_QUERY not in json.dumps(draft)


def test_fallback_path(endpoint):
    queue, sent = endpoint
    queue += [tool_reply(DISCOUNT_QUERY), text_reply("Sorry, escalated to a specialist.")]
    result = run_query(DISCOUNT_QUERY, make_llm())
    assert (result.path, result.research_output) == ("fallback", NO_ANSWER_FOUND)
    assert NO_ANSWER_FOUND in json.dumps(sent[-1]["payload"])


@pytest.mark.parametrize(
    "research_reply",
    [
        lambda: tool_reply("refund policy"),  # the agent reworded the query into a match
        lambda: text_reply("Sure, you get 20% off!"),  # the agent skipped the tool
    ],
)
def test_misbehaving_research_agent_fails_closed(endpoint, research_reply):
    queue, sent = endpoint
    queue += [research_reply(), text_reply("Sorry, escalated to a specialist.")]
    result = run_query(DISCOUNT_QUERY, make_llm())
    assert result.research_output == NO_ANSWER_FOUND
    assert "20%" not in json.dumps(sent[-1]["payload"])


def test_rejected_draft_is_rewritten(endpoint):
    queue, sent = endpoint
    good = "We are sorry. Your query was escalated to a specialist."
    queue += [tool_reply(DISCOUNT_QUERY), text_reply("Which plan do you have?"), text_reply(good)]
    result = run_query(DISCOUNT_QUERY, make_llm())
    assert result.reply == good
    assert "Apologize to the customer" in json.dumps(sent[-1]["payload"])


def test_repeated_bad_drafts_send_the_fixed_safe_reply(endpoint):
    queue, sent = endpoint
    queue += [tool_reply(REFUND_QUERY)] + [text_reply("Refunds take 2 days.")] * 3
    result = run_query(REFUND_QUERY, make_llm())
    assert result.reply == SAFE_ESCALATION_REPLY
    assert (result.path, result.used_safe_reply) == ("fallback", True)
    assert len(sent) == 4


def test_safe_reply_satisfies_its_own_rules():
    assert draft_problems(SAFE_ESCALATION_REPLY, NO_ANSWER_FOUND) == []


# LLM adapter
@pytest.mark.parametrize(
    ("url", "header"),
    [
        ("https://gw.azure-api.net/x/deployments/m/chat/completions", "Ocp-Apim-Subscription-Key"),
        ("https://r.openai.azure.com/openai/deployments/m/chat/completions", "api-key"),
        ("https://api.openai.com/v1/chat/completions", "Authorization"),
    ],
)
def test_api_key_is_sent_in_the_right_header(endpoint, url, header):
    queue, sent = endpoint
    queue.append(text_reply("ok"))
    assert make_llm(url).call("hi") == "ok"
    assert "secret" in sent[0]["headers"][header]


def test_transient_errors_are_retried(endpoint):
    queue, sent = endpoint
    queue += [respond("busy", 503), requests.ConnectionError(), text_reply("ok")]
    assert make_llm().call("hi") == "ok"
    assert len(sent) == 3


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (respond("bad key", 401), "HTTP 401"),
        (respond("<html>"), "Unexpected response format"),
        (respond({"choices": []}), "Unexpected response format"),
        (text_reply(""), "neither text nor a tool call"),
    ],
)
def test_failures_raise_a_clear_error(endpoint, response, message):
    queue, sent = endpoint
    queue.append(response)
    with pytest.raises(LLMRequestError, match=message):
        make_llm().call("hi")
    assert len(sent) == 1


# Configuration
def test_missing_settings_are_named(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "<your-api-key>")
    monkeypatch.delenv("LLM_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("LLM_MODEL", "m")
    with pytest.raises(ConfigError, match="LLM_API_KEY, LLM_ENDPOINT_URL"):
        load_settings(env_file=None)
