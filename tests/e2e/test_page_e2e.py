"""The window's page driven like a user would, in a real browser engine, wired to the real controller
and the simulated tinySA: connect, tick files, copy, update, unplug, old firmware.

Engine: Microsoft Edge on Windows (the same engine as the app window, WebView2), Chrome elsewhere.
Set TSA_SHOTS=<folder> to save a picture of each screen.
"""

import os
import shutil
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_jobs_e2e import World  # noqa: E402

from tinysa_updater.ui import controller as ctl  # noqa: E402
from tinysa_updater.ui.window import PIN, Bridge, page_path  # noqa: E402

SHOTS = os.environ.get("TSA_SHOTS")
METHODS = [m for m in dir(Bridge) if not m.startswith("_")]


def _launch(p):
    if sys.platform == "win32":
        return p.chromium.launch(channel="msedge")
    exe = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("msedge")
    if not exe:
        pytest.skip("no Chrome or Edge on this machine")
    return p.chromium.launch(executable_path=exe, args=["--no-sandbox"])


@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as p:
        b = _launch(p)
        yield b
        b.close()


def open_page(browser, world, tmp_path, scheme="dark"):
    c = ctl.Controller(env=world.env(), folder=tmp_path / "Documents" / "tinySA", watch=False)
    bridge = Bridge(c)
    page = browser.new_page(viewport={"width": PIN[0], "height": PIN[1]}, color_scheme=scheme)
    page.expose_function("__py", lambda name, *a: getattr(bridge, name)(*a))
    stub = "window.pywebview={api:{%s}};" % ",".join(
        f"{m}:(...a)=>window.__py('{m}',...a)" for m in METHODS)
    page.add_init_script(stub)
    page.goto(page_path().as_uri())
    return c, page


def until(page, c, cond, limit=10.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        c.wait()
        page.wait_for_timeout(300)          # the page polls every 250 ms
        if cond():
            return
    raise AssertionError("the page did not reach the expected state")


def fits(page):
    """Nothing is cut off, wrapped onto two lines or scrolls sideways at the pinned size."""
    bad = page.evaluate("""() => {
      const out = [];
      if (document.documentElement.scrollWidth > innerWidth || document.documentElement.scrollHeight > innerHeight)
        out.push('page scrolls');
      for (const e of document.querySelectorAll('header *, .bar *, .foot *, button, .ovl.show .box *')) {
        const r = e.getBoundingClientRect();
        if (!r.width || getComputedStyle(e).display === 'none') continue;
        if (r.right > innerWidth + 0.5 || r.bottom > innerHeight + 0.5) out.push('outside: ' + (e.id || e.textContent.trim()));
        if (e.tagName === 'BUTTON' && r.height > 32) out.push('wrapped: ' + e.textContent.trim());
      }
      return out;
    }""")
    assert not bad, bad


def shot(page, name):
    if SHOTS:
        page.wait_for_timeout(400)                  # let the progress bar finish moving
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / f"{name}.png"))


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path, version="tinySA4_v1.4-300-gabc1234", battery_mv=4020)
    (w.card / "SA_250412_211000.csv").write_bytes(b"f,l\r\n" * 2800)
    (w.card / "SA_250412_211400.csv").write_bytes(b"f,l\r\n" * 2800)
    (w.card / "SA_250412_211500.bmp").write_bytes(b"\0" * 307254)
    (w.card / "FIELD SITE 3.csv").write_bytes(b"f,l\r\n" * 900)
    return w


def test_connect_copy_update(browser, world, tmp_path):
    c, page = open_page(browser, world, tmp_path)
    c.tick()                                                  # the port watcher finds COM7 by itself
    until(page, c, lambda: page.text_content("#latest") == "v1.4-345")
    assert page.text_content("#model") == "TINYSA Ultra+"
    assert page.text_content("#zs") == "ZS407"
    assert page.text_content("#installed") == "v1.4-300"
    assert page.locator("#rows tr").count() == 4
    fits(page)
    # every button in the SD card bar and the folder bar is one width, and every side-panel button is another
    widths = "els => els.map(e => Math.round(e.getBoundingClientRect().width))"
    bar = page.eval_on_selector_all(".cmd button", widths)
    assert len(bar) == 4 and len(set(bar)) == 1, bar
    side = page.eval_on_selector_all(".side .acts button", widths)
    assert len(side) == 4 and len(set(side)) == 1, side
    for sel in ("#bCopySel", "#bCopyAll", "#bDelete", "#bRefresh", "#bUpdate", "#bCheck", "#bConnect", "#bReset",
                "#bFolder", "#bOpen"):
        assert page.eval_on_selector(sel, "e => e.scrollWidth <= e.clientWidth"), sel
    shot(page, "1_connected")

    # tick two rows by clicking a little off-center, as a touchpad click lands
    rows = page.locator("#rows tr")
    for i in (0, 1):
        box = rows.nth(i).bounding_box()
        page.mouse.click(box["x"] + 200, box["y"] + box["height"] / 2 + 3)
    page.wait_for_timeout(100)
    assert page.text_content("#bCopySel") == "COPY"
    assert "2 SELECTED" in page.text_content("#count")
    page.click("#bCopySel")
    until(page, c, lambda: "COPIED 2" in page.text_content("#status"))
    saved = sorted(p.name for p in (tmp_path / "Documents" / "tinySA").iterdir())
    assert saved == ["FIELD SITE 3.csv", "SA_250412_211000.csv"]
    fits(page)
    shot(page, "2_files_copied")

    page.click("#bUpdate")
    page.wait_for_selector("#confirm.show")
    assert page.text_content("#cTitle") == "INSTALL v1.4-345 ON THE TINYSA?"
    fits(page)
    shot(page, "3_confirm_update")
    page.click("#cYes")
    until(page, c, lambda: "DONE" in page.text_content("#status"), limit=20)
    assert page.text_content("#installed") == "v1.4-345"
    fits(page)
    shot(page, "4_update_done")

    world.unplugged = True
    c.tick()
    until(page, c, lambda: page.text_content("#conn") == "NOT CONNECTED")
    assert "UNPLUGGED" in page.text_content("#status")
    fits(page)
    shot(page, "5_unplugged")
    c.stop()


class FakeDfu:
    """The tinySA in update mode, as dfu-util and Windows would show it."""

    def __init__(self, world, rel_text):
        self.world, self.rel_text = world, rel_text
        self.polls, self.driver, self.flashed, self.zadig = 0, False, False, 0

    def in_update_mode(self):
        self.polls += 1
        return self.polls > 3                     # the jog wheel step takes a moment

    def list_dfu(self):
        if self.in_update_mode() and self.driver and not self.flashed:
            return ('Found DFU: [0483:df11] ver=2200, devnum=5, cfg=1, intf=0, alt=0, '
                    'name="@Internal Flash  /0x08000000/128*0002Kg"')
        return "dfu-util 0.9\n"

    def driverless_present(self):
        return self.polls > 3 and not self.driver

    def other_driver_present(self):
        return False

    def start_zadig(self, zadig):
        self.zadig += 1
        self.driver = True

    def flash(self, image, progress=None):
        assert image.read_bytes() == self.world.fw
        for pct in (10, 55, 100):
            if progress:
                progress(pct, 100)
        self.flashed = True
        self.world.sim.sd_update = True
        self.world.sim.restarted_with = self.rel_text     # the new firmware starts after :leave
        return 74, "Download\t[=========================] 100%\nFile downloaded successfully\nError during download get_status"


def test_old_firmware_one_time_update(browser, tmp_path, monkeypatch):
    from tinysa_updater import dfu
    tools = {n: (u, dfu.sha256(n.encode())) for n, (u, _h) in dfu.TOOLS.items()}
    monkeypatch.setattr(dfu, "TOOLS", tools)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local app data"))
    w = World(tmp_path, version="tinySA4_v1.4-200-gabc1234", sd_update=False)
    c, page = open_page(browser, w, tmp_path)
    c.tools_getter = lambda url, timeout=0: next(n for n, (u, _h) in tools.items() if u == url).encode()
    fake = FakeDfu(w, "tinySA4_v1.4-345-gf38c7d7")
    c.dfu_runner = fake
    c.connect("COM7")
    until(page, c, lambda: "TOO OLD" in page.text_content("#status"))
    shot(page, "6_old_firmware")
    page.click("#bUpdate")
    page.wait_for_selector("#confirm.show")
    assert page.text_content("#cTitle") == "ONE-TIME UPDATE TO v1.4-345?"
    page.click("#cYes")
    until(page, c, lambda: "DONE" in page.text_content("#status"), limit=20)
    assert fake.zadig == 1 and fake.flashed
    assert page.text_content("#installed") == "v1.4-345"
    assert page.locator("#oSteps .step.done").count() == 6
    fits(page)
    shot(page, "7_one_time_done")
    page.click("#oCancel")
    until(page, c, lambda: not page.is_visible("#onetime .box"))
    assert (tmp_path / "local app data" / "tinySA Updater" / "cache" / "zadig.ini").is_file()
    c.stop()


def test_one_time_update_waiting_and_cancel(browser, tmp_path, monkeypatch):
    from tinysa_updater import dfu
    tools = {n: (u, dfu.sha256(n.encode())) for n, (u, _h) in dfu.TOOLS.items()}
    monkeypatch.setattr(dfu, "TOOLS", tools)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    w = World(tmp_path, version="tinySA4_v1.4-200-gabc1234", sd_update=False)
    c, page = open_page(browser, w, tmp_path)
    c.tools_getter = lambda url, timeout=0: next(n for n, (u, _h) in tools.items() if u == url).encode()
    fake = FakeDfu(w, "tinySA4_v1.4-345-gf38c7d7")
    fake.in_update_mode = lambda: False               # the jog wheel step never happens
    c.dfu_runner = fake
    c.env.sleep = lambda s: time.sleep(0.05)
    c.connect("COM7")
    until(page, c, lambda: "TOO OLD" in page.text_content("#status"))
    c.update_target()
    c.one_time_update()
    page.wait_for_timeout(800)
    assert "Hold the jog wheel in" in page.text_content("#oSteps")
    fits(page)
    shot(page, "8_one_time_waiting")
    page.click("#oCancel")
    until(page, c, lambda: "CANCELED" in page.text_content("#status"))
    assert not fake.flashed
    page.click("#oCancel")                              # now CLOSE
    until(page, c, lambda: not page.is_visible("#onetime .box"))
    c.stop()


def test_delete_selected(browser, world, tmp_path):
    c, page = open_page(browser, world, tmp_path)
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 4)
    rows = page.locator("#rows tr")
    for i in (0, 1):
        box = rows.nth(i).bounding_box()
        page.mouse.click(box["x"] + 300, box["y"] + box["height"] / 2 - 3)
    page.wait_for_timeout(100)
    assert page.text_content("#bDelete") == "DELETE"
    page.click("#bDelete")
    page.wait_for_selector("#delbox.show")
    assert page.text_content("#dTitle") == "DELETE 2 FILES FROM THE SD CARD?"
    fits(page)
    shot(page, "10_delete_confirm")
    page.click("#dNo")                                           # cancel deletes nothing
    page.wait_for_timeout(300)
    assert len(list(world.card.iterdir())) == 4
    page.click("#bDelete")
    page.click("#dYes")
    until(page, c, lambda: "DELETED 2" in page.text_content("#status"))
    assert sorted(p.name for p in world.card.iterdir()) == ["SA_250412_211400.csv", "SA_250412_211500.bmp"]
    assert page.locator("#rows tr").count() == 2
    assert page.text_content("#bDelete") == "DELETE"
    fits(page)
    shot(page, "11_deleted")
    c.stop()


def test_reset_to_factory_defaults(browser, world, tmp_path):
    c, page = open_page(browser, world, tmp_path)
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 4)
    page.click("#bReset")
    page.wait_for_selector("#resetbox.show")
    fits(page)
    shot(page, "12_reset_box")
    page.click("#rNo")                                           # cancel sends nothing
    page.wait_for_timeout(300)
    assert "recall defaults" not in world.sim.log
    page.click("#bReset")
    page.click("#rPresets")
    page.click("#rYes")
    until(page, c, lambda: "FACTORY DEFAULTS" in page.text_content("#status"))
    assert world.sim.saved == {i: "defaults" for i in range(5)}
    assert len(list(world.card.iterdir())) == 4                  # files kept: that box was not ticked
    page.click("#bReset")
    page.click("#rFiles")
    page.click("#rYes")
    until(page, c, lambda: "4 FILES DELETED" in page.text_content("#status"))
    assert list(world.card.iterdir()) == []
    assert world.sim.log.index("recall defaults") < world.sim.log.index("save 0")
    fits(page)
    shot(page, "13_reset_done")
    c.stop()


def test_light_mode_and_many_files(browser, world, tmp_path):
    for i in range(40):
        (world.card / f"SA_2504{i:02d}_120000.csv").write_bytes(b"x" * (i + 1) * 100)
    (world.card / ("L" * 28 + ".csv")).write_bytes(b"x")    # a 32-character name, the longest the tinySA keeps
    c, page = open_page(browser, world, tmp_path, scheme="light")
    c.connect("COM7")
    until(page, c, lambda: page.locator("#rows tr").count() == 45)
    fits(page)                                                 # only the file list scrolls
    assert page.evaluate("document.getElementById('tbl').scrollHeight > document.getElementById('tbl').clientHeight")
    long_cell = page.locator("#rows td.name", has_text="L" * 28)
    assert long_cell.evaluate("e => e.scrollWidth <= e.clientWidth")    # the longest name is not cut off
    shot(page, "9_light_many_files")
    c.stop()
