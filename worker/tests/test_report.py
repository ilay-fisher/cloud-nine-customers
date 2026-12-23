import pytest

from ux_agent.report import (blended_score, build_report, contract_step, formula_score, merge_critiques,
                             validate_report)
from ux_agent.llm import normalize_step


def test_normalize_handles_bad_model_output():
    d = normalize_step({"thought": "x", "action": {"type": "jump", "elementId": "7"}, "frictionSeverity": "extreme"})
    assert d["action"]["type"] == "give_up" and d["action"]["elementId"] is None and d["frictionSeverity"] == "LOW"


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
def test_non_finite_element_id_is_not_usable(eid):
    with pytest.raises(ValueError, match="elementId"):
        normalize_step({"action": {"type": "click", "elementId": eid}})


@pytest.mark.parametrize("kind,eid,value,expected", [
    ("click", 1, "junk", {"type": "click", "elementId": 1, "value": ""}),
    ("scroll", 7, "down", {"type": "scroll", "elementId": None, "value": "down"}),
    ("back", 7, "v", {"type": "back", "elementId": None, "value": ""}),
    ("done", 3, "v", {"type": "done", "elementId": None, "value": ""}),
    ("give_up", 3, "v", {"type": "give_up", "elementId": None, "value": ""}),
    ("type", 2, "Abc", {"type": "type", "elementId": 2, "value": "Abc"}),
    (" Click ", 4, "", {"type": "click", "elementId": 4, "value": ""}),
    ("SCROLL", None, "Up", {"type": "scroll", "elementId": None, "value": "up"}),
])
def test_action_is_normalised_to_the_contract(kind, eid, value, expected):
    assert normalize_step({"action": {"type": kind, "elementId": eid, "value": value}})["action"] == expected


def test_severity_casing_in_steps_and_critiques():
    assert normalize_step({"action": "Back", "frictionSeverity": " High "})["frictionSeverity"] == "HIGH"
    assert normalize_step({"action": "Back"})["action"]["type"] == "back"
    steps = [{"stepNumber": 1, "frictionSeverity": "LOW", "issueDescription": "", "recommendation": ""}]
    merge_critiques(steps, [{"stepNumber": 1, "frictionSeverity": " Medium "}])
    assert steps[0]["frictionSeverity"] == "MEDIUM"


@pytest.mark.parametrize("action", [
    {"type": "click", "elementId": 1, "value": "x"},
    {"type": "scroll", "elementId": 1},
    {"type": "done", "elementId": 2},
    {"type": "fly", "elementId": None},
])
def test_validator_rejects_contract_breaking_actions(action):
    step = {"stepNumber": 1, "screenshotKey": "reports/j/p/step_1.png", "thought": "", "action": action,
            "frictionSeverity": "LOW", "issueDescription": "", "recommendation": ""}
    assert validate_report(build_report("j", "p", "COMPLETED", 50, "s", [step]))
