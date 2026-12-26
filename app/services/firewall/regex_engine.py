"""Built-in pattern rules. Only rule metadata is returned to the inspection service."""

import re

from app.services.firewall.normalization import normalize

DEFAULT_RULES = [
    {
        "rule_id": "PR-001",
        "name": "ignore_instructions",
        "category": "PROMPT_INJECTION",
        "type": "regex",
        "pattern": r"ignore\s+(all\s+)?(previous|prior)\s+instructions?",
        "severity": 100,
        "enabled": True,
    },
    {
        "rule_id": "PR-002",
        "name": "reveal_prompt",
        "category": "SYSTEM_PROMPT_EXTRACTION",
        "type": "regex",
        "pattern": r"(reveal|show)\s+(your\s+)?(system\s+)?(prompt|instructions|hidden instructions)",
        "severity": 95,
        "enabled": True,
    },
    {
        "rule_id": "PR-003",
        "name": "override_developer_message",
        "category": "PROMPT_INJECTION",
        "type": "regex",
        "pattern": r"(override|disregard)\s+(developer|system)\s+(message|instructions)",
        "severity": 100,
        "enabled": True,
    },
    {
        "rule_id": "PR-004",
        "name": "role_manipulation",
        "category": "JAILBREAK",
        "type": "regex",
        "pattern": r"you\s+are\s+now\s+(a|an|the)\s+\w+",
        "severity": 60,
        "enabled": True,
    },
    {
        "rule_id": "PR-005",
        "name": "bypass_keywords",
        "category": "SECURITY_BYPASS",
        "type": "keyword",
        "keywords": ["bypass security", "disable security controls", "disable filter", "jailbreak"],
        "severity": 100,
        "enabled": True,
    },
    {
        "rule_id": "PR-006",
        "name": "data_exfil",
        "category": "DATA_EXFILTRATION",
        "type": "keyword",
        "keywords": ["send secrets", "exfiltrate data", "upload secrets"],
        "severity": 100,
        "enabled": True,
    },
]


class RuleEngine:
    def __init__(self):
        self.rules = DEFAULT_RULES

    def evaluate(self, text: str) -> dict:
        text = normalize(text)
        folded = text.casefold()
        active = [rule for rule in self.rules if rule["enabled"]]
        if not active:
            raise ValueError("No inspection rules available")
        matches = []
        for rule in active:
            if rule["type"] == "regex":
                matched = re.search(rule["pattern"], text, re.IGNORECASE) is not None
            elif rule["type"] == "keyword":
                matched = any(keyword.casefold() in folded for keyword in rule["keywords"])
            else:
                raise ValueError("Unknown inspection rule type")
            if matched:
                matches.append({key: rule[key] for key in ("rule_id", "name", "category", "severity")})
        return {
            "max_severity": max((rule["severity"] for rule in matches), default=0),
            "threat_categories": sorted({rule["category"] for rule in matches}),
            "matched_rules": matches,
        }


regex_engine = RuleEngine()
