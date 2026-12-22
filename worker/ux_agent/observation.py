"""What the model gets to see each step, kept small:
* a downscaled JPEG of the marked screenshot (the saved report PNG stays full quality)
* a compact one-line-per-element list with UX hints from som.js
* a trimmed history: recent steps in detail, older ones collapsed into one line
"""
from __future__ import annotations

import io

from PIL import Image


def prepare_image(png: bytes, max_width: int = 768, quality: int = 70) -> tuple[bytes, str]:
    img = Image.open(io.BytesIO(png)).convert("RGB")
    if img.width > max_width:
        img = img.resize((max_width, round(img.height * max_width / img.width)), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue(), "image/jpeg"


def _short(s: str, n: int) -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def format_elements(elements: list[dict], max_elements: int = 60, max_text: int = 50) -> str:
    lines = []
    for e in elements[:max_elements]:
        kind = e["tag"] + (f":{e['type']}" if e.get("type") and e["tag"] == "input" else "")
        line = f"[{e['id']}] {kind}"
        shown = _short(e.get("text"), max_text)
        if shown:
            line += f' "{shown}"'
        elif e.get("href"):
            line += f" href={_short(e['href'], 40)}"
        lost = [p for p in e.get("prices") or [] if p not in shown]
        if lost:
            line += f" [price {', '.join(lost)}]"
        if e.get("hints"):
            line += f" ({', '.join(e['hints'])})"
        lines.append(line)
    if len(elements) > max_elements:
        lines.append(f"... {len(elements) - max_elements} more")
    return "\n".join(lines) or "(no interactive elements visible - consider scrolling)"


def _act(h: dict) -> str:
    a = h["action"]
    s = a["type"]
    if h.get("label"):  # #numbers are reassigned on every screenshot, the label stays meaningful
        s += f' "{_short(h["label"], 20)}"'
    elif a.get("elementId") is not None:
        s += f" #{a['elementId']}"
    return s + (f" '{_short(a['value'], 20)}'" if a.get("value") else "")


def compact_history(history: list[dict], keep_last: int = 4, max_thought: int = 100) -> str:
    if not history:
        return "(this is the first step)"
    old, recent = history[:-keep_last] if len(history) > keep_last else [], history[-keep_last:]
    lines = []
    if old:
        lines.append(f"Steps {old[0]['stepNumber']}-{old[-1]['stepNumber']}: " + "; ".join(
            _act(h) + (" FAILED" if str(h.get("result", "")).startswith("failed") else "") for h in old))
    for h in recent:
        result = _short(str(h.get("result", "")), 60)
        lines.append(f"Step {h['stepNumber']}: {_act(h)} -> {result}. Thought: {_short(h.get('thought', ''), max_thought)}")
    return "\n".join(lines)
