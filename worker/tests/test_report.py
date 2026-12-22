import pytest

from ux_agent.report import blended_score, build_report, contract_step, formula_score, validate_report
from ux_agent.llm import normalize_step


def test_normalize_handles_bad_model_output():
    d = normalize_step({"thought": "x", "action": {"type": "jump", "elementId": "7"}, "frictionSeverity": "extreme"})
    assert d["action"]["type"] == "give_up" and d["action"]["elementId"] == 7 and d["frictionSeverity"] == "LOW"


def test_score_and_contract():
    d = normalize_step({"thought": "t", "action": {"type": "click", "elementId": 7}, "frictionSeverity": "HIGH",
                        "issueDescription": "i", "recommendation": "r", "goalAchieved": False})
    steps = [contract_step("reports/j1/non_tech_user", 1, d)]
    assert formula_score(steps, True) == 85 and formula_score(steps, False) == 60
    assert blended_score(85, 60) == 75
    r = build_report("j1", "non_tech_user", "COMPLETED", 75, "s", steps)
    assert validate_report(r) == []
    assert r["steps"][0]["screenshotKey"] == "reports/j1/non_tech_user/step_1.png"
    assert r["videoKey"] == "reports/j1/non_tech_user/session.webm"
    assert r["steps"][0]["action"] == {"type": "click", "elementId": 7}


@pytest.mark.parametrize("raw,expected", [(True, True), ("true", True), ("True", True), (False, False),
                                          ("false", False), ("no", False), (None, False)])
def test_goal_achieved_string_is_not_truthy(raw, expected):
    assert normalize_step({"action": {"type": "back"}, "goalAchieved": raw})["goalAchieved"] is expected


@pytest.mark.parametrize("eid", [float("inf"), float("-inf"), float("nan"), "Infinity", 1e999])
def test_non_finite_element_id_is_dropped(eid):
    assert normalize_step({"action": {"type": "click", "elementId": eid}})["action"]["elementId"] is None
