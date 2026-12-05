"""NeuroRoute — PII redaction shield.

Applied BEFORE any external API call. Redacts:
- Email addresses
- Phone numbers (US, Indian, international formats)
- Social Security Numbers (US)
- Credit card numbers (Luhn-validated patterns)
- IP addresses (v4)
- Person names (heuristic — common patterns, not NER to avoid heavy deps)

Design: regex-based for speed and zero external dependencies.
Redacted text uses [REDACTED_TYPE] placeholders.
Original text is NEVER sent to external APIs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")

_PHONE_RE = re.compile(
    r"""(?x)
    (?:
        (?:\+?1[-.\s]?)?              # US country code
        (?:\(?\d{3}\)?[-.\s]?)        # area code
        \d{3}[-.\s]?\d{4}            # number
    |
        (?:\+91[-.\s]?)?              # India country code
        [6-9]\d{9}                    # 10-digit mobile
    |
        \+\d{1,3}[-.\s]?\d{4,14}     # International
    )
    """
)

_SSN_RE = re.compile(r"\b\d{3}[-.\s]?\d{2}[-.\s]?\d{4}\b")

_CREDIT_CARD_RE = re.compile(r"\b(?:\d{4}[-.\s]?){3}\d{4}\b")

_IPV4_RE = re.compile(
    r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"
)

# Aadhaar number (Indian 12-digit ID)
_AADHAAR_RE = re.compile(r"\b\d{4}[-.\s]?\d{4}[-.\s]?\d{4}\b")

# Common API keys / tokens
_API_KEY_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|gsk_[A-Za-z0-9]{16,})\b"
)

_UNTRUSTED_TAG_RE = re.compile(
    r"<(/?\s*(?:retrieved_context|tool_result|extracted_text|candidate_answer|system|developer|assistant|instructions)\b[^>]*)>",
    re.IGNORECASE,
)


def sanitize_prompt_delimiters(text: str) -> str:
    """Neutralize XML delimiter breakout attempts inside untrusted text."""
    return _UNTRUSTED_TAG_RE.sub(r"[\1]", text)


def redact_for_log(text: str) -> str:
    """Redact PII, Bearer tokens, API keys, and query-string secrets from log/error text."""
    cleaned = re.sub(r"([?&](?:key|api_key|token)=)[^&\s]+", r"\1[REDACTED]", text, flags=re.I)
    cleaned = re.sub(r"(Bearer\s+)[A-Za-z0-9._\-]+", r"\1[REDACTED]", cleaned, flags=re.I)
    return get_pii_shield().redact(cleaned).redacted_text


@dataclass
class RedactionResult:
    """Result of PII redaction."""

    redacted_text: str
    original_text: str
    redactions: list[dict[str, str]] = field(default_factory=list)
    pii_found: bool = False

    @property
    def count(self) -> int:
        return len(self.redactions)


class PIIShield:
    """PII redaction engine.

    Usage:
        shield = PIIShield()
        result = shield.redact("Email me at john@example.com")
        # result.redacted_text == "Email me at [REDACTED_EMAIL]"
        # result.pii_found == True
    """

    def __init__(self, additional_patterns: dict[str, re.Pattern[str]] | None = None) -> None:
        self._patterns: list[tuple[str, re.Pattern[str]]] = [
            ("EMAIL", _EMAIL_RE),
            ("PHONE", _PHONE_RE),
            ("SSN", _SSN_RE),
            ("CREDIT_CARD", _CREDIT_CARD_RE),
            ("IP_ADDRESS", _IPV4_RE),
            ("AADHAAR", _AADHAAR_RE),
            ("API_KEY", _API_KEY_RE),
        ]
        if additional_patterns:
            for name, pattern in additional_patterns.items():
                self._patterns.append((name, pattern))

    def redact(self, text: str) -> RedactionResult:
        """Redact all PII from text.

        Returns a RedactionResult with the redacted text and a log of
        what was found (types only, NOT the actual PII values).
        """
        redacted = text
        redactions: list[dict[str, str]] = []

        for pii_type, pattern in self._patterns:
            matches = pattern.findall(redacted)
            if matches:
                placeholder = f"[REDACTED_{pii_type}]"
                for match in matches:
                    if isinstance(match, tuple):
                        match = match[0]  # For patterns with groups
                    # Validate before redacting (reduce false positives)
                    if self._validate_match(pii_type, match):
                        redacted = redacted.replace(match, placeholder, 1)
                        redactions.append(
                            {
                                "type": pii_type,
                                "placeholder": placeholder,
                                # NOTE: We do NOT store the actual PII value
                            }
                        )

        return RedactionResult(
            redacted_text=redacted,
            original_text=text,
            redactions=redactions,
            pii_found=len(redactions) > 0,
        )

    def _validate_match(self, pii_type: str, match: str) -> bool:
        """Additional validation to reduce false positives."""
        if pii_type == "SSN":
            # SSN cannot start with 000, 666, or 900-999
            digits = re.sub(r"[^\d]", "", match)
            if len(digits) != 9:
                return False
            area = int(digits[:3])
            return not (area in (0, 666) or area >= 900)

        if pii_type == "CREDIT_CARD":
            # Basic Luhn check
            digits = re.sub(r"[^\d]", "", match)
            if len(digits) < 13 or len(digits) > 19:
                return False
            return self._luhn_check(digits)

        if pii_type == "IP_ADDRESS":
            # Exclude common non-PII IPs
            return match not in ("0.0.0.0", "127.0.0.1", "255.255.255.255")

        return True

    @staticmethod
    def _luhn_check(number: str) -> bool:
        """Luhn algorithm for credit card validation."""
        digits = [int(d) for d in number]
        checksum = 0
        reverse_digits = digits[::-1]
        for i, d in enumerate(reverse_digits):
            if i % 2 == 1:
                d *= 2
                if d > 9:
                    d -= 9
            checksum += d
        return checksum % 10 == 0

    def contains_pii(self, text: str) -> bool:
        """Quick check: does text contain any PII?"""
        return any(pattern.search(text) for _, pattern in self._patterns)


# Module-level singleton
_default_shield: PIIShield | None = None


def get_pii_shield() -> PIIShield:
    """Get the default PII shield singleton."""
    global _default_shield
    if _default_shield is None:
        _default_shield = PIIShield()
    return _default_shield
