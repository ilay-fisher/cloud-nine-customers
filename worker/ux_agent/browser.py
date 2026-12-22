"""Playwright session: headless Chromium, desktop/mobile viewport, video recording,
Set-of-Mark screenshots and action execution."""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

log = logging.getLogger(__name__)

SOM_JS = (Path(__file__).parent / "som.js").read_text(encoding="utf-8")

DESKTOP = {"viewport": {"width": 1280, "height": 800}}
MOBILE_DEVICE = "iPhone 13"  # 390x844, is_mobile, has_touch, mobile UA

SETTLE_CAP_MS = 3_000   # whole wait after goto / an action, also for pages that never stop changing
NETWORK_IDLE_MS = 2_000  # part of the cap; leaves at least 1 s for the DOM wait
DOM_QUIET_MS = 300
# Resolves once two frames were painted and nothing in the DOM changed for `quiet` ms, or after `cap` ms.
# Needed for single-page apps: "networkidle" fired long ago and a new view renders after the click.
WAIT_FOR_QUIET_DOM = """({quiet, cap}) => new Promise(resolve => {
  let last = performance.now(), frames = 0;
  const observer = new MutationObserver(() => { last = performance.now(); });
  observer.observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  const done = () => { observer.disconnect(); resolve(); };
  setTimeout(done, cap);
  const frame = () => {
    if (++frames >= 2 && performance.now() - last >= quiet) done(); else requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
})"""


class BrowserSession:
    def __init__(self, viewport: str, video_dir: Path, headless: bool = True,
                 chromium_path: str | None = None, allowed_hosts: set[str] | None = None):
        self.viewport = viewport
        self.video_dir = video_dir
        self.headless = headless
        self.chromium_path = chromium_path
        self.allowed_hosts = allowed_hosts or set()
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None
        self.elements: list[dict] = []

    # ---------- lifecycle ----------
    def __enter__(self) -> "BrowserSession":
        self._pw = sync_playwright().start()
        launch = {"headless": self.headless}
        if self.chromium_path:
            launch["executable_path"] = self.chromium_path
        self._browser = self._pw.chromium.launch(**launch)
        opts = dict(self._pw.devices[MOBILE_DEVICE]) if self.viewport == "mobile" else dict(DESKTOP)
        size = opts["viewport"]
        self.video_dir.mkdir(parents=True, exist_ok=True)
        self.context = self._browser.new_context(
            **opts, record_video_dir=str(self.video_dir), record_video_size=size, locale="he-IL",
        )
        self.context.set_default_timeout(10_000)
        self.page = self.context.new_page()
        return self

    def close(self, video_target: Path | None = None) -> Path | None:
        """Closes the context (this flushes the video) and moves the video to video_target."""
        video_path = None
        try:
            video = self.page.video if self.page else None
            if self.context:
                self.context.close()
            if video and video_target:
                src = Path(video.path())
                if src.exists():
                    video_target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src), video_target)
                    video_path = video_target
        finally:
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()
        return video_path

    def __exit__(self, *exc):
        if self._pw:  # close() not called explicitly
            try:
                self.close()
            except Exception:  # noqa: BLE001
                pass
            self._pw = None

    # ---------- navigation ----------
    def goto(self, url: str) -> None:
        self.page.goto(url, wait_until="domcontentloaded")
        self._settle()

    def _settle(self) -> None:
        """Waits for the network and then for the DOM to stop changing, at most SETTLE_CAP_MS."""
        deadline = time.monotonic() + SETTLE_CAP_MS / 1000
        try:
            self.page.wait_for_load_state("networkidle", timeout=NETWORK_IDLE_MS)
        except Exception:  # noqa: BLE001 - some sites never go idle
            pass
        while (left := (deadline - time.monotonic()) * 1000) > 0:
            try:
                self.page.evaluate(WAIT_FOR_QUIET_DOM, {"quiet": DOM_QUIET_MS, "cap": left})
                return
            except Exception as e:  # noqa: BLE001 - a full page load replaced the document
                log.debug("settle interrupted: %s", e)
                self.page.wait_for_timeout(50)

    @property
    def url(self) -> str:
        return self.page.url

    def title(self) -> str:
        try:
            return self.page.title()
        except Exception:  # noqa: BLE001
            return ""

    # ---------- Set-of-Mark ----------
    def mark_and_screenshot(self, path: Path) -> list[dict]:
        """Draw numbered boxes, take the screenshot, remove the boxes. Returns the id->selector map."""
        self.elements = self.page.evaluate(SOM_JS, {"draw": True})
        path.parent.mkdir(parents=True, exist_ok=True)
        self.page.screenshot(path=str(path), full_page=False, scale="css")
        self.page.evaluate("document.getElementById('__som_overlay__')?.remove()")
        return self.elements

    def state_fingerprint(self) -> str:
        """Hash of URL + visible interactive elements; used for loop detection."""
        sig = json.dumps([self.url] + [(e["tag"], e["text"]) for e in self.elements], ensure_ascii=False)
        return hashlib.sha1(sig.encode()).hexdigest()[:12]

    # ---------- actions ----------
    def _element(self, element_id: int):
        if not any(e["id"] == element_id for e in self.elements):
            raise ActionError(f"elementId {element_id} is not on the current screenshot")
        return self.page.locator(f'[data-som-id="{element_id}"]').first

    def perform(self, action: dict) -> str:
        """Executes an action from the LLM. Returns a short human-readable result."""
        kind = action.get("type")
        eid = action.get("elementId")
        value = action.get("value") or ""
        before = self.url
        if kind == "click":
            el = self._element(int(eid))
            href = el.get_attribute("href")
            if href and not self._host_allowed(href):
                raise ActionError(f"blocked navigation to external host: {href}")
            at = el.get_attribute("data-som-at")  # set by som.js when the centre is covered or off screen
            if at:
                x, y = (float(v) for v in at.split(","))
                el.click(timeout=5_000, position={"x": x, "y": y})
            else:
                el.click(timeout=5_000)
        elif kind == "type":
            el = self._element(int(eid))
            el.fill(value, timeout=5_000)
            if action.get("submit"):
                el.press("Enter")
        elif kind == "select":
            el = self._element(int(eid))
            try:
                el.select_option(label=value, timeout=5_000)
            except Exception:  # noqa: BLE001
                el.select_option(value=value, timeout=5_000)
        elif kind == "scroll":
            dy = -600 if value == "up" else 600
            self.page.mouse.wheel(0, dy)
            self.page.wait_for_timeout(400)
        elif kind == "back":
            self.page.go_back(wait_until="domcontentloaded")
        elif kind in ("done", "give_up"):
            return kind
        else:
            raise ActionError(f"unknown action type '{kind}'")
        self._settle()
        if not self._host_allowed(self.url):
            self.page.go_back(wait_until="domcontentloaded")
            self._settle()
            raise ActionError(f"left the allowed site ({self.url}); went back")
        return f"{kind} ok" + (f" -> {self.url}" if self.url != before else "")

    def _host_allowed(self, url: str) -> bool:
        if not self.allowed_hosts:
            return True
        parsed = urlparse(url if "://" in url else "http://placeholder/" + url)
        if parsed.scheme in ("", "javascript", "mailto", "tel") or parsed.hostname in (None, "placeholder"):
            return True  # relative link / same page
        return parsed.hostname in self.allowed_hosts


class ActionError(Exception):
    pass
