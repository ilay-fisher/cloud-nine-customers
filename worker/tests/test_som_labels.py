"""Set-of-Mark labels for form fields. Found on demoblaze.com: two <label for="name"> exist
(a "Total:" line and the real "Name:" label), and the Name box was listed as "Total: 360".
Written before the fix."""
import pytest
from playwright.sync_api import sync_playwright

from ux_agent.browser import SOM_JS

FORM = """<form>
  <label for="name" id="totalm">Total: 360</label>
  <div><label for="name">Name:</label><input type="text" id="name"></div>
  <div><label for="country">Country:</label><input type="text" id="country"></div>
  <label>Email <input type="email"></label>
  <input type="text" aria-label="Search the shop" placeholder="Search">
  <input type="text" placeholder="Coupon code">
</form>"""


@pytest.fixture(scope="module")
def labels():
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.set_content(FORM)
        elements = page.evaluate(SOM_JS, {"draw": False})
        b.close()
    return [e["text"] for e in elements]


def test_duplicate_label_for_uses_the_label_next_to_the_field(labels):
    assert labels[0] == "Name:"


def test_single_label_for(labels):
    assert labels[1] == "Country:"


def test_wrapping_label_aria_label_and_placeholder(labels):
    assert labels[2] == "Email"
    assert labels[3] == "Search the shop"
    assert labels[4] == "Coupon code"
