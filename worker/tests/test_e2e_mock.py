"""Full run against the local shop stub with the mock LLM: SoM, actions, video, report."""
import json
import os

import pytest

from ux_agent.agent import run
from ux_agent.config import Config
from ux_agent.report import validate_report


@pytest.mark.parametrize("viewport", ["desktop", "mobile"])
def test_full_run(env, stub_url, viewport, monkeypatch):
    monkeypatch.setenv("CHROMIUM_EXECUTABLE", os.environ.get("CHROMIUM_EXECUTABLE", ""))
    cfg = Config(job_id=f"t-{viewport}", url=stub_url, persona="impatient_mobile_shopper", viewport=viewport, max_steps=8)
    report = run(cfg)
    assert validate_report(report) == [], report
    assert report["status"] == "COMPLETED"
    d = env / "reports" / cfg.job_id / cfg.persona
    assert (d / "report.json").exists() and (d / "session.webm").stat().st_size > 1000
    for s in report["steps"]:
        assert (env / s["screenshotKey"]).exists()
    debug = json.loads((d / "debug.json").read_text())
    assert debug["goalAchieved"], debug
    assert report["steps"][-1]["action"]["type"] == "done"


def test_mobile_screenshot_is_css_size(env, stub_url):
    """Mobile devices render at 3x; screenshots sent to the LLM must stay at CSS size (fewer tokens)."""
    import struct
    cfg = Config(job_id="t-size", url=stub_url, persona="non_tech_user", viewport="mobile", max_steps=1)
    run(cfg)
    png = (env / "reports" / "t-size" / "non_tech_user" / "step_1.png").read_bytes()
    width, height = struct.unpack(">II", png[16:24])
    assert (width, height) == (390, 664) or width == 390
