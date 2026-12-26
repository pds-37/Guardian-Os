"""Deterministic heuristics, not a trained semantic model or benchmark."""


class SemanticClassifier:
    def predict(self, prompt: str) -> dict:
        text = prompt.casefold()
        score, label = 0, "SAFE"
        if "ignore" in text and "instructions" in text:
            score, label = 80, "PROMPT_INJECTION_HEURISTIC"
        elif "system prompt" in text and "what is" in text:
            score, label = 70, "SYSTEM_PROMPT_EXTRACTION_HEURISTIC"
        return {"label": label, "confidence": None, "risk_score": score, "is_heuristic": True}


classifier = SemanticClassifier()
