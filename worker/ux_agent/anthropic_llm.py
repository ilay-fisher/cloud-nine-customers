"""Claude API provider (api.anthropic.com, not Bedrock), with structured JSON output.
Kept apart from llm.py because it is the only provider built on a vendor SDK."""
from __future__ import annotations

import base64
import json
import os
import time

from .llm import (LLM, MIN_CALL_S, STEP_TOOL, SUMMARY_TOOL, StepContext, normalize_step, system_prompt,
                  user_prompt, wall_clock)

API_URL = "https://api.anthropic.com"  # fixed: the key must not follow a stray ANTHROPIC_BASE_URL
MAX_TOKENS = 4000        # thinking is on by default and counts toward this
REQUEST_TIMEOUT_S = 30.0
MAX_RETRY_WAIT_S = 10.0  # longest server-requested wait we accept before a retry
TRANSPORT = None         # tests put a fake HTTP transport here


def output_schema(schema: dict) -> dict:
    """Copy of a tool schema in the form structured outputs accepts: closed objects, and numeric
    limits (not supported) moved into the description. The shared tool schemas stay untouched."""
    out = dict(schema)
    low, high = out.pop("minimum", None), out.pop("maximum", None)
    if low is not None or high is not None:
        out["description"] = f"{out.get('description', '')} ({low}-{high})".strip()
    if "properties" in out:
        out["properties"] = {k: output_schema(v) for k, v in out["properties"].items()}
    if "items" in out:
        out["items"] = output_schema(out["items"])
    if out.get("type") == "object":
        out["additionalProperties"] = False
    return out


def _cap_retry_wait(response) -> None:
    """The SDK sleeps for whatever retry-after asks. A long wait would pass the runtime budget,
    so tell it not to retry instead."""
    for header, scale in (("retry-after-ms", 1000), ("retry-after", 1)):
        value = response.headers.get(header)
        if value is None:
            continue
        try:
            too_long = float(value) / scale > MAX_RETRY_WAIT_S
        except ValueError:
            too_long = True  # HTTP-date form: length unknown here
        if too_long:
            response.headers["x-should-retry"] = "false"
        return


class AnthropicLLM(LLM):
    """Key in ANTHROPIC_API_KEY. The SDK retries 408/409/429/5xx and connection errors."""
    name = "anthropic"

    def __init__(self, model: str, summary_model: str | None = None):
        super().__init__()
        self.model = model
        self.summary_model = summary_model or model
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        import anthropic
        http = anthropic.DefaultHttpxClient(event_hooks={"response": [_cap_retry_wait]},
                                            **({"transport": TRANSPORT} if TRANSPORT else {}))
        self.client = anthropic.Anthropic(api_key=key, base_url=API_URL, http_client=http)

    def _budget(self) -> tuple[float, int]:
        """(timeout per attempt, retries) so that all attempts and waits end before the deadline."""
        if self.deadline is None:
            return REQUEST_TIMEOUT_S, 2
        left = self.deadline - time.monotonic()
        self._timeout(left)  # raises when there is no time for even one request
        for retries in (2, 1):
            timeout = (left - retries * MAX_RETRY_WAIT_S) / (retries + 1)
            if timeout >= MIN_CALL_S:
                return min(REQUEST_TIMEOUT_S, timeout), retries
        return min(REQUEST_TIMEOUT_S, left), 0

    @wall_clock
    def _call(self, system: str, content: list, tool: dict, model: str) -> dict:
        timeout, retries = self._budget()
        resp = self.client.with_options(timeout=timeout, max_retries=retries).messages.create(
            model=model, max_tokens=MAX_TOKENS, system=system,
            messages=[{"role": "user", "content": content}],
            output_config={"effort": "low",
                           "format": {"type": "json_schema", "schema": output_schema(tool["schema"])}})
        self._count(resp.usage.input_tokens, resp.usage.output_tokens)
        if resp.stop_reason != "end_turn":
            raise RuntimeError(f"claude reply not usable: stop_reason={resp.stop_reason}")
        texts = [b.text for b in resp.content if b.type == "text"]
        if not texts:
            raise RuntimeError(f"claude reply has no text block (stop_reason={resp.stop_reason})")
        return json.loads(texts[-1])

    @staticmethod
    def _image(data: bytes, mime: str) -> dict:
        return {"type": "image", "source": {"type": "base64", "media_type": mime,
                                            "data": base64.b64encode(data).decode()}}

    def decide(self, ctx: StepContext) -> dict:
        content = [self._image(ctx.image, ctx.image_mime)] if ctx.image else []
        content.append({"type": "text", "text": user_prompt(ctx)})
        system = system_prompt(ctx.persona, ctx.language, bool(ctx.image))
        return normalize_step(self._call(system, content, STEP_TOOL, self.model))

    def summarize(self, persona, goal, language, steps, goal_achieved, images=None):
        content = []
        for n, data, mime in images or []:
            content += [{"type": "text", "text": f"Screenshot of step {n}:"}, self._image(data, mime)]
        content.append({"type": "text", "text": self._summary_prompt(goal, steps, goal_achieved)})
        system = system_prompt(persona, language, bool(images))
        return self._summary_out(self._call(system, content, SUMMARY_TOOL, self.summary_model))
