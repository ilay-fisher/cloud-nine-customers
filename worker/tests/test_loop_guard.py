from ux_agent.loop_guard import LoopGuard

CLICK = {"type": "click", "elementId": 3}


def test_same_action_same_screen_stops():
    g = LoopGuard(3)
    assert g.observe("A", CLICK, True) is None
    assert g.warning("A") is None
    assert g.observe("A2", {"type": "click", "elementId": 1}, True) is None
    assert g.observe("A", CLICK, True) is None
    assert g.warning("A")  # hint before the hard stop
    assert "repeated" in g.observe("A", CLICK, True)


def test_oscillation_stops():
    g = LoopGuard(3)
    seq = [("A", 1), ("B", 2), ("A", 3), ("B", 4)]
    reasons = [g.observe(s, {"type": "click", "elementId": e}, True) for s, e in seq]
    assert reasons[:3] == [None, None, None] and "A-B-A-B" in reasons[3]


def test_errors_in_row_stop():
    g = LoopGuard(5)
    r = [g.observe(f"S{i}", {"type": "click", "elementId": i}, False) for i in range(3)]
    assert r[-1] == "3 failed actions in a row"
