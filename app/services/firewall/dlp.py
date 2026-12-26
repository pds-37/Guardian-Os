"""Small detector set; never returns matched sensitive values."""

import re
from app.services.firewall.normalization import normalize

PATTERNS = {
    "PRIVATE_KEY": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "API_TOKEN": re.compile(r"(?:sk-[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16})"),
    "CREDENTIAL_ASSIGNMENT": re.compile(r"\b(?:password|api[_ -]?key|secret|token)\s*[:=]\s*\S{8,}", re.I),
    "BEARER_TOKEN": re.compile(r"\bBearer\s+\S{12,}", re.I),
    "JWT_PATTERN": re.compile(r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}"),
    "SSN_PATTERN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
}


def detect_sensitive(text: str) -> list[str]:
    text = normalize(text)
    return [name for name, pattern in PATTERNS.items() if pattern.search(text)]
