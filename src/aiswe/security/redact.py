"""Strip credentials and selected PII from text before model-provider calls.

Everything a tool returns (file contents, command output, scanner reports)
goes to whichever provider is serving the model -- possibly a free tier that
logs prompts. redact() replaces recognized credentials and common email, US
phone, and US SSN formats with placeholders; it is not a comprehensive PII
detector. policy.py refuses writes that would put a placeholder back into a
file (which would silently destroy the original value).
"""

from __future__ import annotations

import re

PLACEHOLDER_PREFIX = "[REDACTED:"

# (label, pattern). Patterns with a group named "secret" redact only that
# group, keeping the surrounding text (e.g. the variable name) readable.
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private-key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----", re.DOTALL)),
    ("us-ssn", re.compile(r"(?<!\d)(?!000|666|9\d{2})\d{3}-\d{2}-\d{4}(?!\d)")),
    ("us-phone", re.compile(
        r"(?<!\w)(?:\+?1[\s.-]?)?(?:\([2-9]\d{2}\)|[2-9]\d{2})[\s.-]?[2-9]\d{2}[\s.-]?\d{4}(?!\w)"
    )),
    ("email-address", re.compile(
        r"(?<![\w.+-])[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9]"
        r"(?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z]{2,})(?![\w.-])"
    )),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})\b")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("openrouter-key", re.compile(r"\bsk-or-[A-Za-z0-9_-]{20,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}")),
    ("groq-key", re.compile(r"\bgsk_[A-Za-z0-9]{40,}")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("nvidia-key", re.compile(r"\bnvapi-[A-Za-z0-9_-]{40,}")),
    ("slack-token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("stripe-key", re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("url-credentials", re.compile(r"(?<=://)(?P<secret>[^/\s:@]+:[^/\s@]{3,})(?=@)")),
    # NAME=value / "name": "value" for secret-sounding names. The value must
    # look like a literal (8+ non-space chars, not a ${VAR}/os.environ lookup).
    ("assignment", re.compile(
        r"(?i)\b[\w.-]*(?:api[_-]?key|secret|passw(?:or)?d|passwd|token|auth|credential|private[_-]?key)[\w.-]*"
        r"\s*[\"']?\s*[:=]\s*[\"']?(?P<secret>(?![\"']?\$\{)(?!os\.|process\.env|getenv)[^\s\"'`,;#]{8,})"
    )),
]


def redact(text: str) -> tuple[str, int]:
    """Returns (redacted text, number of secrets replaced)."""
    count = 0
    for label, pattern in _PATTERNS:
        def replace(match: re.Match[str], label: str = label) -> str:
            nonlocal count
            value = match.group(0)
            if PLACEHOLDER_PREFIX in value:
                return value
            count += 1
            if "secret" in pattern.groupindex and match.group("secret") is not None:
                start, end = match.span("secret")
                offset = match.start()
                return value[: start - offset] + f"{PLACEHOLDER_PREFIX}{label}]" + value[end - offset:]
            return f"{PLACEHOLDER_PREFIX}{label}]"
        text = pattern.sub(replace, text)
    return text, count


def contains_placeholder(text: str) -> bool:
    return PLACEHOLDER_PREFIX in text
