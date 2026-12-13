"""Checks the Bedrock request shape and tool-use parsing without AWS (fake client)."""
from ux_agent.llm import BedrockLLM, StepContext
from ux_agent.personas import get_persona


class FakeClient:
    class exceptions:
        class ValidationException(Exception):
            pass

    def __init__(self):
        self.calls = []

    def converse(self, **kw):
        self.calls.append(kw)
        return {"usage": {}, "output": {"message": {"content": [
            {"text": "thinking"},
            {"toolUse": {"name": "record_step", "input": {
                "thought": "אני לא מוצא סינון", "action": {"type": "click", "elementId": 2},
                "frictionSeverity": "MEDIUM", "issueDescription": "x", "recommendation": "y", "goalAchieved": False}}}]}}}


def test_bedrock_tool_use():
    llm = BedrockLLM.__new__(BedrockLLM)
    super(BedrockLLM, llm).__init__()
    llm.model_id, llm.client = "m", FakeClient()
    ctx = StepContext(get_persona("skeptical_buyer"), "goal", "he", 1, 10, "u", "t",
                      [{"id": 2, "tag": "a", "text": "מוצר", "href": "p.html", "type": None}], b"\x89PNG")
    d = llm.decide(ctx)
    assert d["action"] == {"type": "click", "elementId": 2, "value": ""}
    call = llm.client.calls[0]
    assert call["toolConfig"]["toolChoice"] == {"tool": {"name": "record_step"}}
    assert call["messages"][0]["content"][1]["image"]["format"] == "png"
    assert "Hebrew" in call["system"][0]["text"]
