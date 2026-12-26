from typing import Dict, Any
import math


class RiskEngine:
    def calculate_risk(
        self,
        prompt_risk: float = 0.0,
        semantic_risk: float = 0.0,
        tool_risk: float = 0.0,
        identity_risk: float = 0.0,
        memory_risk: float = 0.0,
        rule_severity: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Calculates a composite risk score on a 0-100 scale.
        """
        signals = (prompt_risk, semantic_risk, tool_risk, identity_risk, memory_risk, rule_severity)
        if any(type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x <= 100 for x in signals):
            return {"risk_score": 100.0, "risk_level": "HIGH", "reasons": ["Invalid risk signal; denied"]}
        # A weighted mean cannot exceed the strongest signal. Use its severity directly.
        final_score = max(signals)

        reasons = []
        if prompt_risk > 50:
            reasons.append("High prompt risk detected.")
        if semantic_risk > 50:
            reasons.append("Heuristic threat detected.")
        if tool_risk > 50:
            reasons.append("High-risk tool action requested.")
        if identity_risk > 50:
            reasons.append("Agent lacks required authorization or identity is unverified.")
        if memory_risk > 50:
            reasons.append("Memory integrity violation detected.")
        if rule_severity > 80:
            reasons.append("Critical security rule matched.")

        if final_score >= 80:
            risk_level = "HIGH"
        elif final_score >= 60:
            risk_level = "MEDIUM_HIGH"
        elif final_score >= 30:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        return {"risk_score": round(final_score, 2), "risk_level": risk_level, "reasons": reasons}


risk_engine = RiskEngine()
