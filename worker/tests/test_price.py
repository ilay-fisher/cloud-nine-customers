"""A price anywhere in a clickable card's text must reach the prompt. Markup modelled on
demo-site/src/pages/CatalogPage.tsx, where the price is the next-to-last thing in the card."""
import pytest
from playwright.sync_api import sync_playwright

from ux_agent.browser import SOM_JS, BrowserSession
from ux_agent.observation import format_elements

PRODUCTS = [("אוזניות אלחוטיות עם ביטול רעשים", 4, 128, "סוללה ל-30 שעות, טעינה מהירה וחיבור לשני מכשירים במקביל.", "349 ₪"),
            ("מגן מסך זכוכית לטלפון", 5, 1204, "זכוכית מחוסמת עם ערכת התקנה בלי בועות.", "69 ₪"),
            ("מטען מהיר 65 וואט לשלושה מכשירים", 4, 87, "שני חיבורי USB-C וחיבור USB-A אחד, קטן וקל לנסיעות.", "129 ₪")]
CARD = """<a href="/product/{i}" style="display:block;width:240px">
  <span style="display:block;height:60px;position:relative"><span>חדש</span></span>
  <span style="display:block"><span style="display:block">{name}
    <span style="display:flex"><span aria-hidden="true">{stars}</span><span>({reviews} ביקורות)</span></span></span>
    <span style="display:block">{desc}</span>
    <span style="display:flex;justify-content:space-between"><span>{price}</span><span>לפרטים נוספים ←</span></span>
  </span></a>"""


def page_html():
    cards = "".join(CARD.format(i=i, name=n, stars="★" * s + "☆" * (5 - s), reviews=r, desc=d, price=p)
                    for i, (n, s, r, d, p) in enumerate(PRODUCTS))
    return f'<html dir="rtl"><meta name="viewport" content="width=device-width"><body>{cards}</body></html>'


def elements_of(html, width=1280):
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": width, "height": 900})
        page.set_content(html)
        out = page.evaluate(SOM_JS, {"draw": False})
        b.close()
    return out


@pytest.mark.parametrize("width", [1280, 390])
def test_every_card_keeps_its_price_in_the_prompt(width):
    lines = format_elements(elements_of(page_html(), width)).splitlines()
    assert len(lines) == len(PRODUCTS)
    for line, product in zip(lines, PRODUCTS):
        assert product[4] in line, line
        assert len(line) < 80, line


@pytest.mark.parametrize("price", ["69 ₪", "₪69", "₪ 1,299.90", '45 ש"ח', 'ש"ח 45', "45 ש״ח", "$19.99", "19.99 $",
                                   "€5", "5,50 €"])
def test_price_formats_on_either_side(price):
    html = f'<button>{"מוצר עם שם ארוך מאוד " * 8}{price} קנייה</button>'
    assert price in format_elements(elements_of(html))


def test_short_label_does_not_repeat_the_price():
    out = format_elements(elements_of('<button style="height:40px">תה 12 ₪</button>'))
    assert out == '[1] button "תה 12 ₪"'


def test_sale_shows_both_prices():
    out = format_elements(elements_of(f'<a href="#"><s>99 ₪</s> {"תיאור ארוך " * 12} <b>79 ₪</b></a>'))
    assert "99 ₪" in out and "79 ₪" in out


def test_fingerprint_is_stable_on_a_product_page(tmp_path):
    with BrowserSession("desktop", tmp_path / "v") as s:
        s.page.set_content(page_html())
        s.mark_and_screenshot(tmp_path / "a.png")
        first = s.state_fingerprint()
        s.mark_and_screenshot(tmp_path / "b.png")
        assert s.state_fingerprint() == first
        s.close()
