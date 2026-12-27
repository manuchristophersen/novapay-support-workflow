# Recorded run: limitations

Model: `qwen2.5-3b-instruct`. Generated: 2026-12-27T15:27:54+00:00.

## Query 1: How long does KYC verification take?

**Path:** normal

**Research output:** Customers must submit a government-issued ID and proof of address. Verification status can be checked in the Compliance Portal.

**Final reply:**

> Hello, you must submit a government-issued ID and proof of address to verify your account. Verification status can be checked in the Compliance Portal.
> NovaPay Support Team

**Checks:**

- PASS: takes the normal path

**Limitation shown:** Incomplete answer: the topic matches the KYC policy, but that policy gives no duration, so the customer's actual question is not answered or escalated.

## Query 2: Should I ask for a refund or dispute the charge?

**Path:** fallback

**Research output:** NO_ANSWER_FOUND

**Final reply:**

> Hello,
> I apologize that I cannot answer your query right now. It has been escalated to a specialist.
> NovaPay Support Team

**Checks:**

- PASS: takes the fallback path

**Limitation shown:** Over-cautious: two policies match, so the query is escalated although the store holds relevant text for both.
