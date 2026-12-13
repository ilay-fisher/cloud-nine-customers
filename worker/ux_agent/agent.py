"""The agent loop: screenshot with Set-of-Mark -> LLM decides -> act -> sleep -> repeat."""
from __future__ import annotations

import json
import logging
import random
import time
from urllib.parse import urlparse

from .browser import ActionError, BrowserSession
from .config import Config
from .llm import StepContext, make_llm, user_prompt
from .loop_guard import LoopGuard
from .observation import prepare_image
from .personas import get_persona
from .report import blended_score, build_report, contract_step, formula_score, merge_critiques, validate_report
from .storage import Storage

log = logging.getLogger(__name__)


def run(cfg: Config) -> dict:
    cfg.validate()
    persona = get_persona(cfg.persona)
    llm = make_llm(cfg)
    storage = Storage(cfg)
    prefix = cfg.report_prefix
    lang = cfg.resolved_language
    allowed = {h.strip() for h in cfg.allowed_hosts.split(",") if h.strip()} or {urlparse(cfg.url).hostname}

    log.info("job=%s persona=%s viewport=%s llm=%s url=%s", cfg.job_id, persona.id, cfg.viewport, llm.name, cfg.url)
    storage.set_status("RUNNING")
    t0 = time.monotonic()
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
            if time.monotonic() - t0 > cfg.max_runtime_s:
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
                log.exception("LLM call failed at step %d", n)
                stop_reason = f"LLM error: {e}"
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
        log.exception("run crashed")
        stop_reason, status = f"crash: {type(e).__name__}: {e}", "FAILED"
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
    try:
        s = llm.summarize(persona, cfg.goal, lang, steps, goal_achieved, images=review) if steps \
            else {"summary": stop_reason, "uxScore": None, "stepCritiques": []}
    except Exception as e:  # noqa: BLE001
        log.warning("summary call failed: %s", e)
        s = {"summary": stop_reason, "uxScore": None, "stepCritiques": []}
    merge_critiques(steps, s.get("stepCritiques"))
    f_score = formula_score(steps, goal_achieved)  # after corrections
    ux = blended_score(f_score, s["uxScore"]) if status == "COMPLETED" else 0

    report = build_report(cfg.job_id, persona.id, status, ux, s["summary"], steps, video_available=video_ok)
    problems = validate_report(report)
    if problems:
        log.warning("report contract problems: %s", problems)

    storage.local_path(f"{prefix}/report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    debug = {"stopReason": stop_reason, "goalAchieved": goal_achieved, "formulaScore": f_score,
             "llmScore": s["uxScore"], "llm": llm.name, "durationSec": round(time.monotonic() - t0, 1),
             "observation": {**obs, "summaryImages": len(review)}, "usage": llm.usage,
             "steps": [{k: d.get(k) for k in ("stepNumber", "url", "state", "result")} for d in decisions]}
    storage.local_path(f"{prefix}/debug.json").write_text(json.dumps(debug, ensure_ascii=False, indent=2), encoding="utf-8")

    storage.upload_prefix(prefix)
    storage.set_status(status, uxScore=ux, reportKey=f"{prefix}/report.json")
    log.info("done: status=%s uxScore=%s stop=%s (%.1fs)", status, ux, stop_reason, debug["durationSec"])
    return report
