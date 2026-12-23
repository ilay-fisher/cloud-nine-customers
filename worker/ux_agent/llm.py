"""LLM layer. One interface, several providers:
  * anthropic - Claude API with structured output (anthropic_llm.py)
  * gemini  - Google Gemini API, structured JSON output (production/PoC; Bedrock is not in the student lab)
  * bedrock - Amazon Bedrock Converse API with forced tool use (kept in case Bedrock becomes available)
  * openai  - any OpenAI-compatible endpoint
  * mock    - deterministic heuristic, no network; runs the whole loop locally for free
  * handoff - pauses each step and waits for a decision file written by an outside reasoner
              (Claude in a dev session, until the team has an API key). Local use only.
"""
from __future__ import annotations

import base64
import functools
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from .observation import compact_history, format_elements
from .personas import Persona
from .report import ELEMENT_ACTIONS, NO_ELEMENT_ACTIONS, VALUE_ACTIONS

log = logging.getLogger(__name__)

SEVERITIES = ["HIGH", "MEDIUM", "LOW"]
ACTION_TYPES = ["click", "type", "select", "scroll", "back", "done", "give_up"]

STEP_TOOL = {
    "name": "record_step",
    "description": "Record what the persona sees and thinks on this screen and the single next action.",
    "schema": {
        "type": "object",
        "properties": {
            "thought": {"type": "string", "description": "First-person think-aloud of the persona about this screen (1-3 sentences)."},
            "action": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ACTION_TYPES},
                    "elementId": {"type": ["integer", "null"], "description": "Number of the marked element. Required for click/type/select."},
                    "value": {"type": "string", "description": "Text to type, option to select, or 'up'/'down' for scroll."},
                },
                "required": ["type"],
            },
            "frictionSeverity": {"type": "string", "enum": SEVERITIES, "description": "How much friction this screen caused the persona."},
            "issueDescription": {"type": "string", "description": "The UX problem on this screen, or empty if none."},
            "recommendation": {"type": "string", "description": "Concrete fix for the problem, or empty if none."},
            "goalAchieved": {"type": "boolean", "description": "True only when the goal is visibly completed on this screen."},
        },
        "required": ["thought", "action", "frictionSeverity", "issueDescription", "recommendation", "goalAchieved"],
    },
}

SUMMARY_TOOL = {
    "name": "record_summary",
    "description": "Summarize the whole session from the persona's point of view.",
    "schema": {
        "type": "object",
        "properties": {
            "summary": {"type": "string", "description": "2-3 sentences: main friction points and whether the goal was reached."},
            "uxScore": {"type": "integer", "minimum": 0, "maximum": 100, "description": "Overall UX score for this persona."},
            "stepCritiques": {
                "type": "array",
                "description": "Only for steps whose friction you would rate differently after seeing the whole session.",
                "items": {"type": "object", "properties": {
                    "stepNumber": {"type": "integer"},
                    "frictionSeverity": {"type": "string", "enum": SEVERITIES},
                    "issueDescription": {"type": "string"},
                    "recommendation": {"type": "string"}},
                    "required": ["stepNumber", "frictionSeverity", "issueDescription", "recommendation"]},
            },
        },
        "required": ["summary", "uxScore"],
    },
}


@dataclass
class StepContext:
    persona: Persona
    goal: str
    language: str              # "he" | "en"
    step_number: int
    max_steps: int
    url: str
    title: str
    elements: list[dict]
    image: bytes | None            # what the model sees (downscaled JPEG, or None in text-only mode)
    history: list[dict] = field(default_factory=list)  # previous steps (thought/action/result)
    warning: str | None = None  # e.g. loop warning from the guard
    image_mime: str = "image/png"


# ---------------------------------------------------------------- prompts
def system_prompt(persona: Persona, language: str, screenshot: bool = True) -> str:
    """screenshot=False (OBSERVATION_MODE=text): the model only gets the element list."""
    sees = ("You see a screenshot where every interactive element has a coloured box with a number. "
            "These coloured boxes and number tags are added by the test tool and are not part of the website. "
            "Never describe or judge their colour, their look, or anything they cover: "
            "the element's own colours are what is inside the box. "
            if screenshot else
            "You get no screenshot, only a numbered list of the interactive elements on the page. ")
    lang = "Hebrew" if language == "he" else "English"
    return (
        f"You are role-playing a real website visitor in a usability test.\n"
        f"Persona: {persona.id}. {persona.description}\nHow you browse: {persona.behaviour}\n"
        f"You are especially bothered by: {persona.friction_sensitivity}.\n"
        f"{sees}"
        f"You may only act on numbered elements. Choose exactly ONE action per turn.\n"
        f"Rules: stay in character; judge the UX honestly from this persona's view; "
        f"use 'done' only when the goal is visibly completed; use 'give_up' if this persona would realistically quit "
        f"(roughly after {persona.patience_steps} frustrating steps); do not repeat an action that already failed.\n"
        f"Write thought, issueDescription and recommendation in {lang}. Always answer by calling the tool."
    )


def user_prompt(ctx: StepContext) -> str:
    parts = [
        f"GOAL: {ctx.goal}",
        f"Step {ctx.step_number} of max {ctx.max_steps}. Page: {ctx.title} ({ctx.url})",
        f"Previous steps:\n{compact_history(ctx.history)}",
        f"Marked elements (hints come from computed styles):\n{format_elements(ctx.elements)}",
    ]
    if ctx.warning:
        parts.append(f"WARNING: {ctx.warning}")
    parts.append("Look at the screenshot and call record_step." if ctx.image
                 else "No screenshot this step: judge from the element list and hints, then call record_step.")
    return "\n\n".join(parts)


def _clean(v):
    """Model text with lone surrogates cannot be written as UTF-8; replace them in any JSON value."""
    if isinstance(v, str):
        return v.encode("utf-8", "replace").decode("utf-8")
    if isinstance(v, dict):
        return {_clean(k): _clean(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_clean(x) for x in v]
    return v


def api_key(name: str) -> str:
    """The secret from the environment without surrounding whitespace. A key that could not go into an
    HTTP header is refused here, with a message that does not contain it."""
    key = os.environ.get(name, "").strip()
    if not key:
        raise RuntimeError(f"{name} is not set")
    if not (key.isascii() and key.isprintable()) or " " in key:
        raise ValueError(f"{name} contains whitespace, control or non-ASCII characters")
    return key


def normalize_step(raw: dict) -> dict:
    """Make the model output safe to use: fill defaults, clamp enums."""
    raw = _clean(raw)
    if not isinstance(raw, dict):
        raise ValueError("model reply is not an object with an action")
    action = raw.get("action") or {}
    if isinstance(action, str):  # some models flatten it
        action = {"type": action}
    if not isinstance(action, dict):
        raise ValueError("model returned an action that is not an object")
    a_type = str(action.get("type") or "").strip().lower()
    if a_type not in ACTION_TYPES:
        a_type = "give_up"
    eid = action.get("elementId")
    try:
        eid = int(eid) if eid is not None and eid != "" else None
    except (TypeError, ValueError, OverflowError):
        eid = None
    value = str(action.get("value") or "") if a_type in VALUE_ACTIONS else ""
    if a_type == "scroll":
        value = "up" if value.strip().lower() == "up" else "down"
    if a_type in NO_ELEMENT_ACTIONS:
        eid = None
    elif eid is None and a_type in ELEMENT_ACTIONS:
        raise ValueError(f"model returned {a_type} without a usable elementId")
    sev = str(raw.get("frictionSeverity", "LOW")).strip().upper()
    return {
        "thought": str(raw.get("thought") or "").strip(),
        "action": {"type": a_type, "elementId": eid, "value": value},
        "frictionSeverity": sev if sev in SEVERITIES else "LOW",
        "issueDescription": str(raw.get("issueDescription", "") or ""),
        "recommendation": str(raw.get("recommendation", "") or ""),
        "goalAchieved": str(raw.get("goalAchieved")).strip().lower() == "true",  # not bool("false")
    }


def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("model returned no JSON")
    return json.loads(m.group(0))


# ---------------------------------------------------------------- providers
def _clamp_score(v) -> int:
    try:
        return max(0, min(100, int(v)))
    except (TypeError, ValueError, OverflowError):
        return 50


MIN_CALL_S = 5  # do not start a request that has less time than this


class DeadlineExceeded(TimeoutError):
    """The runtime budget leaves no time for another LLM request or retry."""


def wall_clock(call):
    """Bounds a provider call, retries included, by the deadline in wall-clock time. Socket timeouts
    are per read, so a reply that trickles in never trips them. The call runs in a daemon thread that
    is abandoned at the deadline; it cannot keep the process alive. Never use it for Playwright."""
    @functools.wraps(call)
    def bounded(self, *args, **kwargs):
        if self.deadline is None:
            return call(self, *args, **kwargs)
        done, box = threading.Event(), {}

        def work():
            try:
                box["result"] = call(self, *args, **kwargs)
            except BaseException as e:  # noqa: BLE001 - re-raised in the caller
                box["error"] = e
            finally:
                done.set()

        limit = max(self.deadline - time.monotonic(), 1.0)  # too late: the call itself refuses
        threading.Thread(target=work, daemon=True).start()
        if not done.wait(limit):
            raise DeadlineExceeded("LLM call did not finish before the deadline")
        if "error" in box:
            raise box["error"]
        return box["result"]
    return bounded


class LLM:
    name = "base"
    deadline: float | None = None  # time.monotonic() value set by the agent; no request may run past it

    def __init__(self):
        self.usage = {"calls": 0, "inputTokens": 0, "outputTokens": 0}

    def _timeout(self, cap: float) -> float:
        """Request timeout: the provider's own cap, shortened to the time left before the deadline."""
        if self.deadline is None:
            return cap
        left = self.deadline - time.monotonic()
        if left < MIN_CALL_S:
            raise DeadlineExceeded("no time left for an LLM request")
        return min(cap, left)

    def _backoff(self, wait: float) -> None:
        """Sleeps before a retry, unless the retry could not start before the deadline."""
        if self.deadline is not None and wait + MIN_CALL_S > self.deadline - time.monotonic():
            raise DeadlineExceeded("no time left to retry the LLM request")
        time.sleep(wait)

    def _count(self, inp, out):
        self.usage["calls"] += 1
        self.usage["inputTokens"] += int(inp or 0)
        self.usage["outputTokens"] += int(out or 0)

    def decide(self, ctx: StepContext) -> dict:
        raise NotImplementedError

    def summarize(self, persona: Persona, goal: str, language: str, steps: list[dict], goal_achieved: bool,
                  images: list | None = None) -> dict:
        """images: [(stepNumber, bytes, mime)] for the steps worth a second look."""
        raise NotImplementedError

    @staticmethod
    def _summary_out(out: dict) -> dict:
        out = _clean(out)
        crit = out.get("stepCritiques")
        crit = crit if isinstance(crit, list) else []
        return {"summary": str(out.get("summary") or "").strip(), "uxScore": _clamp_score(out.get("uxScore")),
                "stepCritiques": [c for c in crit if isinstance(c, dict)]}

    def _summary_prompt(self, goal, steps, goal_achieved):
        lines = [f"{s['stepNumber']}. [{s['frictionSeverity']}] {s['thought']} | issue: {s['issueDescription']}" for s in steps]
        return (f"GOAL: {goal}\nGoal reached: {goal_achieved}\nSteps:\n" + "\n".join(lines) +
                "\n\nYou are the senior UX reviewer for this session. Attached screenshots (if any) are the steps "
                "flagged with friction, labelled by step number. Correct any step's severity/issue/recommendation in "
                "stepCritiques if needed. Score 0-100 where 100 = effortless, 0 = impossible. Call record_summary.")


class BedrockLLM(LLM):
    name = "bedrock"

    def __init__(self, model_id: str, region: str, summary_model_id: str | None = None):
        super().__init__()
        import boto3
        self.summary_model_id = summary_model_id or model_id
        from botocore.config import Config as BotoConfig
        self.model_id = model_id
        self.client = boto3.client("bedrock-runtime", region_name=region,
                                   config=BotoConfig(retries={"total_max_attempts": 1}, connect_timeout=3,
                                                     read_timeout=20))

    @wall_clock
    def _call(self, system: str, content: list, tool: dict, model_id: str | None = None) -> dict:
        tool_config = {
            "tools": [{"toolSpec": {"name": tool["name"], "description": tool["description"],
                                    "inputSchema": {"json": tool["schema"]}}}],
            "toolChoice": {"tool": {"name": tool["name"]}},
        }
        kwargs = dict(modelId=model_id or self.model_id, system=[{"text": system}],
                      messages=[{"role": "user", "content": content}],
                      inferenceConfig={"maxTokens": 1000, "temperature": 0.2}, toolConfig=tool_config)
        self._timeout(20)  # raises if the deadline is too close
        try:
            resp = self.client.converse(**kwargs)
        except self.client.exceptions.ValidationException as e:
            # Some models do not support forcing a specific tool; fall back to "any tool".
            if "toolChoice" not in str(e) and "tool_choice" not in str(e):
                raise
            tool_config["toolChoice"] = {"any": {}}
            resp = self.client.converse(**kwargs)
        usage = resp.get("usage", {})
        self._count(usage.get("inputTokens"), usage.get("outputTokens"))
        for block in resp["output"]["message"]["content"]:
            if "toolUse" in block:
                return block["toolUse"]["input"]
        text = " ".join(b.get("text", "") for b in resp["output"]["message"]["content"])
        return _extract_json(text)

    def decide(self, ctx: StepContext) -> dict:
        content = [{"text": user_prompt(ctx)}]
        if ctx.image:
            content.append({"image": {"format": ctx.image_mime.split("/")[-1], "source": {"bytes": ctx.image}}})
        system = system_prompt(ctx.persona, ctx.language, bool(ctx.image))
        return normalize_step(self._call(system, content, STEP_TOOL))

    def summarize(self, persona, goal, language, steps, goal_achieved, images=None):
        content = [{"text": self._summary_prompt(goal, steps, goal_achieved)}]
        for n, data, mime in images or []:
            content += [{"text": f"Screenshot of step {n}:"},
                        {"image": {"format": mime.split("/")[-1], "source": {"bytes": data}}}]
        out = self._call(system_prompt(persona, language, bool(images)), content, SUMMARY_TOOL,
                         self.summary_model_id)
        return self._summary_out(out)


class OpenAICompatLLM(LLM):
    """Fallback: OpenAI, or any OpenAI-compatible API (Gemini, OpenRouter, Groq...). Key in OPENAI_API_KEY."""
    name = "openai"

    def __init__(self, base_url: str, model: str, summary_model: str | None = None):
        super().__init__()
        self.summary_model = summary_model or model
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.key = api_key("OPENAI_API_KEY")

    @wall_clock
    def _call(self, system: str, user_content: list, tool: dict, model: str | None = None) -> dict:
        body = {
            "model": model or self.model, "temperature": 0.2, "max_tokens": 1000,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_content}],
            "tools": [{"type": "function", "function": {"name": tool["name"], "description": tool["description"],
                                                         "parameters": tool["schema"]}}],
            "tool_choice": {"type": "function", "function": {"name": tool["name"]}},
        }
        req = urllib.request.Request(f"{self.base_url}/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=self._timeout(60)) as r:
                    data = json.loads(r.read())
                break
            except DeadlineExceeded:
                raise
            except Exception:  # noqa: BLE001
                if attempt == 2:
                    raise
                self._backoff(2 ** attempt)
        u = data.get("usage", {})
        self._count(u.get("prompt_tokens"), u.get("completion_tokens"))
        msg = data["choices"][0]["message"]
        if msg.get("tool_calls"):
            return json.loads(msg["tool_calls"][0]["function"]["arguments"])
        return _extract_json(msg.get("content", ""))

    def decide(self, ctx: StepContext) -> dict:
        content = [{"type": "text", "text": user_prompt(ctx)}]
        if ctx.image:
            img = base64.b64encode(ctx.image).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:{ctx.image_mime};base64,{img}"}})
        system = system_prompt(ctx.persona, ctx.language, bool(ctx.image))
        return normalize_step(self._call(system, content, STEP_TOOL))

    def summarize(self, persona, goal, language, steps, goal_achieved, images=None):
        content = [{"type": "text", "text": self._summary_prompt(goal, steps, goal_achieved)}]
        for n, data, mime in images or []:
            content += [{"type": "text", "text": f"Screenshot of step {n}:"},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(data).decode()}"}}]
        system = system_prompt(persona, language, bool(images))
        return self._summary_out(self._call(system, content, SUMMARY_TOOL, self.summary_model))


class GeminiLLM(LLM):
    """Google Gemini REST API with structured output (responseJsonSchema). Key in GEMINI_API_KEY.
    Retries 429/5xx with backoff (free tier is rate limited); if the model rejects the schema field,
    retries once in plain JSON mode with the schema written into the prompt."""
    name = "gemini"
    BASE = "https://generativelanguage.googleapis.com/v1beta"
    RETRY_CODES = {429, 500, 502, 503, 504}

    def __init__(self, model: str, base_url: str | None = None, summary_model: str | None = None):
        super().__init__()
        self.model = model
        self.summary_model = summary_model or model
        self.base_url = (base_url or self.BASE).rstrip("/")
        self.key = api_key("GEMINI_API_KEY")  # free key: https://aistudio.google.com/apikey

    def _post(self, body: dict, model: str) -> dict:
        req = urllib.request.Request(
            f"{self.base_url}/models/{model}:generateContent", data=json.dumps(body).encode(),
            headers={"x-goog-api-key": self.key, "Content-Type": "application/json"}, method="POST")
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=self._timeout(60)) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code not in self.RETRY_CODES or attempt == 3:
                    raise
                wait = 2 ** attempt * 2
                log.warning("gemini HTTP %s, retry in %ss", e.code, wait)
                self._backoff(wait)
        raise RuntimeError("unreachable")

    @wall_clock
    def _call(self, system: str, parts: list, tool: dict, model: str | None = None) -> dict:
        model = model or self.model
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4000,  # thinking counts too
                                 "responseMimeType": "application/json", "responseJsonSchema": tool["schema"]},
        }
        try:
            data = self._post(body, model)
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace") if hasattr(e, "read") else ""
            if e.code != 400 or "schema" not in (detail + str(e.msg)).lower():
                raise
            log.warning("model rejected responseJsonSchema; retrying with the schema in the prompt")
            body["generationConfig"].pop("responseJsonSchema")
            hint = f"Reply ONLY with a JSON object matching this JSON Schema:\n{json.dumps(tool['schema'])}\n\n"
            body["contents"][0]["parts"] = [{"text": hint + parts[0]["text"]}] + parts[1:]
            data = self._post(body, model)
        usage = data.get("usageMetadata", {})
        self._count(usage.get("promptTokenCount"),
                    # thinking is billed as output but reported separately
                    (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0))
        cands = data.get("candidates") or []
        if not cands:
            raise ValueError(f"gemini returned no candidates: {data.get('promptFeedback')}")
        if cands[0].get("finishReason") == "MAX_TOKENS":
            raise RuntimeError("gemini reply cut off (finishReason MAX_TOKENS)")
        text = "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []))
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return _extract_json(text)

    def decide(self, ctx: StepContext) -> dict:
        parts = [{"text": user_prompt(ctx)}]
        if ctx.image:
            parts.append({"inlineData": {"mimeType": ctx.image_mime, "data": base64.b64encode(ctx.image).decode()}})
        system = system_prompt(ctx.persona, ctx.language, bool(ctx.image))
        return normalize_step(self._call(system, parts, STEP_TOOL))

    def summarize(self, persona, goal, language, steps, goal_achieved, images=None):
        parts = [{"text": self._summary_prompt(goal, steps, goal_achieved)}]
        for n, data, mime in images or []:
            parts += [{"text": f"Screenshot of step {n}:"},
                      {"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}}]
        system = system_prompt(persona, language, bool(images))
        return self._summary_out(self._call(system, parts, SUMMARY_TOOL, self.summary_model))


class MockLLM(LLM):
    """No network. Walks a shop funnel by keyword matching on element labels, so the whole
    pipeline (SoM, actions, loop guard, video, report) can be tested for free."""
    name = "mock"
    FUNNEL = [  # later stages first: always take the furthest step available
        ("checkout", ["לתשלום", "מעבר לקופה", "checkout", "pay"], "MEDIUM",
         "כפתור המעבר לתשלום קשה לזיהוי", "להדגיש את כפתור התשלום בצבע בולט"),
        ("cart", ["לסל", "עגלה", "סל קניות", "cart"], "LOW", "", ""),
        ("add", ["הוסף לסל", "הוספה לסל", "add to cart", "buy", "קנה"], "LOW", "", ""),
        ("product", ["₪", "ש\"ח", "product", "מוצר"], "MEDIUM",
         "אין סינון מחיר גלוי ברשימת המוצרים", "להציג סרגל סינון מחיר בראש העמוד"),
    ]

    @staticmethod
    def _has_word(word: str, label: str) -> bool:
        """Whole words only ("קנה" is not in "התקנה"). A digit may touch the word, as in "69ש\"ח"."""
        word = word.lower()
        before = r"(?<![^\W\d])" if word[0].isalnum() else ""
        after = r"(?![^\W\d])" if word[-1].isalnum() else ""
        return re.search(before + re.escape(word) + after, label) is not None

    def __init__(self):
        super().__init__()
        self.tried: set[tuple[str, int]] = set()
        self.added = False  # do not go to cart/checkout before adding something
        self.scroll = "down"
        self.last_view = None  # what was on screen at the previous scroll
        self.searched_cart = False

    def decide(self, ctx: StepContext) -> dict:
        he = ctx.language == "he"
        if re.search(r"checkout|תשלום", ctx.url + ctx.title, re.I) and ctx.step_number > 1:
            return normalize_step({
                "thought": "הגעתי למסך התשלום, המטרה הושגה." if he else "I reached the checkout page.",
                "action": {"type": "done"}, "frictionSeverity": "LOW",
                "issueDescription": "", "recommendation": "", "goalAchieved": True})
        for stage, words, sev, issue, rec in self.FUNNEL:
            for e in ctx.elements:
                label = f"{e.get('text', '')} {e.get('href') or ''} {' '.join(e.get('prices') or [])}".lower()
                key = (ctx.url, e["id"])
                is_card = e.get("tag") == "a" and ("₪" in label or "product" in label)
                if stage == "add" and is_card:
                    continue
                if stage == "cart" and "cart" in ctx.url:  # the link to the page we are on
                    continue
                if key in self.tried or not any(self._has_word(w, label) for w in words):
                    continue
                if stage in ("cart", "checkout") and not self.added:
                    continue
                self.added = self.added or stage == "add"
                self.tried.add(key)
                return normalize_step({
                    "thought": (f"אני מחפש את השלב הבא ({stage}) ולוחץ על '{e['text']}'." if he
                                else f"Looking for the next step ({stage}); clicking '{e['text']}'."),
                    "action": {"type": "click", "elementId": e["id"]}, "frictionSeverity": sev,
                    "issueDescription": issue if he else "", "recommendation": rec if he else "",
                    "goalAchieved": False})
        direction = self._scroll_direction(ctx)
        down = direction == "down"
        return normalize_step({
            "thought": (f"לא מוצא מה ללחוץ, גולל {'למטה' if down else 'למעלה'}." if he
                        else f"Nothing obvious, scrolling {direction}."),
            "action": {"type": "scroll", "value": direction}, "frictionSeverity": "HIGH",
            "issueDescription": "הפעולה הבאה לא גלויה במסך" if he else "Next action not visible",
            "recommendation": "", "goalAchieved": False})

    def _scroll_direction(self, ctx: StepContext) -> str:
        """Down by default; turns around when the last scroll changed nothing. A single-page app can
        open the cart already scrolled past the checkout button, so there the search starts upwards."""
        view = (ctx.url, [(e.get("text"), e.get("bbox")) for e in ctx.elements])
        if "cart" in ctx.url and self.added and not self.searched_cart:
            self.scroll, self.searched_cart = "up", True
        elif view == self.last_view:
            self.scroll = "up" if self.scroll == "down" else "down"
        self.last_view = view
        return self.scroll

    def summarize(self, persona, goal, language, steps, goal_achieved, images=None):
        n = len(steps)
        if language == "he":
            s = f"הפרסונה {persona.name_he} {'הגיעה' if goal_achieved else 'לא הגיעה'} למטרה אחרי {n} צעדים (מצב mock)."
        else:
            s = f"Persona {persona.id} {'reached' if goal_achieved else 'did not reach'} the goal in {n} steps (mock mode)."
        return {"summary": s, "uxScore": 70 if goal_achieved else 35, "stepCritiques": []}


class HandoffLLM(LLM):
    """Writes step_N.prompt.txt (plus the screenshot as step_N.jpg / .png, named after its real
    format; no image in text mode) to a folder and waits for step_N.decision.json (same JSON as the
    record_step tool). The summary works the same way with summary.* and summary_step_N.* images.
    Write the decision to a temp name and rename it, so a half-written file is never read."""
    name = "handoff"
    IMAGE_EXT = {"image/png": ".png", "image/jpeg": ".jpg"}

    def __init__(self, directory, timeout_s: float = 600, poll_s: float = 0.5):
        super().__init__()
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.timeout_s, self.poll_s = timeout_s, poll_s

    def _save_image(self, stem: str, data: bytes | None, mime: str) -> Path | None:
        """Writes the image with a matching extension, removing leftovers of an earlier run."""
        for ext in self.IMAGE_EXT.values():
            (self.dir / f"{stem}{ext}").unlink(missing_ok=True)
        if not data:
            return None
        path = self.dir / f"{stem}{self.IMAGE_EXT.get(mime, '.bin')}"
        path.write_bytes(data)
        return path

    @staticmethod
    def _read_answer(path: Path) -> dict | None:
        """The decision object, or None while the file is missing, half-written or not a JSON object."""
        try:
            text = path.read_text(encoding="utf-8").strip()
            fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.S)
            out = json.loads(fence.group(1) if fence else text)
        except (OSError, ValueError):
            return None
        return out if isinstance(out, dict) else None

    def _ask(self, key: str, prompt: str, tool: dict) -> dict:
        prompt += (f"\n\nAnswer with one JSON object matching this JSON Schema:\n{json.dumps(tool['schema'])}\n"
                   f"Write it to a temporary name in {self.dir} first, then rename it to {key}.decision.json.")
        answer = self.dir / f"{key}.decision.json"
        answer.unlink(missing_ok=True)
        (self.dir / f"{key}.prompt.txt").write_text(prompt, encoding="utf-8")
        log.info("handoff: waiting for %s", answer)
        wait = self._timeout(self.timeout_s)
        end = time.monotonic() + wait
        while time.monotonic() < end:
            out = self._read_answer(answer)
            if out is not None:
                self._count(0, 0)  # no tokens to report, but the call happened
                return out
            time.sleep(self.poll_s)
        why = " (the file exists but is not a readable JSON object)" if answer.exists() else ""
        raise TimeoutError(f"no decision in {answer} after {wait:.0f}s{why}")

    def decide(self, ctx: StepContext) -> dict:
        key = f"step_{ctx.step_number}"
        shot = self._save_image(key, ctx.image, ctx.image_mime)
        prompt = (system_prompt(ctx.persona, ctx.language, bool(ctx.image)) + "\n\n" + user_prompt(ctx) +
                  (f"\n\nScreenshot: {shot}" if shot else ""))
        return normalize_step(self._ask(key, prompt, STEP_TOOL))

    def summarize(self, persona, goal, language, steps, goal_achieved, images=None):
        prompt = (system_prompt(persona, language, bool(images)) + "\n\n"
                  + self._summary_prompt(goal, steps, goal_achieved))
        for n, data, mime in images or []:
            prompt += f"\nScreenshot of step {n}: {self._save_image(f'summary_step_{n}', data, mime)}"
        return self._summary_out(self._ask("summary", prompt, SUMMARY_TOOL))


def make_llm(cfg) -> LLM:
    if cfg.llm_provider == "handoff":
        return HandoffLLM(cfg.resolved_handoff_dir, cfg.handoff_timeout_s)
    if cfg.llm_provider == "anthropic":
        from .anthropic_llm import AnthropicLLM
        return AnthropicLLM(cfg.anthropic_model, cfg.anthropic_summary_model)
    if cfg.llm_provider == "gemini":
        return GeminiLLM(cfg.gemini_model, summary_model=cfg.gemini_summary_model)
    if cfg.llm_provider == "bedrock":
        return BedrockLLM(cfg.bedrock_model_id, cfg.aws_region, cfg.bedrock_summary_model_id)
    if cfg.llm_provider == "openai":
        return OpenAICompatLLM(cfg.openai_base_url, cfg.openai_model, cfg.openai_summary_model)
    if cfg.llm_provider == "mock":
        return MockLLM()
    raise ValueError(f"unknown LLM_PROVIDER {cfg.llm_provider}")
