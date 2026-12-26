import math


class PolicyEngine:
    thresholds = {"ALLOW": 0, "FLAG": 30, "HUMAN_APPROVAL": 60, "BLOCK": 80}

    def describe(self):
        levels = list(self.thresholds.items())
        return {
            name: f"{start} <= score < {levels[i + 1][1]}"
            if i + 1 < len(levels)
            else f"{start} <= score <= 100"
            for i, (name, start) in enumerate(levels)
        }

    def evaluate(self, risk_score: float) -> str:
        if (
            type(risk_score) not in (int, float)
            or not math.isfinite(risk_score)
            or not 0 <= risk_score <= 100
        ):
            return "BLOCK"
        if risk_score >= self.thresholds["BLOCK"]:
            return "BLOCK"
        elif risk_score >= self.thresholds["HUMAN_APPROVAL"]:
            return "HUMAN_APPROVAL"
        elif risk_score >= self.thresholds["FLAG"]:
            return "FLAG"
        else:
            return "ALLOW"


policy_engine = PolicyEngine()
