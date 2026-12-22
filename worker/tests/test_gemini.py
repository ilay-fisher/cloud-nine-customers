"""Gemini provider (the production/PoC LLM; Bedrock is not available in the student lab).
Written before the implementation. No network: urlopen is faked."""
import io
import json
import urllib.error

import pytest

from ux_agent import llm as llm_mod
from ux_agent.config import Config
from ux_agent.llm import GeminiLLM, StepContext, make_llm
from ux_agent.personas import get_persona

STEP = {"thought": "לא ברור איפה הסינון", "action": {"type": "click", "elementId": 4},
        "frictionSeverity": "HIGH", "issueDescription": "סינון מוסתר", "recommendation": "להציג סינון", "goalAchieved": False}


def _resp(payload):
    body = {"candidates": [{"content": {"parts": [{"text": json.dumps(payload, ensure_ascii=False)}]}}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5}}
    return io.BytesIO(json.dumps(body).encode())


def _http_error(code, msg="err"):
    return urllib.error.HTTPError("u", code, msg, {}, io.BytesIO(json.dumps({"error": {"message": msg}}).encode()))


@pytest.fixture
def ctx():
    return StepContext(get_persona("bargain_hunter"), "מצא מוצר", "he", 1, 10, "http://x/", "Shop",
                       [{"id": 4, "tag": "summary", "text": "אפשרויות נוספות", "href": None, "type": None}], b"\x89PNGfake")


@pytest.fixture
def fake_http(monkeypatch):
    calls, queue = [], []

    def urlopen(req, timeout=None):
        calls.append(req)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: None)
    return calls, queue


def test_requires_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        GeminiLLM("gemini-x")


def test_make_llm_selects_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    m = make_llm(Config())
    assert isinstance(m, GeminiLLM) and m.model == "gemini-test"


def test_request_shape_and_parsing(monkeypatch, ctx, fake_http):
    monkeypatch.setenv("GEMINI_API_KEY", "secret")
    calls, queue = fake_http
    queue.append(_resp(STEP))
    d = GeminiLLM("gemini-test").decide(ctx)

    assert d["action"] == {"type": "click", "elementId": 4, "value": ""}
    assert d["frictionSeverity"] == "HIGH"
    req = calls[0]
    assert req.full_url.endswith("/models/gemini-test:generateContent")
    assert req.get_header("X-goog-api-key") == "secret"          # key in header, never in the URL
    assert "secret" not in req.full_url
    body = json.loads(req.data)
    gc = body["generationConfig"]
    assert gc["responseMimeType"] == "application/json"
    assert gc["responseJsonSchema"]["required"][0] == "thought"     # structured output enforced
    parts = body["contents"][0]["parts"]
    assert parts[1]["inlineData"]["mimeType"] == "image/png" and parts[1]["inlineData"]["data"]
    assert "Hebrew" in body["systemInstruction"]["parts"][0]["text"]


def test_retries_rate_limit_then_succeeds(monkeypatch, ctx, fake_http):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    calls, queue = fake_http
    queue.extend([_http_error(429, "RESOURCE_EXHAUSTED"), _http_error(503), _resp(STEP)])
    assert GeminiLLM("m").decide(ctx)["action"]["elementId"] == 4
    assert len(calls) == 3


def test_falls_back_when_schema_rejected(monkeypatch, ctx, fake_http):
    """Older models reject responseJsonSchema: retry once with JSON mode + schema in the prompt."""
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    calls, queue = fake_http
    queue.extend([_http_error(400, "Invalid JSON payload: unknown name responseJsonSchema"), _resp(STEP)])
    GeminiLLM("m").decide(ctx)
    second = json.loads(calls[1].data)
    assert "responseJsonSchema" not in second["generationConfig"]
    assert "thought" in second["contents"][0]["parts"][0]["text"]


def test_bad_request_is_not_retried_forever(monkeypatch, ctx, fake_http):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    calls, queue = fake_http
    queue.extend([_http_error(403, "API key not valid")])
    with pytest.raises(urllib.error.HTTPError):
        GeminiLLM("m").decide(ctx)
    assert len(calls) == 1


def test_summary(monkeypatch, fake_http):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    calls, queue = fake_http
    queue.append(_resp({"summary": "קשה למצוא סינון", "uxScore": 140}))
    s = GeminiLLM("m").summarize(get_persona("non_tech_user"), "g", "he", [], False)
    assert s == {"summary": "קשה למצוא סינון", "uxScore": 100, "stepCritiques": []}  # clamped


def test_default_models(monkeypatch):
    for k in ("GEMINI_MODEL", "GEMINI_SUMMARY_MODEL"):
        monkeypatch.delenv(k, raising=False)
    cfg = Config()
    assert (cfg.gemini_model, cfg.gemini_summary_model) == ("gemini-3.5-flash-lite", "gemini-3.6-flash")


def test_output_budget_leaves_room_for_thinking(monkeypatch, ctx, fake_http):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    calls, queue = fake_http
    queue.append(_resp(STEP))
    GeminiLLM("m").decide(ctx)
    assert json.loads(calls[0].data)["generationConfig"]["maxOutputTokens"] == 4000


@pytest.mark.parametrize("parts", [[], [{"text": '{"thought": "cut'}]])
def test_truncated_reply_is_a_clear_error(monkeypatch, ctx, fake_http, parts):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    calls, queue = fake_http
    body = {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": parts}}]}
    queue.append(io.BytesIO(json.dumps(body).encode()))
    with pytest.raises(RuntimeError, match="MAX_TOKENS"):
        GeminiLLM("m").decide(ctx)
