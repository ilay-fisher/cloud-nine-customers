"""Token-saving observation: compact element list, downscaled JPEG, trimmed history, SoM hints.
Written before the implementation."""
import io

from PIL import Image

from ux_agent.observation import compact_history, format_elements, prepare_image


def _png(w, h):
    import random
    rnd = random.Random(1)
    buf = io.BytesIO()
    img = Image.new("RGB", (w, h), "white")
    for _ in range(w * h // 40):  # photo/anti-aliased-text-like detail so compression is realistic
        img.putpixel((rnd.randrange(w), rnd.randrange(h)), (rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)))
    img.save(buf, "PNG")
    return buf.getvalue()


def test_prepare_image_downscales_desktop_to_jpeg():
    png = _png(1280, 800)
    data, mime = prepare_image(png, max_width=768)
    assert mime == "image/jpeg"
    assert Image.open(io.BytesIO(data)).size == (768, 480)
    assert len(data) < len(png)


def test_prepare_image_keeps_small_images_size():
    data, mime = prepare_image(_png(390, 664), max_width=768)
    assert mime == "image/jpeg" and Image.open(io.BytesIO(data)).size == (390, 664)


ELEMENTS = [
    {"id": 1, "tag": "a", "type": None, "text": "CloudShop", "href": "index.html", "hints": []},
    {"id": 2, "tag": "input", "type": "text", "text": "חיפוש...", "href": None, "hints": []},
    {"id": 3, "tag": "button", "type": None, "text": "מעבר לתשלום", "href": None, "hints": ["low-contrast"]},
    {"id": 4, "tag": "a", "type": None, "text": "", "href": "policy.html", "hints": ["tiny-text"]},
    {"id": 5, "tag": "a", "type": None, "text": "x" * 200, "href": "p.html", "hints": []},
]


def test_format_elements_is_compact_and_flags_ux_hints():
    out = format_elements(ELEMENTS, max_elements=60, max_text=50)
    lines = out.splitlines()
    assert lines[0] == '[1] a "CloudShop"'                      # href dropped when there is text
    assert lines[1] == '[2] input:text "חיפוש..."'
    assert lines[2] == '[3] button "מעבר לתשלום" (low-contrast)'
    assert lines[3] == "[4] a href=policy.html (tiny-text)"     # no text -> href is the only clue
    assert len(lines[4]) < 70                                   # long text truncated


def test_format_elements_caps_count():
    many = [{"id": i, "tag": "a", "type": None, "text": f"item {i}", "href": None, "hints": []} for i in range(1, 101)]
    out = format_elements(many, max_elements=40)
    assert out.count("\n") == 40 and out.endswith("... 60 more")


def test_compact_history_keeps_recent_detail_and_collapses_old():
    hist = [{"stepNumber": i, "action": {"type": "click", "elementId": i, "value": ""},
             "result": "click ok", "thought": "long thought " * 30} for i in range(1, 11)]
    out = compact_history(hist, keep_last=4, max_thought=100)
    assert out.splitlines()[0].startswith("Steps 1-6:")          # old steps on one line
    for n in (7, 8, 9, 10):
        assert f"Step {n}:" in out
    assert "Step 6:" not in out
    assert len(out) < 1200
    assert compact_history([], keep_last=4) == "(this is the first step)"


def test_som_marks_low_contrast_and_tiny_text(stub_url, tmp_path):
    from ux_agent.browser import BrowserSession
    with BrowserSession("desktop", tmp_path / "v") as s:
        s.goto(stub_url.replace("index.html", "cart.html"))
        els = s.mark_and_screenshot(tmp_path / "c.png")
        s.close()
    by_text = {e["text"]: e for e in els}
    assert "low-contrast" in by_text["מעבר לתשלום"]["hints"]     # planted pale button
    assert "tiny-text" in by_text["מידע משפטי"]["hints"]         # planted 9px policy link
    assert by_text["אישור"]["hints"] == []                         # normal blue button
