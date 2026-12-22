"""The agent loop: screenshot with Set-of-Mark -> LLM decides -> act -> sleep -> repeat."""
from __future__ import annotations

import json
import logging
import os
import random
import re
import time
import traceback
from urllib.parse import quote, quote_plus, urlparse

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
#   150 .. 180  close the browser (video), write and upload the report, final status: 30 s.
# Worst case: a decision arrives at 125 s and its action is slow and leaves the site (read href 10 s +
# click 5 s + settle 3 s + go back 10 s + settle 3 s + sleep 3 s), ending at 159 s. The summary is then
# skipped and 21 s remain. "Settle" is browser.SETTLE_CAP_MS.
# The LLM limits are wall-clock: llm.wall_clock abandons a call still running at its deadline (a reply that
# trickles in passes every socket timeout); a deadline under 1 s away is waited for 1 s.
# Not bounded here: video flush and upload time, and container start-up.
SUMMARY_RESERVE_S = 25
STATUS_GRACE_S = 20  # status write retries may start until this long after MAX_RUNTIME_SECONDS


class StatusNotRecorded(RuntimeError):
    """The run finished, but its final status could not be written to the jobs table."""

    def __init__(self, report: dict):
        super().__init__("final status not written to the jobs table")
        self.report = report


def _redact(text: str) -> str:
    """Removes secret env values from text that goes to logs or debug.json."""
    forms = set()
    for name, value in os.environ.items():
        if value and len(value) > 7 and name.endswith(("_API_KEY", "_TOKEN", "_SECRET_ACCESS_KEY")):
            for v in (value, value.strip()):  # as set, as sent, and as error messages may escape it
                forms |= {v, repr(v)[1:-1], repr(v.encode("utf-8", "replace"))[2:-1],
                          quote(v, safe=""), quote_plus(v)}
    for form in sorted(forms, key=len, reverse=True):
        if len(form) > 7:
            text = text.replace(form, "***")
    return text


def _short_error(e: Exception) -> str:
    """One line for the final log, debug stopReason and the DynamoDB `error` attribute: type plus
    first message line, at most 200 characters, without secrets or local paths."""
    first = (_redact(str(e)).strip().splitlines() or [""])[0]  # redact first: a key may hold a newline
    first = re.sub(r"(?<![\w:/.])/(?:[^/\s'\"]+/)+[^/\s'\"]*", "<path>", first)
    return f"{type(e).__name__}: {first}"[:200]


def _write_json(storage: Storage, key: str, data: dict) -> None:
    storage.local_path(key).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8",
                                       errors="replace")  # page or error text may hold lone surrogates


def _publish(cfg: Config, storage: Storage, report: dict, debug: dict, error: str | None = None) -> dict:
    """Writes report.json + debug.json, uploads them and records the final status."""
    prefix = cfg.report_prefix
    _write_json(storage, f"{prefix}/report.json", report)
    _write_json(storage, f"{prefix}/debug.json", debug)
    try:
        storage.upload_prefix(prefix)
    except Exception as e:  # noqa: BLE001
        log.error("upload failed\n%s", _redact(traceback.format_exc()))
        reason = f"upload failed: {_short_error(e)}"[:200]
        report.update(status="FAILED", uxScore=0, summary=failure_summary(cfg.resolved_language))
        debug.update(stopReason=reason, errorDetail=_redact(traceback.format_exc()))
        _write_json(storage, f"{prefix}/report.json", report)
        _write_json(storage, f"{prefix}/debug.json", debug)
        storage.set_status("FAILED", error=reason)  # no reportKey: it is not there
        return report
    extra = {"error": error or "run failed, see debug.json"} if report["status"] == "FAILED" else {}
    storage.set_status(report["status"], uxScore=report["uxScore"], reportKey=f"{prefix}/report.json", **extra)
    return report


def _abort(cfg: Config, storage: Storage, e: Exception) -> dict:
    """Last resort after an unexpected error: keep what can be saved and never leave the row RUNNING.
    The report may be impossible to write (unwritable OUTPUT_DIR); the status is still set."""
    log.error("run aborted\n%s", _redact(traceback.format_exc()))
    reason = f"crash: {_short_error(e)}"[:200]
    prefix = cfg.report_prefix
    report = {"jobId": cfg.job_id, "personaId": cfg.persona, "status": "FAILED", "uxScore": 0,
              "videoKey": None, "summary": failure_summary(cfg.resolved_language), "steps": []}
    extra = {"error": reason}
    try:
        _write_json(storage, f"{prefix}/report.json", report)
        _write_json(storage, f"{prefix}/debug.json", {"stopReason": reason,
                                                     "errorDetail": _redact(traceback.format_exc())})
        if storage.upload_prefix(prefix):
            extra["reportKey"] = f"{prefix}/report.json"
    except Exception:  # noqa: BLE001
        log.error("could not save the failure report\n%s", _redact(traceback.format_exc()))
    storage.set_status("FAILED", uxScore=0, **extra)
    return report


def run(cfg: Config) -> dict:
    """One persona run. Returns the report. Raises StatusNotRecorded if the final status could not be
    written, and other errors only if job id or persona is empty."""
    storage = Storage(cfg)
    if isinstance(cfg.max_runtime_s, int):
        storage.retry_until = time.monotonic() + max(cfg.max_runtime_s, 0) + STATUS_GRACE_S
    try:
        report = _run(cfg, storage)
    except Exception as e:  # noqa: BLE001
        if not cfg.ids_usable:
            raise
        report = _abort(cfg, storage, e)
    if storage.final_status_lost:
        raise StatusNotRecorded(report)
    return report


def _run(cfg: Config, storage: Storage) -> dict:
    try:
        cfg.validate()
        persona = get_persona(cfg.persona)
        llm = make_llm(cfg)
    except Exception as e:  # noqa: BLE001 - bad config, missing API key
        if not (cfg.job_id and cfg.persona):
            raise
        detail = _redact(traceback.format_exc())
        log.error("setup failed\n%s", detail)
        reason = f"setup failed: {_short_error(e)}"[:200]
        report = build_report(cfg.job_id, cfg.persona, "FAILED", 0, failure_summary(cfg.resolved_language),
                              [], video_available=False)
        if not cfg.ids_usable:  # not safe in paths or S3 keys, but still the DynamoDB key of the row
            storage.set_status("FAILED", error=reason)
            return report
        report = _publish(cfg, storage, report, {"stopReason": reason, "errorDetail": detail}, reason)
        log.info("done: status=FAILED stop=%s", reason)
        return report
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

    error_detail = None  # full traceback, for debug.json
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
                error_detail = _redact(traceback.format_exc())
                log.error("LLM call failed at step %d\n%s", n, error_detail)
                stop_reason = f"LLM error: {_short_error(e)}"[:200]
                shot.unlink(missing_ok=True)
                if not decisions:
                    status = "FAILED"
                break

            d.update(stepNumber=n, url=session.url, state=state)
            d["label"] = next((e.get("text") for e in elements if e["id"] == d["action"].get("elementId")), None)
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
        error_detail = _redact(traceback.format_exc())
        log.error("run crashed\n%s", error_detail)
        stop_reason, status = f"crash: {_short_error(e)}"[:200], "FAILED"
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

    if not decisions and status != "FAILED":
        status = "FAILED"  # nothing was tried, so there is nothing to score
    steps = [contract_step(prefix, d["stepNumber"], d) for d in decisions]
    # The stronger summary model re-checks the steps that had friction (or the last ones) and may correct them.
    flagged = [st["stepNumber"] for st in steps if st["frictionSeverity"] != "LOW"] or [st["stepNumber"] for st in steps]
    review = [] if cfg.observation_mode == "text" else \
        [(n, *sent_images[n]) for n in flagged[-cfg.summary_images:] if n in sent_images] if cfg.summary_images else []
    # stop_reason may hold exception text, so it never goes into the report
    fallback = failure_summary(lang) if status == "FAILED" else no_summary(lang)
    s = {"summary": fallback, "uxScore": None, "stepCritiques": []}
    llm.deadline = summary_deadline
    if status == "FAILED":
        pass  # the report says the run failed; nothing to summarize
    elif steps and summary_deadline - time.monotonic() >= MIN_CALL_S:
        try:
            s = llm.summarize(persona, cfg.goal, lang, steps, goal_achieved, images=review)
            s["summary"] = s["summary"] or fallback
        except Exception as e:  # noqa: BLE001
            log.warning("summary call failed: %s", _short_error(e))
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
    if error_detail:
        debug["errorDetail"] = error_detail
    report = _publish(cfg, storage, report, debug, stop_reason)
    log.info("done: status=%s uxScore=%s stop=%s (%.1fs)", report["status"], report["uxScore"], stop_reason,
             debug["durationSec"])
    return report
