"""Defects found in review of the token-saving work: bad critiques, text-mode prompt, history."""
import io
import json

import pytest

from ux_agent import llm as llm_mod
from ux_agent.agent import run
from ux_agent.config import Config
from ux_agent.llm import GeminiLLM, LLM, StepContext, system_prompt
from ux_agent.observation import compact_history
from ux_agent.personas import get_persona
from ux_agent.report import merge_critiques

GOOD = {"stepNumber": 1, "frictionSeverity": "HIGH", "issueDescription": "pale", "recommendation": "darker"}


@pytest.mark.parametrize("bad", [
    {"stepNumber": [1], "frictionSeverity": "HIGH"},
    {"stepNumber": {"a": 1}, "frictionSeverity": "HIGH"},
    {"stepNumber": 1, "frictionSeverity": ["HIGH"]},
    {"stepNumber": 1, "frictionSeverity": {"a": 1}},
    "nonsense",
    None,
])
def test_a_bad_critique_is_skipped_and_the_others_apply(bad):
    steps = [{"stepNumber": 1, "frictionSeverity": "LOW", "issueDescription": "", "recommendation": ""}]
    merge_critiques(steps, [bad, GOOD])
    assert steps == [GOOD]


@pytest.mark.parametrize("crit", [5, "x", {"stepNumber": 1}, True])
def test_non_list_critiques_keep_summary_and_score(crit):
    assert LLM._summary_out({"summary": "ok", "uxScore": 50, "stepCritiques": crit}) == \
        {"summary": "ok", "uxScore": 50, "stepCritiques": []}


def test_empty_correction_text_keeps_the_original():
    steps = [{"stepNumber": 1, "frictionSeverity": "LOW", "issueDescription": "a", "recommendation": "b"}]
    merge_critiques(steps, [{"stepNumber": 1, "frictionSeverity": "MEDIUM", "issueDescription": "",
                             "recommendation": "  "}])
    assert steps[0] == {"stepNumber": 1, "frictionSeverity": "MEDIUM", "issueDescription": "a", "recommendation": "b"}


def test_run_with_bad_critiques_still_writes_the_report(env, stub_url, monkeypatch):
    def summarize(self, *a, **k):
        return self._summary_out({"summary": "ok", "uxScore": 50, "stepCritiques": [{"stepNumber": [1]}]})

    monkeypatch.setattr(llm_mod.MockLLM, "summarize", summarize)
    report = run(Config(job_id="t-crit", url=stub_url, persona="non_tech_user", max_steps=2))
    assert report["summary"] == "ok" and (env / "reports/t-crit/non_tech_user/report.json").exists()


def test_system_prompt_matches_the_observation_mode():
    p = get_persona("non_tech_user")
    with_shot = system_prompt(p, "en", screenshot=True)
    without = system_prompt(p, "en", screenshot=False)
    assert "screenshot where every interactive element" in with_shot
    assert "screenshot where" not in without and "coloured box" not in without
    assert "no screenshot" in without and "numbered" in without


@pytest.mark.parametrize("provider", ["anthropic", "gemini", "openai", "bedrock", "handoff"])
def test_every_provider_uses_the_text_mode_system_prompt(provider, tmp_path, monkeypatch):
    from ux_agent.anthropic_llm import AnthropicLLM
    from ux_agent.llm import BedrockLLM, HandoffLLM, OpenAICompatLLM
    seen = []
    reply = {"action": {"type": "back"}, "summary": "s", "uxScore": 1}
    cls = {"anthropic": AnthropicLLM, "gemini": GeminiLLM, "openai": OpenAICompatLLM, "bedrock": BedrockLLM,
           "handoff": HandoffLLM}[provider]
    llm = cls.__new__(cls)
    LLM.__init__(llm)
    llm.model = llm.summary_model = llm.summary_model_id = "m"
    llm.dir = tmp_path
    if provider == "handoff":
        llm._ask = lambda key, prompt, tool: seen.append(prompt) or reply
    else:
        llm._call = lambda system, *a, **k: seen.append(system) or reply
    ctx = StepContext(get_persona("non_tech_user"), "g", "en", 1, 10, "u", "t", [], None)
    llm.decide(ctx)
    llm.summarize(get_persona("non_tech_user"), "g", "en", [], False, images=[])
    assert len(seen) == 2 and all("coloured box" not in s for s in seen)


def _entry(n, result, label="Add to cart"):
    return {"stepNumber": n, "action": {"type": "click", "elementId": 3, "value": ""}, "result": result,
            "label": label, "thought": "t"}


def test_collapsed_history_keeps_failures_and_labels():
    hist = [_entry(1, "failed: element not clickable"), _entry(2, "click ok", "מעבר לתשלום " * 10)]
    hist += [_entry(n, "click ok") for n in range(3, 8)]
    first = compact_history(hist, keep_last=4).splitlines()[0]
    assert first.startswith("Steps 1-3:")
    one, two, _ = first.split(":", 1)[1].split("; ")
    assert "Add to cart" in one and "FAILED" in one and "#3" not in one
    assert "FAILED" not in two and len(two) < 40
    assert len(first) < 160


def test_run_records_the_element_label(env, stub_url, monkeypatch):
    seen = []
    real = llm_mod.MockLLM.decide

    def decide(self, ctx):
        seen.append([h.get("label") for h in ctx.history])
        return real(self, ctx)

    monkeypatch.setattr(llm_mod.MockLLM, "decide", decide)
    run(Config(job_id="t-label", url=stub_url, persona="non_tech_user", max_steps=3))
    assert seen[1] and seen[1][0]


def test_gemini_counts_thinking_tokens_as_output(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    body = {"candidates": [{"content": {"parts": [{"text": "{}"}]}}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "thoughtsTokenCount": 40}}
    monkeypatch.setattr(llm_mod.urllib.request, "urlopen",
                        lambda req, timeout=None: io.BytesIO(json.dumps(body).encode()))
    m = GeminiLLM("m")
    m.decide(StepContext(get_persona("non_tech_user"), "g", "en", 1, 10, "u", "t", [], None))
    assert m.usage["outputTokens"] == 45
