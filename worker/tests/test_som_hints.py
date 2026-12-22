"""UX hints from computed styles (som.js). Tailwind 4 reports colours as oklab()/oklch(), which
were read as rgb and flagged the dark-on-white logo of demo-site as low-contrast."""
import pytest
from playwright.sync_api import sync_playwright

from ux_agent.browser import SOM_JS

BOX = "display:inline-block;min-width:200px;height:30px;font-size:16px;border:0"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def hints(browser):
    page = browser.new_page(viewport={"width": 1000, "height": 800})

    def run(body):
        page.set_content(f"<body style='margin:0;background:#fff'>{body}</body>")
        return [e["hints"] for e in page.evaluate(SOM_JS, {"draw": False})]

    yield run
    page.close()


def button(style, text="Text"):
    return f"<button style='{BOX};{style}'>{text}</button>"


@pytest.mark.parametrize("style", [
    "color:#16305e;background:oklab(0.999994 0.0000455678 0.0000200868 / 0.95)",  # demo-site header
    "color:oklch(0.208 0.042 265);background:oklch(0.968 0.007 247)",
    "color:#000;background:color-mix(in oklab, #fff 95%, transparent)",
    "color:#fff;background:color-mix(in srgb, #000 90%, #fff)",
    "color:#000;background:color(srgb 0.98 0.98 0.98)",
    "color:#fff;background:oklch(0.45 0.2 264)",
    "color:#000;background:rgba(0,0,0,.4)",  # composited over white
])
def test_good_contrast_gives_no_hint(hints, style):
    assert hints(button(style)) == [[]]


@pytest.mark.parametrize("style", [
    "color:#c9ccd1;background:#eef0f3",
    "color:oklch(0.87 0.01 260);background:oklch(0.96 0.003 260)",
    "color:#ccc;background:oklab(0.999994 0.0000455678 0.0000200868 / 0.95)",
    "color:#333;background:rgba(0,0,0,.6)",  # composited over white it is mid grey
])
def test_pale_text_is_flagged(hints, style):
    assert hints(button(style)) == [["low-contrast"]]


def test_no_contrast_hint_without_own_text(hints):
    pale = "color:#eee;background:#fff"
    out = hints(f"<input type=checkbox style='width:30px;height:30px;{pale}'>"
                + button(pale, "<span style='display:block;width:20px;height:20px;background:#000'></span>"))
    assert out == [[], []]
