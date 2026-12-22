"""The mock shopper on demo-site markup: it must add a product before going to cart or checkout.
It used to read "התקנה" as the add keyword "קנה" and finished with an empty cart."""
from ux_agent.llm import MockLLM, StepContext
from ux_agent.personas import get_persona


def el(i, tag, text, href=None, prices=()):
    return {"id": i, "tag": tag, "text": text, "href": href, "type": None, "prices": list(prices)}


HEADER = [el(1, "a", "CloudShop", "/"), el(2, "a", "כל המוצרים", "/"), el(3, "a", "סל (0)", "/cart")]
FOOTER = [el(20, "a", "אפשרויות תשלום", "#payment"), el(21, "a", "מדיניות החזרות", "#returns")]
CARD = el(10, "a", "מגן מסך זכוכית לטלפון ★★★★★ (1204 ביקורות) זכוכית מחוסמת, התקנה בלי", "/product/7", ["69 ₪"])
CATALOG = ("/", "CloudShop - מוצרים", HEADER + [el(4, "button", "אפשרויות נוספות"), CARD] + FOOTER)
PRODUCT = ("/product/7", "CloudShop - מגן מסך",
           HEADER + [el(11, "a", "← חזרה לכל המוצרים", "/"), el(12, "button", "הוסף לסל")] + FOOTER)
CART = ("/cart", "CloudShop - סל קניות", HEADER + [el(13, "button", "אישור"), el(14, "button", "המשך לתשלום")])
CHECKOUT = ("/checkout", "CloudShop - תשלום", HEADER + [el(15, "button", "שלם עכשיו")])


def play(llm, screen, step):
    url, title, elements = screen
    d = llm.decide(StepContext(get_persona("non_tech_user"), "g", "he", step, 10, "http://shop" + url, title,
                               elements, None))
    target = next((e["text"] for e in elements if e["id"] == d["action"]["elementId"]), None)
    return d["action"]["type"], target, d


def test_adds_to_cart_before_cart_or_checkout():
    llm = MockLLM()
    assert play(llm, CATALOG, 1)[:2] == ("click", CARD["text"])
    assert not llm.added
    assert play(llm, PRODUCT, 2)[:2] == ("click", "הוסף לסל")
    assert play(llm, CART, 3)[:2] == ("click", "המשך לתשלום")
    kind, _, d = play(llm, CHECKOUT, 4)
    assert kind == "done" and d["goalAchieved"]


def test_footer_back_link_and_cart_are_not_taken_before_adding():
    llm = MockLLM()
    llm.tried.add(("http://shop/", 10))  # the card was already tried
    assert play(llm, CATALOG, 2)[0] == "scroll"
    screen = ("/product/7", "x", HEADER + [el(11, "a", "← חזרה לכל המוצרים", "/")] + FOOTER)
    assert play(llm, screen, 3)[0] == "scroll"


def test_footer_payment_link_is_not_checkout_even_after_adding():
    llm = MockLLM()
    llm.added = True
    assert play(llm, ("/", "x", FOOTER), 2)[0] == "scroll"


def test_a_product_card_is_never_the_add_button():
    llm = MockLLM()
    card = el(10, "a", "ערכה: קנה 2 שלם על 1. 69 ₪", "/item/3")
    assert play(llm, ("/", "x", [card]), 1)[1] == card["text"]
    assert not llm.added


def test_keywords_match_whole_words():
    llm = MockLLM()
    assert play(llm, ("/", "x", [el(5, "button", "מדריך התקנה"), el(6, "button", "קנה עכשיו")]), 1)[1] == "קנה עכשיו"


def at(i, tag, text, y, href=None):
    return {**el(i, tag, text, href), "bbox": [10, y, 100, 30]}


def test_cart_page_that_opens_scrolled_down_is_searched_upwards():
    llm = MockLLM()
    llm.added = True
    footer = [at(1, "a", "סל (1)", 0, "/cart"), at(20, "a", "אפשרויות תשלום", 400, "#payment")]
    screen = ("/cart", "CloudShop - סל קניות", footer)
    first = play(llm, screen, 4)[2]["action"]
    assert (first["type"], first["value"]) == ("scroll", "up")  # not the link to the cart we are on


def test_scrolling_turns_around_when_it_makes_no_progress():
    llm = MockLLM()
    screen = ("/x", "x", [at(1, "a", "nothing to do here", 50, "/about")])
    directions = [play(llm, screen, n)[2]["action"]["value"] for n in (1, 2, 3)]
    assert directions == ["down", "up", "down"]
    moved = ("/x", "x", [at(1, "a", "nothing to do here", 300, "/about")])
    assert play(llm, moved, 4)[2]["action"]["value"] == "down"
