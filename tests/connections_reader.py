"""
Playwright check: reading a long verse in an expanded Connections category.

- the category header sticks below the app header, compacts without changing
  the layout, and releases at the end of its own category
- the Previous/Next bar takes no width from the verse and works by touch
- no sideways overflow, no page errors

Run: python3 tests/connections_reader.py
Requires: a local server on :8765 (python3 -m http.server 8765) and Chrome
(CHROME=/path/to/chrome) or playwright chromium. Uses fixed puzzle data
(data/history/2026-12-19.json, which has 2:62). Screenshots land in
tests/screenshots/connections-reader/.
"""
import itertools
import os
import re
import shutil
import sys

from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8765/"
SHOTS = os.path.join(os.path.dirname(__file__), "screenshots", "connections-reader")
CHROME = os.environ.get("CHROME") or shutil.which("google-chrome")
BLOCK = re.compile(r"gstatic\.com/firebasejs|firebaseio|google-analytics|googletagmanager|quranicaudio|qurancdn|everyayah")

SETUP = """
async () => {
  const res = await fetch('/data/history/2026-12-19.json');
  const data = await res.json();
  const cats = (data.connections || data.puzzle || data).categories;
  const long = cats.findIndex(c => c.items.some(i => i.ref === '2:62'));
  const order = [cats[long], ...cats.filter((_, i) => i !== long)];
  conn.puzzle = { id: 'daily', categories: cats };
  conn.gameOver = false;
  conn.solved = order.slice(0, 2).map(c => ({ ...c }));
  conn.items = cats.filter(c => !order.slice(0, 2).includes(c)).flatMap(c => c.items);
  renderConnections();
  renderSolvedRows();
  return order[0].items.findIndex(i => i.ref === '2:62');
}
"""

STATE = """
() => {
  const app = document.getElementById('header').getBoundingClientRect();
  const rows = [...document.querySelectorAll('.conn-solved-row')].map(row => {
    const r = row.getBoundingClientRect();
    const h = row.querySelector('.conn-solved-header');
    const hb = h.getBoundingClientRect();
    const t = row.querySelector('.conn-solved-category').getBoundingClientRect();
    const bar = row.querySelector('.verse-nav-bar').getBoundingClientRect();
    return { top: r.top, bottom: r.bottom, height: r.height, width: r.width,
      stuck: row.classList.contains('is-stuck'),
      headTop: hb.top, headBottom: hb.bottom, titleTop: t.top, titleBottom: t.bottom, titleH: t.height,
      slides: row.querySelector('.verse-slides').getBoundingClientRect().width,
      barTop: bar.top, barBottom: bar.bottom,
      word: row.querySelector('.verse-nav-word').textContent,
      pill: row.querySelector('.verse-pill.active').textContent,
      count: row.querySelector('.verse-nav-count').textContent };
  });
  return { app: app.bottom, vh: innerHeight, y: scrollY, rows,
           overflow: document.documentElement.scrollWidth - innerWidth };
}
"""

fails = []


def check(ok, label, detail=""):
    if not ok:
        fails.append(f"{label} {detail}")
        print("  FAIL", label, detail)


def run(browser, w, h, fs, theme, touch=True):
    tag = f"{w}x{h}-fs{fs}-{theme}"
    print(tag)
    ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=touch,
                              is_mobile=touch, device_scale_factor=2 if touch else 1)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route(BLOCK, lambda r: r.abort())
    page.add_init_script(f"""localStorage.setItem('quraniq_onboarded','1');
      localStorage.setItem('quraniq-font-size','{fs}');""")
    page.goto(BASE_URL, wait_until="load")
    page.wait_for_function("conn.puzzle !== null")
    page.evaluate("t => document.documentElement.setAttribute('data-theme', t)", theme)
    long_idx = page.evaluate(SETUP)
    page.wait_for_timeout(900)
    page.evaluate("document.querySelectorAll('.modal').forEach(m => closeModal(m.id))")
    page.wait_for_timeout(300)
    tap = (lambda l: l.tap()) if touch else (lambda l: l.click())
    cdp = ctx.new_cdp_session(page)

    def scroll(dy):
        """A finger drag (real touch events), or the wheel on desktop."""
        if not touch:
            page.mouse.move(w / 2, h / 2)
            page.mouse.wheel(0, dy)
        else:
            x, left = w / 2, dy
            while left > 0:
                step = min(left, h * 0.5)
                y = h * 0.8
                cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
                for i in range(1, 16):
                    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y - step * i / 15}]})
                    page.wait_for_timeout(16)
                page.wait_for_timeout(120)  # hold, so there is no fling
                cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                left -= step
        page.wait_for_timeout(500)

    def to(y):
        page.evaluate("y => scrollTo(0, y)", y)
        page.wait_for_timeout(450)

    rows = page.locator(".conn-solved-row")
    tap(rows.nth(0).locator(".conn-solved-header"))
    tap(rows.nth(0).locator(".verse-pill").nth(long_idx))
    try:
        page.wait_for_selector(".verse-slide.active .wbw-word", timeout=10000)
    except Exception:
        print("  (word-by-word API unavailable; using static verse)")
    page.evaluate("setRowExpanded(document.getElementById('carousel-1'), true)")
    page.wait_for_timeout(600)
    to(0)
    s0 = page.evaluate(STATE)
    a0 = s0["rows"][0]
    check(not a0["stuck"], tag, "header compact at rest")
    page.screenshot(path=f"{SHOTS}/{tag}-0-rest.png")
    check(a0["slides"] >= a0["width"] - 26, tag, f"verse not full width: {a0['slides']} of {a0['width']}")

    # mid-verse
    scroll(a0["top"] - s0["app"] + 330)
    s = page.evaluate(STATE)
    a, b = s["rows"]
    check(a["stuck"] and not b["stuck"], tag, "wrong stuck state mid-verse")
    check(abs(a["headTop"] - s["app"]) < 1.5, tag, f"not stuck below app header {a['headTop']}")
    check(a["titleTop"] >= s["app"], tag, f"title covered {a['titleTop']} < {s['app']}")
    check(a["titleH"] < a0["titleH"], tag, "title did not compact")
    check(abs(a["height"] - a0["height"]) < 1, tag, "sticking changed layout height")
    if a["bottom"] > s["vh"] + 30:
        check(abs(a["barBottom"] - s["vh"]) < 1.5, tag, f"bar not at screen bottom {a['barBottom']}")
    hit = page.evaluate("""y => document.elementFromPoint(innerWidth/2, y)?.closest('.conn-solved-header,#header')?.className""",
                        (a["titleTop"] + a["titleBottom"]) / 2)
    check(hit == "conn-solved-header", tag, f"title not on top: {hit}")
    page.screenshot(path=f"{SHOTS}/{tag}-1-sticky.png")

    # end of category 1: header leaves with it
    to(s["y"] + a["bottom"] - s["app"] - 30)
    s = page.evaluate(STATE)
    check(s["rows"][0]["headTop"] < s["app"] - 5, tag, "header 1 not released at category end")
    page.screenshot(path=f"{SHOTS}/{tag}-2-handover.png")
    to(s["y"] + 280)
    s = page.evaluate(STATE)
    a, b = s["rows"]
    check(b["stuck"] and abs(b["headTop"] - s["app"]) < 1.5, tag, "header 2 not stuck in its category")
    check(a["headBottom"] < s["app"], tag, "header 1 still visible in category 2")

    # Next / Previous by touch from deep in the verse
    to(a0["top"] - s0["app"] + 330)
    before = page.evaluate(STATE)["rows"][0]
    row = rows.nth(0)
    for sel in (".verse-nav-prev", ".verse-nav-next"):
        bb = row.locator(sel).bounding_box()
        check(bb["width"] >= 44 and bb["height"] >= 44, tag, f"{sel} too small {bb}")
        check(bb["x"] >= 0 and bb["x"] + bb["width"] <= w, tag, f"{sel} off screen {bb}")
    nb = row.locator(".verse-nav-next").bounding_box()
    cx, cy = nb["x"] + nb["width"] / 2, nb["y"] + nb["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()  # held, for the :active look
    page.wait_for_timeout(250)
    page.screenshot(path=f"{SHOTS}/{tag}-3-pressed.png")
    page.mouse.move(cx, cy - 200)
    page.mouse.up()    # released elsewhere: must not navigate
    check(page.evaluate(STATE)["rows"][0]["count"] == before["count"], tag, "cancelled press navigated")
    (page.touchscreen.tap if touch else page.mouse.click)(cx, cy)
    page.wait_for_timeout(500)
    s = page.evaluate(STATE)
    a = s["rows"][0]
    check(a["count"] != before["count"] and a["word"] == a["pill"] != before["word"], tag, "Next did not move")
    top = page.evaluate("document.querySelector('.verse-slide.active').getBoundingClientRect().top")
    check(s["app"] <= top < s["vh"] * 0.5, tag, f"new verse does not start on screen: {top}")
    tap(row.locator(".verse-nav-prev"))
    page.wait_for_timeout(400)
    a = page.evaluate(STATE)["rows"][0]
    check(a["count"] == before["count"], tag, "Previous did not return")

    # swipe still works
    if touch:
        for x1, x2, want in ((0.8, 0.3, "next"), (0.3, 0.8, "back")):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": w * x1, "y": h * 0.5}]})
            for i in range(1, 9):
                cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [
                    {"x": w * (x1 + (x2 - x1) * i / 8), "y": h * 0.5}]})
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            page.wait_for_timeout(400)
            c = page.evaluate(STATE)["rows"][0]["count"]
            check((c == before["count"]) == (want == "back"), tag, f"swipe {want}: {c}")

    # the compacting is animated, and a verse taller than 2000px keeps its header
    page.evaluate("document.querySelector('.verse-slide.active').style.paddingBottom = '3000px'")
    to(0)
    sizes = page.evaluate("""async y => {
      const t = document.querySelector('.conn-solved-category'), out = [];
      scrollTo(0, y);
      const t0 = performance.now();
      while (performance.now() - t0 < 500) {
        await new Promise(requestAnimationFrame);
        out.push(t.getBoundingClientRect().height);
      }
      return out; }""", a0["top"] + 2800)
    mid = [x for x in sizes if min(sizes) + 0.3 < x < max(sizes) - 0.3]
    check(len(mid) >= 2, tag, f"compacting not animated ({len(mid)} in-between frames)")
    s = page.evaluate(STATE)
    check(abs(s["rows"][0]["headTop"] - s["app"]) < 1.5, tag, "header released early in a very long verse")
    page.evaluate("document.querySelector('.verse-slide.active').style.paddingBottom = ''")

    # collapse from the stuck header keeps the row on screen
    to(a0["top"] - s0["app"] + 400)
    s = page.evaluate(STATE)
    a = s["rows"][0]
    y = (a["titleTop"] + a["titleBottom"]) / 2
    (page.touchscreen.tap if touch else page.mouse.click)(w / 2, y)
    page.wait_for_timeout(600)
    s = page.evaluate(STATE)
    check(s["app"] <= s["rows"][0]["top"] < s["vh"], tag, f"collapsed row off screen {s['rows'][0]['top']}")
    check(s["overflow"] <= 0, tag, f"sideways overflow {s['overflow']}")
    check(not errors, tag, f"page errors {errors}")
    ctx.close()


def main():
    os.makedirs(SHOTS, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        for (w, h), fs, theme in itertools.product([(443, 896), (360, 740)], "012", ["dark", "light"]):
            run(browser, w, h, fs, theme)
        run(browser, 1280, 800, "0", "light", touch=False)
        browser.close()
    print("FAILED" if fails else "All Connections reader checks passed.")
    return bool(fails)


if __name__ == "__main__":
    sys.exit(main())
