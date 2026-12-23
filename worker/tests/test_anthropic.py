"""Claude API provider, with a fake HTTP transport under the real SDK. No network, dummy key."""
import base64
import json
import logging

import httpx2
import pytest

from ux_agent import anthropic_llm
from ux_agent.agent import run
from ux_agent.anthropic_llm import AnthropicLLM
from ux_agent.config import Config
from ux_agent.llm import STEP_TOOL, SUMMARY_TOOL, DeadlineExceeded, StepContext, make_llm
from ux_agent.personas import get_persona

KEY = "sk-ant-test-DUMMY-not-a-real-key"
STEP = {"thought": "t", "action": {"type": "click", "elementId": 4}, "frictionSeverity": "HIGH",
        "issueDescription": "i", "recommendation": "r", "goalAchieved": False}
SUMMARY = {"summary": "s", "uxScore": 140, "stepCritiques": []}


def message(payload, stop_reason="end_turn", blocks=None):
    content = blocks if blocks is not None else [
        {"type": "thinking", "thinking": "", "signature": "sig"},
        {"type": "text", "text": json.dumps(payload)}]
    return httpx2.Response(200, json={
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "content": content,
        "stop_reason": stop_reason, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 30}})


def api_error(status, kind, headers=None):
    return httpx2.Response(status, headers=headers,
                           json={"type": "error", "error": {"type": kind, "message": "nope"}})


@pytest.fixture
def api(monkeypatch):
    """Queue of responses; records the requests."""
    calls, queue = [], []

    def handler(request):
        calls.append(request)
        return queue.pop(0) if len(queue) > 1 else queue[0]

    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    monkeypatch.setattr(anthropic_llm, "TRANSPORT", httpx2.MockTransport(handler))
    return calls, queue


def ctx(image=b"\xff\xd8jpeg", mime="image/jpeg"):
    return StepContext(get_persona("non_tech_user"), "g", "he", 1, 10, "http://x/", "Shop",
                       [{"id": 4, "tag": "a", "text": "x", "href": None, "type": None}], image, image_mime=mime)


def objects(schema):
    if isinstance(schema, dict):
        if schema.get("type") == "object":
            yield schema
        for v in schema.values():
            yield from objects(v)


def test_request_shape(api):
    calls, queue = api
    queue.append(message(STEP))
    d = AnthropicLLM("claude-haiku-5-5").decide(ctx())
    assert d["action"] == {"type": "click", "elementId": 4, "value": ""} and d["frictionSeverity"] == "HIGH"
    req = calls[0]
    assert str(req.url) == "https://api.anthropic.com/v1/messages"
    # SDK versions differ in the auth header they use (x-api-key or Authorization: Bearer)
    assert req.headers.get("x-api-key", req.headers.get("authorization", "")).endswith(KEY)
    assert KEY not in str(req.url) and KEY.encode() not in req.content
    body = json.loads(req.content)
    assert set(body) == {"model", "max_tokens", "system", "messages", "output_config"}  # no temperature, tools...
    assert body["model"] == "claude-haiku-5-5" and body["max_tokens"] == 4000
    assert body["output_config"]["effort"] == "low"
    fmt = body["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    nested = list(objects(fmt["schema"]))
    assert len(nested) == 2 and all(o["additionalProperties"] is False and o["required"] for o in nested)
    assert fmt["schema"]["properties"]["action"]["properties"]["elementId"]["type"] == ["integer", "null"]
    assert [m["role"] for m in body["messages"]] == ["user"]  # no prefill
    image, text = body["messages"][0]["content"]
    assert image == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                 "data": base64.b64encode(b"\xff\xd8jpeg").decode()}}
    assert text["type"] == "text" and "GOAL: g" in text["text"]
    assert "Hebrew" in body["system"]


def test_text_mode_sends_only_text(api):
    calls, queue = api
    queue.append(message(STEP))
    AnthropicLLM("m").decide(ctx(image=None))
    assert [b["type"] for b in json.loads(calls[0].content)["messages"][0]["content"]] == ["text"]


def test_summary_uses_summary_model_with_images_and_no_numeric_limits(api):
    calls, queue = api
    queue.append(message(SUMMARY))
    s = AnthropicLLM("m", summary_model="big").summarize(
        get_persona("non_tech_user"), "g", "en", [], False,
        images=[(1, b"a", "image/jpeg"), (3, b"b", "image/png")])
    assert s == {"summary": "s", "uxScore": 100, "stepCritiques": []}
    body = json.loads(calls[0].content)
    assert body["model"] == "big"
    content = body["messages"][0]["content"]
    assert [b["type"] for b in content] == ["text", "image", "text", "image", "text"]
    assert content[0]["text"] == "Screenshot of step 1:" and content[3]["source"]["media_type"] == "image/png"
    schema = json.dumps(body["output_config"]["format"]["schema"])
    assert "minimum" not in schema and "maximum" not in schema and "0-100" in schema
    assert len(list(objects(body["output_config"]["format"]["schema"]))) == 2


def test_shared_tool_schemas_are_not_modified(api):
    calls, queue = api
    before = json.dumps([STEP_TOOL, SUMMARY_TOOL])
    queue.extend([message(STEP), message(SUMMARY)])
    m = AnthropicLLM("m")
    m.decide(ctx())
    m.summarize(get_persona("non_tech_user"), "g", "en", [], False)
    assert json.dumps([STEP_TOOL, SUMMARY_TOOL]) == before
    assert m.usage == {"calls": 2, "inputTokens": 200, "outputTokens": 60}


@pytest.mark.parametrize("stop_reason,blocks", [
    ("refusal", []),
    ("max_tokens", [{"type": "text", "text": '{"thought": "cut'}]),
    ("schema_enforcement_failed", []),
    ("end_turn", [{"type": "thinking", "thinking": "", "signature": "s"}]),  # no text block at all
])
def test_unusable_reply_raises_a_clear_error(api, stop_reason, blocks):
    _, queue = api
    queue.append(message(None, stop_reason, blocks))
    m = AnthropicLLM("m")
    with pytest.raises(RuntimeError, match=stop_reason):
        m.decide(ctx())
    assert m.usage["calls"] == 1  # billed even when unusable


def test_missing_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        AnthropicLLM("m")


def test_config_defaults_and_overrides(api, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    m = make_llm(Config())
    assert (m.name, m.model, m.summary_model) == ("anthropic", "claude-haiku-5-5", "claude-haiku-5-5")
    monkeypatch.setenv("ANTHROPIC_MODEL", "a")
    assert (make_llm(Config()).summary_model) == "a"
    monkeypatch.setenv("ANTHROPIC_SUMMARY_MODEL", "b")
    assert (make_llm(Config()).model, make_llm(Config()).summary_model) == ("a", "b")


def test_sdk_retries_server_errors(api):
    calls, queue = api
    queue.extend([api_error(529, "overloaded_error"), message(STEP)])
    assert AnthropicLLM("m").decide(ctx())["action"]["elementId"] == 4
    assert len(calls) == 2


def test_long_retry_after_is_not_waited_for(api):
    """The SDK would sleep for whatever retry-after says, past the runtime budget."""
    calls, queue = api
    queue.append(api_error(429, "rate_limit_error", headers={"retry-after": "120"}))
    with pytest.raises(Exception, match="429"):
        AnthropicLLM("m").decide(ctx())
    assert len(calls) == 1


@pytest.mark.parametrize("left", [6, 12, 25, 60, 125, 1800])
def test_timeouts_times_attempts_fit_the_deadline(api, monkeypatch, left):
    now = 1000.0
    monkeypatch.setattr(anthropic_llm.time, "monotonic", lambda: now)
    m = AnthropicLLM("m")
    m.deadline = now + left
    timeout, retries = m._budget()
    assert timeout > 0 and timeout * (retries + 1) + anthropic_llm.MAX_RETRY_WAIT_S * retries <= left
    assert retries == 2 or left < 60


def test_request_carries_the_capped_timeout(api, monkeypatch):
    calls, queue = api
    queue.append(message(STEP))
    monkeypatch.setattr(anthropic_llm.time, "monotonic", lambda: 1000.0)
    m = AnthropicLLM("m")
    m.deadline = 1025.0
    m.decide(ctx())
    assert calls[0].extensions["timeout"]["read"] == m._budget()[0]
    m.deadline = 1001.0
    with pytest.raises(DeadlineExceeded):
        m.decide(ctx())


def test_key_never_reaches_logs_report_or_debug(api, env, stub_url, monkeypatch, caplog):
    _, queue = api
    queue.append(api_error(401, "authentication_error"))
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    caplog.set_level(logging.DEBUG)
    cfg = Config(job_id="t-key", url=stub_url, persona="non_tech_user", max_steps=2)
    assert run(cfg)["status"] == "FAILED"
    assert KEY not in caplog.text
    for name in ("report.json", "debug.json"):
        assert KEY not in (env / cfg.report_prefix / name).read_text()
