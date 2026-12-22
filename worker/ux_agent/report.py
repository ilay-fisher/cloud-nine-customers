"""Builds report.json exactly per the shared contract (reports/{jobId}/{personaId}/report.json)."""
from __future__ import annotations

SEVERITY_PENALTY = {"HIGH": 15, "MEDIUM": 7, "LOW": 2}
ACTIONS = ("click", "type", "select", "scroll", "back", "done", "give_up")
ELEMENT_ACTIONS = ("click", "type", "select")            # these need an elementId
VALUE_ACTIONS = ("type", "select", "scroll")                # only these carry a value
NO_ELEMENT_ACTIONS = ("scroll", "back", "done", "give_up")  # elementId is null for these


def failure_summary(language: str) -> str:
    """Report text for a run that could not complete. Details stay in the logs and debug.json."""
    return ("הבדיקה לא הושלמה בגלל תקלה טכנית." if language == "he"
            else "The test could not be completed because of a technical error.")


def no_summary(language: str) -> str:
    """Report text when the run worked but the summary call failed or was skipped."""
    return "לא נוצר סיכום לריצה הזו." if language == "he" else "No summary was generated for this run."


def formula_score(steps: list[dict], goal_achieved: bool) -> int:
    """Explainable score: 100 minus friction penalties, minus 25 if the goal was not reached."""
    score = 100 - sum(SEVERITY_PENALTY.get(s["frictionSeverity"], 0) for s in steps)
    if not goal_achieved:
        score -= 25
    return max(0, min(100, score))


def blended_score(formula: int, llm: int | None) -> int:
    if llm is None:
        return formula
    return round(0.6 * formula + 0.4 * max(0, min(100, llm)))


def contract_step(prefix: str, n: int, d: dict) -> dict:
    action = {"type": d["action"]["type"], "elementId": d["action"].get("elementId")}
    if d["action"].get("value"):
        action["value"] = d["action"]["value"]  # extra, only for type/select/scroll
    return {
        "stepNumber": n,
        "screenshotKey": f"{prefix}/step_{n}.png",
        "thought": d["thought"],
        "action": action,
        "frictionSeverity": d["frictionSeverity"],
        "issueDescription": d["issueDescription"],
        "recommendation": d["recommendation"],
    }


def build_report(job_id, persona_id, status, ux_score, summary, steps, video_available=True) -> dict:
    prefix = f"reports/{job_id}/{persona_id}"
    return {
        "jobId": job_id,
        "personaId": persona_id,
        "status": status,
        "uxScore": int(ux_score),
        "videoKey": f"{prefix}/session.webm" if video_available else None,
        "summary": summary,
        "steps": steps,
    }


def validate_report(r: dict) -> list[str]:
    """Returns a list of contract violations (empty = valid)."""
    errs = []
    for k, t in [("jobId", str), ("personaId", str), ("status", str), ("uxScore", int), ("summary", str), ("steps", list)]:
        if not isinstance(r.get(k), t):
            errs.append(f"{k} missing or not {t.__name__}")
    if isinstance(r.get("uxScore"), int) and not 0 <= r["uxScore"] <= 100:
        errs.append("uxScore out of 0-100")
    if r.get("status") not in ("COMPLETED", "FAILED"):
        errs.append("status must be COMPLETED or FAILED")
    for i, s in enumerate(r.get("steps") or [], 1):
        if s.get("stepNumber") != i:
            errs.append(f"step {i}: stepNumber {s.get('stepNumber')}")
        if s.get("screenshotKey") != f"reports/{r.get('jobId')}/{r.get('personaId')}/step_{i}.png":
            errs.append(f"step {i}: bad screenshotKey")
        if s.get("frictionSeverity") not in ("HIGH", "MEDIUM", "LOW"):
            errs.append(f"step {i}: bad frictionSeverity")
        if not isinstance(s.get("action"), dict) or "type" not in s["action"] or "elementId" not in s["action"]:
            errs.append(f"step {i}: action needs type and elementId")
        else:
            a = s["action"]
            if a["type"] not in ACTIONS:
                errs.append(f"step {i}: unknown action type")
            if "value" in a and a["type"] not in VALUE_ACTIONS:
                errs.append(f"step {i}: value not allowed for {a['type']}")
            if a["elementId"] is not None and a["type"] in NO_ELEMENT_ACTIONS:
                errs.append(f"step {i}: elementId must be null for {a['type']}")
            if a["elementId"] is None and a["type"] in ELEMENT_ACTIONS:
                errs.append(f"step {i}: {a['type']} needs an elementId")
            if a["type"] == "scroll" and a.get("value", "down") not in ("up", "down"):
                errs.append(f"step {i}: scroll value must be up or down")
        for k in ("thought", "issueDescription", "recommendation"):
            if not isinstance(s.get(k), str):
                errs.append(f"step {i}: {k} not a string")
    return errs


def merge_critiques(steps: list[dict], critiques: list[dict]) -> None:
    """Apply the summary model's corrections to contract steps, in place. Unknown steps / bad values are ignored."""
    by_n = {s["stepNumber"]: s for s in steps}
    for c in critiques if isinstance(critiques, list) else []:
        if not isinstance(c, dict):
            continue
        n, severity = c.get("stepNumber"), c.get("frictionSeverity")
        if not (isinstance(n, int) and isinstance(severity, str)):  # model output: may be any JSON
            continue
        s, severity = by_n.get(n), severity.strip().upper()
        if not s or severity not in SEVERITY_PENALTY:
            continue
        s["frictionSeverity"] = severity
        for k in ("issueDescription", "recommendation"):
            if isinstance(c.get(k), str) and c[k].strip():
                s[k] = c[k]
