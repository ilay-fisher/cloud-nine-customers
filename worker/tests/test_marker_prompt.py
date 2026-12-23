"""The numbered boxes on a screenshot belong to the test tool; the model must not judge them as site design."""
import json

import pytest

from ux_agent.anthropic_llm import AnthropicLLM
from ux_agent.llm import (LLM, BedrockLLM, GeminiLLM, HandoffLLM, OpenAICompatLLM, STEP_TOOL, SUMMARY_TOOL,
                          StepContext, system_prompt, user_prompt)
from ux_agent.personas import get_persona

NOTE = ("These coloured boxes and number tags are added by the test tool and are not part of the website. "
        "Never describe or judge their colour, their look, or anything they cover: "
        "the element's own colours are what is inside the box. ")
STEP = {"thought": "t", "action": {"type": "done"}}
IMAGES = [(1, b"\xff\xd8a", "image/jpeg")]
PROVIDERS = [AnthropicLLM, GeminiLLM, BedrockLLM, OpenAICompatLLM, HandoffLLM]


def _ctx(image):
    return StepContext(get_persona("non_tech_user"), "g", "en", 1, 10, "u", "t",
                       [{"id": 1, "tag": "a", "text": "x", "href": None, "type": None, "hints": []}],
                       image, image_mime="image/jpeg")


def _capture(cls, tmp_path):
    """A provider without network or key: records the text it would send."""
    llm, sent = cls.__new__(cls), []
    LLM.__init__(llm)
    llm.model = llm.summary_model = llm.model_id = llm.summary_model_id = "m"
    if cls is HandoffLLM:
        llm.dir = tmp_path
        llm._ask = lambda key, prompt, tool: sent.append(prompt) or STEP
    else:
        llm._call = lambda system, content, tool, model=None: sent.append(system) or STEP
    return llm, sent


@pytest.mark.parametrize("cls", PROVIDERS)
def test_step_with_screenshot_disowns_the_boxes(cls, tmp_path):
    llm, sent = _capture(cls, tmp_path)
    llm.decide(_ctx(b"\xff\xd8jpeg"))
    assert sent[0].count(NOTE) == 1


@pytest.mark.parametrize("cls", PROVIDERS)
def test_summary_disowns_the_boxes_only_with_screenshots(cls, tmp_path):
    llm, sent = _capture(cls, tmp_path)
    persona = get_persona("non_tech_user")
    llm.summarize(persona, "g", "en", [], False, images=IMAGES)
    llm.summarize(persona, "g", "en", [], False, images=[])
    assert sent[0].count(NOTE) == 1
    assert "box" not in sent[1].split("Answer with one JSON object")[0].lower()


def test_text_only_step_never_mentions_boxes():
    ctx = _ctx(None)
    sent = system_prompt(ctx.persona, "en", False) + user_prompt(ctx) + json.dumps([STEP_TOOL, SUMMARY_TOOL])
    assert "box" not in sent.lower()
