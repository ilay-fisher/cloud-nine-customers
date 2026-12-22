"""After goto and every action the screenshot must show the new view, also in a single-page app
where "networkidle" fired long ago. Pages are served from a fake origin, nothing leaves the machine."""
import io
import time

from PIL import Image

from ux_agent.browser import BrowserSession

SPA = """<body style="margin:0;background:#fff">
<button style="width:200px;height:60px" onclick="
  history.pushState({}, '', '/next');
  setTimeout(() => {
    document.body.style.background = '#00ff00';
    document.body.innerHTML = '<button style=&quot;width:200px;height:60px&quot;>New view</button>';
  }, 150);">Old view</button>"""
BUSY = """<button style="width:200px;height:60px">Buy</button><p id="t"></p>
<script>let n = 0; setInterval(() => document.getElementById('t').textContent = ++n, 50)</script>"""


def serve(session, html):
    session.page.route("http://spa.test/**", lambda r: r.fulfill(status=200, content_type="text/html", body=html))
    session.goto("http://spa.test/")


def test_elements_and_screenshot_come_from_the_new_view(tmp_path):
    with BrowserSession("desktop", tmp_path / "v") as s:
        serve(s, SPA)
        first = s.mark_and_screenshot(tmp_path / "a.png")
        s.perform({"type": "click", "elementId": first[0]["id"]})
        after = s.mark_and_screenshot(tmp_path / "b.png")
        s.close()
    assert [e["text"] for e in after] == ["New view"]
    pixel = Image.open(io.BytesIO((tmp_path / "b.png").read_bytes())).convert("RGB").getpixel((600, 600))
    assert pixel == (0, 255, 0)


def test_a_page_that_never_stops_changing_is_given_up_on_at_the_cap(tmp_path):
    with BrowserSession("desktop", tmp_path / "v") as s:
        serve(s, BUSY)
        t0 = time.monotonic()
        s._settle()
        took = time.monotonic() - t0
        assert [e["text"] for e in s.mark_and_screenshot(tmp_path / "c.png")] == ["Buy"]
        s.close()
    assert 2.0 < took < 4.0


def test_a_quiet_page_is_not_waited_on_for_long(tmp_path):
    with BrowserSession("desktop", tmp_path / "v") as s:
        serve(s, "<button>Quiet</button>")
        t0 = time.monotonic()
        s._settle()
        took = time.monotonic() - t0
        s.close()
    assert 0.2 < took < 1.5
