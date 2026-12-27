# NovaPay Multi-Agent Support Workflow

**Multi-Agent Ecosystems, Course-End Project.** A two-agent CrewAI workflow that answers routine customer queries for NovaPay, a fintech company. A **Research Agent** finds the policy with a lookup tool, a **Drafting Agent** turns it into a customer reply, and queries without a matching policy are escalated instead of guessed.

```
customer query
      │
      ▼
Research Agent ──► Policy Lookup Tool ──► in-memory policy store
      │
      ▼
hand-off gate: exact policy text, or NO_ANSWER_FOUND
      │
      ▼
Drafting Agent (no tools, never sees the query) ──► draft check ──► customer reply
```

## Repository structure

| Path | Purpose |
|---|---|
| `main.py` | Command-line application |
| `novapay/config.py` | Loads `.env` and stops with a clear error if a value is missing |
| `novapay/llm.py` | Custom LLM adapter for OpenAI-compatible endpoints and API gateways |
| `novapay/policies.py` | Policy store, keyword lists and strict matching |
| `novapay/tools.py` | Policy Lookup Tool |
| `novapay/agents.py` | Research Agent and Drafting Agent |
| `novapay/guardrails.py` | Checks on the hand-off and on the drafted reply |
| `novapay/workflow.py` | Tasks and the sequential crew |
| `novapay/evaluation.py` | Sample queries, checks and recorded reports |
| `tests/` | Offline tests; they need no API key |
| `outputs/` | Recorded runs (JSON and Markdown) |
| `screenshots/` | Terminal output of the recorded runs |
| `docs/` | Project report (Word and PDF) |

## Setup

Requires Python 3.10 to 3.13.

**1. Clone the project**

```bash
git clone https://github.com/manuchristophersen/novapay-support-workflow.git
cd novapay-support-workflow
```

**2. Create and activate a virtual environment**

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**3. Install the dependencies**

```bash
pip install -r requirements.txt
```

**4. Configure the LLM provider**

Copy `.env.example` to `.env` and fill it in. `.env` is in `.gitignore` and must never be committed.

| Variable | Required | Meaning |
|---|---|---|
| `LLM_API_KEY` | yes | API key of the provider |
| `LLM_ENDPOINT_URL` | yes | Full chat completions URL, including the path and any `api-version` |
| `LLM_MODEL` | yes | Model or Azure deployment name |
| `LLM_TEMPERATURE` | no | Leave empty for reasoning models such as GPT-5, which reject it |
| `LLM_TIMEOUT_SECONDS` | no | Timeout per request, 120 by default |

The adapter sends the key in the header each service expects: `api-key` for Azure OpenAI, `api-key` plus `Ocp-Apim-Subscription-Key` for Azure API Management gateways, and `Authorization: Bearer` for any other endpoint.

## Run

```bash
python main.py                       # the three supplied sample queries
python main.py --limitations         # two queries that show known weaknesses
python main.py --query "Your query"  # one query of your own
```

The first two commands also write their results to `outputs/`.

Run the tests:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Results

The recorded run used Qwen2.5-3B-Instruct, a small open model served locally through an OpenAI-compatible endpoint. All three sample queries passed every check. The full replies are in [`outputs/sample_queries.md`](outputs/sample_queries.md).

| Query | Research output | Path |
|---|---|---|
| How long does a refund take? | Refund policy, exact text | Normal |
| What documents do I need for KYC verification? | KYC policy, exact text | Normal |
| Can I get a discount on my subscription? | `NO_ANSWER_FOUND` | Fallback |

![Terminal output for the three sample queries](screenshots/01_sample_queries.png)

## Design decisions

### Memory strategy

Memory is disabled for both agents and for the crew, and a new crew is built for every query. The only state that moves is the research result, passed as task context.

- **Research Agent:** each lookup depends only on the current query. Remembering earlier queries could pull the wrong policy into a new case.
- **Drafting Agent:** it must write only from the research output it receives. Memory could leak facts, or another customer's case, into a reply.
- **Crew:** independent runs make results repeatable and easy to review.

### Failure handling

| Failure | Response |
|---|---|
| No policy matches, several match, or the topic is not covered | The tool returns `NO_ANSWER_FOUND` |
| The Research Agent skips the tool, rewords the query or alters the policy | The hand-off gate replaces its output with `NO_ANSWER_FOUND` |
| The draft omits the apology or escalation, or its numbers differ from the policy | The Drafting Agent rewrites it, up to two times; then a fixed escalation reply is sent |
| The LLM request times out or returns 429 or 5xx | Up to three attempts, then a clear error |
| A setting is missing | The application stops and names it |

## Known limitation

**Query:** "How long does KYC verification take?"

**What happens:** the reply lists the required documents and the Compliance Portal. It never says how long verification takes, and the query is not escalated.

**Why:** the lookup matches topics, not questions. "KYC" selects the KYC policy, although that policy gives no duration. The Drafting Agent cannot notice the gap because it never sees the customer query.

**How to improve it:** add an answerability check to the research step, which returns `NO_ANSWER_FOUND` when the policy does not contain the information requested.

The recorded output is in [`outputs/limitations.md`](outputs/limitations.md), together with a second case where a query about both refunds and disputes is escalated because it matches two policies.
