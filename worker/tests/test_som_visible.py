"""An element whose centre is covered or below the fold is still marked when much of it is visible,
and clicking it works."""
import pytest

from ux_agent.browser import BrowserSession

CARD = ('<a href="#got" onclick="document.title=\'clicked\'" style="display:block;width:300px;height:300px;'
        'background:#eee">Card <span style="display:block;margin-top:250px">69 ₪</span></a>')
HEADER = '<div style="position:fixed;top:0;left:0;right:0;height:200px;background:#333"></div>'
FOOTER = '<div style="position:fixed;bottom:0;left:0;right:0;height:200px;background:#333"></div>'


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    with BrowserSession("desktop", tmp_path_factory.mktemp("v")) as s:  # 1280 x 800
        yield s


def marked(session, tmp_path, body, scroll=0):
    session.page.set_content(f"<title>t</title><body style='margin:0'>{body}</body>")
    session.page.evaluate(f"window.scrollTo(0, {scroll})")
    return session.mark_and_screenshot(tmp_path / "s.png")


@pytest.mark.parametrize("body,scroll", [
    (HEADER + "<div style='height:2000px'>" + CARD + "</div>", 80),        # centre under a sticky header
    ("<div style='height:620px'></div>" + CARD + "<div style='height:900px'></div>", 0),  # centre below the fold
    ("<div style='height:500px'></div>" + CARD + FOOTER, 0),               # fixed bar, page cannot scroll
])
def test_partly_visible_element_is_marked_and_clickable(session, tmp_path, body, scroll):
    els = marked(session, tmp_path, body, scroll)
    assert [e["tag"] for e in els] == ["a"] and els[0]["prices"] == ["69 ₪"]
    assert session.perform({"type": "click", "elementId": els[0]["id"]}).startswith("click ok")
    assert session.title() == "clicked"


@pytest.mark.parametrize("body", [
    "<a href='#a'>Under a modal</a><div style='position:fixed;inset:0;background:#000'></div>",
    "<div style='height:900px'></div>" + CARD,                             # entirely below the fold
    "<div style='width:200px;overflow:hidden'><div style='width:800px;padding-left:400px'>"
    "<a href='#b'>Hidden slide</a></div></div>",
    "<div style='height:780px'></div><a href='#c' style='display:block;height:300px'>Sliver</a>",
])
def test_covered_or_barely_visible_elements_are_not_marked(session, tmp_path, body):
    assert marked(session, tmp_path, body) == []
