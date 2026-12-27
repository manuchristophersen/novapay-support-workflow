"""In-memory policy store and the strict keyword lookup behind the Policy Lookup Tool."""

import re
import unicodedata

NO_ANSWER_FOUND = "NO_ANSWER_FOUND"

# Supplied policy snippets, stored word for word.
POLICY_STORE: dict[str, str] = {
    "refund": (
        "Refunds are processed within 5-7 business days for eligible transactions "
        "completed within 30 days of purchase."
    ),
    "kyc": (
        "Customers must submit a government-issued ID and proof of address. "
        "Verification status can be checked in the Compliance Portal."
    ),
    "chargeback": (
        "Chargebacks must be disputed within 15 days of notification using the Disputes tab."
    ),
}

# Whole words or phrases, written in normalized form (see normalize()).
POLICY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "refund": ("refund", "refunds", "refunded", "money back"),
    "kyc": (
        "kyc",
        "know your customer",
        "identity verification",
        "verify my identity",
        "proof of address",
        "government issued id",
        "compliance portal",
    ),
    "chargeback": ("chargeback", "chargebacks", "dispute", "disputes", "disputed"),
}

# Topics no supplied policy covers. They win over any category match, so
# "a discount on my refund fee" is escalated instead of answered with the refund policy.
UNCOVERED_TOPICS: tuple[str, ...] = (
    "discount",
    "discounts",
    "coupon",
    "coupons",
    "promo code",
    "promotion",
    "promotions",
    "loan",
    "loans",
    "interest rate",
    "credit limit",
)


def normalize(text: str) -> str:
    """Lowercase, replace punctuation with spaces and collapse whitespace."""
    text = unicodedata.normalize("NFKC", text).lower()
    return " ".join(re.sub(r"[\W_]+", " ", text).split())


def _mentions(normalized_query: str, phrases: tuple[str, ...]) -> bool:
    return any(f" {phrase} " in f" {normalized_query} " for phrase in phrases)


def match_categories(query: str) -> list[str]:
    """Return every policy category whose keywords appear in the query."""
    normalized = normalize(query)
    return [name for name, words in POLICY_KEYWORDS.items() if _mentions(normalized, words)]


def lookup_policy(query: str) -> str:
    """Return the exact policy text for one unambiguous match, else NO_ANSWER_FOUND."""
    if _mentions(normalize(query), UNCOVERED_TOPICS):
        return NO_ANSWER_FOUND
    matches = match_categories(query)
    return POLICY_STORE[matches[0]] if len(matches) == 1 else NO_ANSWER_FOUND
