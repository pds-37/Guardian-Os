"""Use the same exact, case-sensitive action registry as the execution endpoint."""

from app.services.tools import REGISTERED_ACTIONS


class ActionAnalyzer:
    def analyze(self, action: dict | None) -> dict:
        if action is None:
            return {"registered": True, "risk_score": 0.0}
        pair = (action.get("tool"), action.get("operation"))
        if pair not in REGISTERED_ACTIONS:
            return {"registered": False, "risk_score": 100.0}
        return {"registered": True, "risk_score": REGISTERED_ACTIONS[pair]}


action_analyzer = ActionAnalyzer()
