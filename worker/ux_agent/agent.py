"""The agent loop: screenshot with Set-of-Mark -> LLM decides -> act -> sleep -> repeat."""
from __future__ import annotations

import json
import logging
import os
import random
import time
import traceback
from urllib.parse import urlparse

from .browser import ActionError, BrowserSession
from .config import Config
from .llm import MIN_CALL_S, StepContext, make_llm, user_prompt
from .loop_guard import LoopGuard
from .observation import prepare_image
from .personas import get_persona
from .report import (blended_score, build_report, contract_step, failure_summary, formula_score,
                     merge_critiques, no_summary, validate_report)
from .storage import Storage

log = logging.getLogger(__name__)

# Runtime budget. ECS/Step Functions kills the task at 180 s; with the default MAX_RUNTIME_SECONDS=150:
#   0 .. 125 s  steps. No LLM request or retry may run past 125 s (150 - SUMMARY_RESERVE_S), and no new
#               step starts after 120 s (125 - MIN_CALL_S).
#   .. 150 s    summary. Its requests and retries end by 150 s; skipped if less than MIN_CALL_S is left.
#               Browser work of the last step can overrun 125 s (click 10 s + settle 3 s + go back 10 s
#               + sleep 3 s = 151 s worst case); that only shortens or skips the summary.
#   150 .. 180  close the browser (video), write and upload the report, final status. 29-30 s margin.
# Container start-up time is not covered here.
SUMMARY_RESERVE_S = 25


def _redact(text: str) -> str:
    """Removes secret env values from text that goes to logs or debug.json."""
    for name, value in os.environ.items():
        if value and len(value) > 7 and name.endswith(("_API_KEY", "_TOKEN", "_SECRET_ACCESS_KEY")):
            text = text.replace(value, "***")
    return text


def _short_error(e: Exception) -> str:
    """For the DynamoDB `error` attribute. Only our own setup messages are included; other
    exception texts may hold paths or request data."""
    name = type(e).__name__
    return f"{name}: {str(e)[:200]}" if type(e) in (ValueError, RuntimeError) else name


def _write_json(storage: Storage, key: str, data: dict) -> None:
    storage.local_path(key).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _publish(cfg: Config, storage: Storage, report: dict, debug: dict, error: str | None = None) -> dict:
    """Writes report.json + debug.json, uploads them and records the final status."""
    prefix = cfg.report_prefix
    _write_json(storage, f"{prefix}/report.json", report)
    _write_json(storage, f"{prefix}/debug.json", debug)
    try:
        storage.upload_prefix(prefix)
    except Exception as e:  # noqa: BLE001
        log.exception("upload failed")
        report.update(status="FAILED", uxScore=0)
        _write_json(storage, f"{prefix}/report.json", report)
        storage.set_status("FAILED", error=f"upload failed: {type(e).__name__}")  # no reportKey: it is not there
        return report
    extra = {"error": error or "run failed, see debug.json"} if report["status"] == "FAILED" else {}
    storage.set_status(report["status"], uxScore=report["uxScore"], reportKey=f"{prefix}/report.json", **extra)
    return report


def run(cfg: Config) -> dict:
    """One persona run. Returns the report; raises only if job id / persona cannot be used as keys."""
    storage = Storage(cfg)
    try:
        cfg.validate()
        persona = get_persona(cfg.persona)
        llm = make_llm(cfg)
    except Exception as e:  # noqa: BLE001 - bad config, missing API key
        if not cfg.ids_usable:
            raise
        log.error("setup failed: %s", e)
        report = build_report(cfg.job_id, cfg.persona, "FAILED", 0, failure_summary(cfg.resolved_language),
                              [], video_available=False)
        return _publish(cfg, storage, report, {"stopReason": f"setup failed: {_short_error(e)}"}, _short_error(e))
    prefix = cfg.report_prefix
    lang = cfg.resolved_language
    allowed = {h.strip() for h in cfg.allowed_hosts.split(",") if h.strip()} or {urlparse(cfg.url).hostname}

    log.info("job=%s persona=%s viewport=%s llm=%s url=%s", cfg.job_id, persona.id, cfg.viewport, llm.name, cfg.url)
    storage.set_status("RUNNING")
    t0 = time.monotonic()
    summary_deadline = t0 + cfg.max_runtime_s
    step_deadline = summary_deadline - min(SUMMARY_RESERVE_S, cfg.max_runtime_s // 4)
    llm.deadline = step_deadline
    guard = LoopGuard(cfg.loop_repeat_limit)
    decisions: list[dict] = []  # internal records (contract fields + result/url/elements)
    stop_reason, goal_achieved, status = "max steps reached", False, "COMPLETED"

    session = BrowserSession(cfg.viewport, storage.local_path(f"{prefix}/_video_tmp/x").parent,
                             headless=cfg.headless, chromium_path=cfg.chromium_path, allowed_hosts=allowed)
    video_ok = False
    obs = {"mode": cfg.observation_mode, "imageMaxWidth": cfg.image_max_width,
           "pngBytes": 0, "imageBytesSent": 0, "promptChars": 0}
    sent_images: dict[int, tuple[bytes, str]] = {}
    try:
        session.__enter__()
        session.goto(cfg.url)
        for n in range(1, cfg.max_steps + 1):
            if time.monotonic() > step_deadline - MIN_CALL_S:
                stop_reason = f"runtime budget {cfg.max_runtime_s}s used up"
                break
            shot = storage.local_path(f"{prefix}/step_{n}.png")
            elements = session.mark_and_screenshot(shot)
            state = session.state_fingerprint()
            png = shot.read_bytes()
            img, mime = prepare_image(png, cfg.image_max_width)  # small JPEG for the model; report keeps the PNG
            sent_images[n] = (img, mime)
            ctx = StepContext(persona=persona, goal=cfg.goal, language=lang, step_number=n,
                              max_steps=cfg.max_steps, url=session.url, title=session.title(),
                              elements=elements, image=img if cfg.observation_mode == "hybrid" else None,
                              image_mime=mime, history=decisions, warning=guard.warning(state))
            obs["pngBytes"] += len(png)
            obs["imageBytesSent"] += len(ctx.image or b"")
            obs["promptChars"] += len(user_prompt(ctx))
            try:
                d = llm.decide(ctx)
            except Exception as e:  # noqa: BLE001
                log.error("LLM call failed at step %d\n%s", n, _redact(traceback.format_exc()))
                stop_reason = _redact(f"LLM error: {e}")
                shot.unlink(missing_ok=True)
                if not decisions:
                    status = "FAILED"
                break

            d.update(stepNumber=n, url=session.url, state=state)
            action = d["action"]
            log.info("step %d: %s #%s [%s] %s", n, action["type"], action.get("elementId"),
                     d["frictionSeverity"], d["thought"][:120])

            if action["type"] in ("done", "give_up") or d["goalAchieved"]:
                d["result"] = action["type"]
                decisions.append(d)
                goal_achieved = d["goalAchieved"] or action["type"] == "done"
                stop_reason = "goal reached" if goal_achieved else "persona gave up"
                break

            ok = True
            try:
                d["result"] = session.perform(action)
            except ActionError as e:
                ok, d["result"] = False, f"failed: {e}"
            except Exception as e:  # noqa: BLE001 - Playwright timeouts etc.
                ok, d["result"] = False, f"failed: {type(e).__name__}: {str(e).splitlines()[0][:150]}"
            decisions.append(d)

            reason = guard.observe(state, action, ok)
            if reason:
                stop_reason = f"loop detected: {reason}"
                break
            if n < cfg.max_steps:
                time.sleep(random.uniform(cfg.step_delay_min, cfg.step_delay_max))  # rate limit (mandatory)
    except Exception as e:  # noqa: BLE001 - e.g. site unreachable
        log.error("run crashed\n%s", _redact(traceback.format_exc()))
        stop_reason, status = _redact(f"crash: {type(e).__name__}: {e}"), "FAILED"
    finally:
        try:
            video_ok = session.close(storage.local_path(f"{prefix}/session.webm")) is not None
        except Exception:  # noqa: BLE001
            log.exception("closing browser failed")
        tmp = storage.local_root / prefix / "_video_tmp"
        if tmp.exists():
            for f in tmp.iterdir():
                f.unlink()
            tmp.rmdir()

    steps = [contract_step(prefix, d["stepNumber"], d) for d in decisions]
    # The stronger summary model re-checks the steps that had friction (or the last ones) and may correct them.
    flagged = [st["stepNumber"] for st in steps if st["frictionSeverity"] != "LOW"] or [st["stepNumber"] for st in steps]
    review = [] if cfg.observation_mode == "text" else \
        [(n, *sent_images[n]) for n in flagged[-cfg.summary_images:] if n in sent_images] if cfg.summary_images else []
    # stop_reason may hold exception text, so it never goes into the report
    fallback = failure_summary(lang) if status == "FAILED" else no_summary(lang)
    s = {"summary": fallback, "uxScore": None, "stepCritiques": []}
    llm.deadline = summary_deadline
    if steps and summary_deadline - time.monotonic() >= MIN_CALL_S:
        try:
            s = llm.summarize(persona, cfg.goal, lang, steps, goal_achieved, images=review)
        except Exception as e:  # noqa: BLE001
            log.warning("summary call failed: %s", _redact(str(e)))
    elif steps:
        log.warning("runtime budget used up: skipping the LLM summary")
        stop_reason += "; summary skipped, runtime budget used up"
    merge_critiques(steps, s.get("stepCritiques"))
    f_score = formula_score(steps, goal_achieved)  # after corrections
    ux = blended_score(f_score, s["uxScore"]) if status == "COMPLETED" else 0

    report = build_report(cfg.job_id, persona.id, status, ux, s["summary"], steps, video_available=video_ok)
    problems = validate_report(report)
    if problems:
        log.warning("report contract problems: %s", problems)

    debug = {"stopReason": stop_reason, "goalAchieved": goal_achieved, "formulaScore": f_score,
             "llmScore": s["uxScore"], "llm": llm.name, "durationSec": round(time.monotonic() - t0, 1),
             "observation": {**obs, "summaryImages": len(review)}, "usage": llm.usage,
             "steps": [{k: d.get(k) for k in ("stepNumber", "url", "state", "result")} for d in decisions]}
    report = _publish(cfg, storage, report, debug)
    log.info("done: status=%s uxScore=%s stop=%s (%.1fs)", report["status"], report["uxScore"], stop_reason,
             debug["durationSec"])
    return report
