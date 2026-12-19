"""
Playwright check: reading a long verse in an expanded Connections category.

- the category header sticks below the app header, compacts without changing
  the layout, and releases at the end of its own category
- the four word chips dock under the title in one line, switch word by touch,
  mark the current word and leave together with the title
- the arrow bar runs right to left (left = next), goes round at both ends and
  shows that it will; swiping follows the arrows (left = next)
- text on the four category colours is readable in dark and light
- no sideways overflow, no page errors

Run: python3 tests/connections_reader.py        (cases run in parallel)
Requires: a local server on :8765 (python3 -m http.server 8765) and Chrome
(CHROME=/path/to/chrome) or playwright chromium. Uses fixed puzzle data
(data/history/2026-12-19.json, which has 2:62). Screenshots land in
tests/screenshots/connections-reader/.
"""
import glob
import itertools
import json
import multiprocessing
import os
import re
import shutil
import sys

from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8765/"
SHOTS = os.environ.get("SHOTS") or os.path.join(os.path.dirname(__file__), "screenshots", "connections-reader")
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

CONTRAST = r"""
() => {
  const parse = c => { const m = c.match(/[\d.]+/g).map(Number); return m.length < 4 ? [...m.slice(0,3), 1] : m; };
  const over = (a, b) => a.slice(0,3).map((v, i) => v * a[3] + b[i] * (1 - a[3]));
  const lum = c => { const f = c.map(v => (v /= 255) <= .03928 ? v/12.92 : ((v+.055)/1.055)**2.4); return .2126*f[0]+.7152*f[1]+.0722*f[2]; };
  // colour of `el`'s text and of what is behind it, with every ancestor's opacity applied
  const ratio = el => {
    const row = el.closest('.conn-solved-row'), chain = [];
    for (let e = el; e !== row.parentElement; e = e.parentElement) chain.unshift(e);
    const paint = (i, under) => { const s = getComputedStyle(chain[i]), o = chain[i] === el || !chain[i].matches('.verse-dock') ? +s.opacity : 1;
      let bg = over(parse(s.backgroundColor), under), fg = bg;
      if (i === chain.length - 1) fg = over(parse(s.color), bg); else [fg, bg] = paint(i + 1, bg);
      return [over([...fg, o], under), over([...bg, o], under)]; };
    const [f, b] = paint(0, [128,128,128]).map(lum);
    return +((Math.max(f,b)+.05)/(Math.min(f,b)+.05)).toFixed(2); };
  const out = {};
  for (const row of document.querySelectorAll('.conn-solved-row')) {
    const o = out[row.classList[1]] = {};
    for (const [k, s] of Object.entries({ title: '.conn-solved-category', chip: '.verse-pill:not(.active)', chipActive: '.verse-pill.active',
      dockChip: '.dock-chip:not(.active) .dock-chip-text', dockActive: '.dock-chip.active .dock-chip-text',
      word: '.verse-slide.active .verse-slide-word', gloss: '.verse-slide.active .verse-slide-meaning', ref: '.verse-slide.active .verse-ref-link',
      verse: '.verse-slide.active .wbw-fallback', translation: '.verse-slide.active .verse-slide-en', hint: '.verse-slide.active .verse-reveal-hint', count: '.verse-nav-count' })) {
      const el = row.querySelector(s); if (el) o[k] = ratio(el); } }
  return out; }
"""

# Every four-word set ever published must fit the docked line
FIT = """
(sets) => {
  const row = document.querySelector('.conn-solved-row.is-expanded'), dock = row.querySelector('.verse-dock');
  const texts = [...dock.querySelectorAll('.dock-chip-text')], keep = texts.map(t => t.textContent);
  const out = { over: [], small: 99, shrunk: 0, cut: 0 };
  for (const set of sets) {
    texts.forEach((t, i) => { t.textContent = set[i]; });
    fitDock(row);
    if (dock.scrollWidth > dock.clientWidth) out.over.push(set);
    if (dock.classList.contains('is-tight')) { out.cut++; continue; }
    if (dock.style.getPropertyValue('--dock-fit')) out.shrunk++;
    out.small = Math.min(out.small, parseFloat(getComputedStyle(texts[0]).fontSize));
  }
  texts.forEach((t, i) => { t.textContent = keep[i]; });
  fitDock(row);
  return out;
}
"""

DOCK = """
() => document.querySelectorAll('.conn-solved-row').values().map(row => {
  const b = e => { const r = e.getBoundingClientRect(); return { t: r.top, b: r.bottom, l: r.left, r: r.right }; };
  const dock = row.querySelector('.verse-dock');
  return { on: getComputedStyle(dock).visibility === 'visible', box: b(dock), row: b(row),
    title: b(row.querySelector('.conn-solved-category')), reader: b(row.querySelector('.verse-reader')),
    chips: [...dock.children].map(c => ({ ...b(c), active: c.classList.contains('active'), text: c.textContent })),
    pill: [...row.querySelectorAll('.verse-pill')].findIndex(p => p.classList.contains('active')) };
}).toArray()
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
    check(not any(d["on"] for d in page.evaluate(DOCK)), tag, "chips docked at rest")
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

    # docked chips
    d, d2 = page.evaluate(DOCK)
    check(d["on"] and not d2["on"], tag, "chips not docked mid-verse")
    check(len(d["chips"]) == 4 and [c["active"] for c in d["chips"]].index(True) == d["pill"] == long_idx, tag, "wrong chip marked")
    check(d["title"]["b"] <= d["box"]["t"] + 1, tag, f"chips overlap title {d['title']} {d['box']}")
    check(all(c["l"] >= 0 and c["r"] <= w and c["b"] - c["t"] >= 43.5 and c["r"] - c["l"] >= 43.5 for c in d["chips"]),
          tag, f"docked chip off screen or small {d['chips']}")
    check(all(p["l"] >= n["r"] - .5 for p, n in zip(d["chips"], d["chips"][1:])), tag, "docked chips overlap or not right to left")
    print(f"  stack: header {s['app']:.0f}, title to {d['box']['t']:.0f}, chips to {d['box']['b']:.0f} of {h}")
    gap = page.evaluate("""y => { for (let i = 1; i < y; i++) for (const x of [12, innerWidth / 2, innerWidth - 12])
        if (!document.elementFromPoint(x, i)?.closest('#header, .conn-sticky-head')) {
          if (x === innerWidth / 2 || document.elementFromPoint(x, i)?.closest('.verse-carousel')) return [x, i]; }
        return 0; }""", d["box"]["b"] - 1)
    check(not gap, tag, f"verse shows through the stack at {gap}")

    # tap every docked chip from deep in the verse: switches, starts the verse right under the dock
    for i in (3, 0, 1, 2, long_idx):
        to(s["y"])
        c = page.evaluate(DOCK)[0]["chips"][i]
        (page.touchscreen.tap if touch else page.mouse.click)((c["l"] + c["r"]) / 2, (c["t"] + c["b"]) / 2)
        page.wait_for_timeout(350)
        d = page.evaluate(DOCK)[0]
        r = page.evaluate(STATE)["rows"][0]
        check(d["chips"][i]["active"] and d["pill"] == i and r["word"] == d["chips"][i]["text"], tag, f"docked chip {i} did not switch")
        check(d["on"] and -2 <= d["reader"]["t"] - d["box"]["b"] < 12 or d["reader"]["t"] > d["box"]["b"], tag,
              f"verse {i} starts at {d['reader']['t']}, dock ends {d['box']['b']}")

    # docking and undocking: layout never moves, verse is never covered at the switch
    jump = page.evaluate("""async () => {
      const row = document.querySelector('.conn-solved-row'), rd = row.querySelector('.verse-reader'), dock = row.querySelector('.verse-dock');
      const start = scrollY + rd.getBoundingClientRect().top - dock.getBoundingClientRect().bottom, out = { moved: 0, covered: 0, flips: 0 };
      let last = null, abs = null;
      for (const dir of [1, -1]) for (let i = -25; i <= 25; i++) {
        scrollTo(0, start + i * 2 * dir);
        await new Promise(requestAnimationFrame); await new Promise(requestAnimationFrame);
        const on = row.classList.contains('is-docked'), y = rd.getBoundingClientRect().top + scrollY;
        if (abs !== null) out.moved = Math.max(out.moved, Math.abs(y - abs));
        abs = y;
        if (last !== null && on !== last) { out.flips++; out.covered = Math.max(out.covered, dock.getBoundingClientRect().bottom - rd.getBoundingClientRect().top); }
        last = on; }
      return out; }""")
    check(jump["moved"] < .6 and jump["flips"] == 2 and jump["covered"] <= 2.5, tag, f"docking jumps: {jump}")
    to(s["y"])
    s = page.evaluate(STATE)
    a = s["rows"][0]

    # end of category 1: header leaves with it
    to(s["y"] + a["bottom"] - s["app"] - 30)
    s = page.evaluate(STATE)
    check(s["rows"][0]["headTop"] < s["app"] - 5, tag, "header 1 not released at category end")
    d, d2 = page.evaluate(DOCK)
    check(d["box"]["b"] <= d["row"]["b"] + .6 and d["box"]["b"] <= d2["row"]["t"], tag, "docked chips hang over the next category")
    check(abs(d["box"]["b"] - d["row"]["b"]) < 1, tag, f"title and chips did not leave together {d['box']} {d['row']}")
    page.screenshot(path=f"{SHOTS}/{tag}-2-handover.png")
    to(s["y"] + 280)
    s = page.evaluate(STATE)
    a, b = s["rows"]
    check(b["stuck"] and abs(b["headTop"] - s["app"]) < 1.5, tag, "header 2 not stuck in its category")
    check(a["headBottom"] < s["app"], tag, "header 1 still visible in category 2")

    # Next / Previous by touch from deep in the verse: next is on the left
    to(a0["top"] - s0["app"] + 330)
    before = page.evaluate(STATE)["rows"][0]
    row = rows.nth(0)
    bar = row.locator(".verse-nav-bar")
    check(not re.search("prev|next", bar.inner_text(), re.I), tag, "words on the arrows")
    nx, pv = row.locator(".verse-nav-next"), row.locator(".verse-nav-prev")
    check(nx.bounding_box()["x"] < w / 2 < pv.bounding_box()["x"], tag, "arrows not mirrored")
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

    # ends: the arrow looks different, says so, and goes round
    def count():
        return page.evaluate(STATE)["rows"][0]["count"]
    for i in range(4):
        row.locator(".verse-pill").nth(i).evaluate("e => e.click()")
        check(nx.evaluate("e => e.classList.contains('is-end')") == (i == 3), tag, f"left arrow end mark at {i + 1}")
        check(pv.evaluate("e => e.classList.contains('is-end')") == (i == 0), tag, f"right arrow end mark at {i + 1}")
        check(nx.get_attribute("aria-label").startswith("Next word") and pv.get_attribute("aria-label").startswith("Previous word"), tag, "labels")
        if i in (0, 3):
            page.mouse.move(1, 1)
            page.wait_for_timeout(300)
            bar.screenshot(path=f"{SHOTS}/{tag}-4-bar-word{i + 1}.png")
        tap(nx)
        check(count() == f"{(i + 1) % 4 + 1} of 4", tag, f"left arrow from {i + 1}: {count()}")
        tap(pv)
        check(count() == f"{i + 1} of 4", tag, f"right arrow back to {i + 1}: {count()}")
    row.locator(".verse-pill").nth(0).evaluate("e => e.click()")
    tap(pv)
    check(count() == "4 of 4", tag, "right arrow from the first word")
    row.locator(".verse-pill").nth(long_idx).evaluate("e => e.click()")
    to(a0["top"] - s0["app"] + 330)

    # swipe goes the way the arrow points: left = next, right = previous
    if touch:
        for x1, x2, step in ((0.8, 0.3, 1), (0.3, 0.8, 0), (0.3, 0.8, -1), (0.8, 0.3, 0)):
            want = f"{(long_idx + step) % 4 + 1} of 4"
            cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": w * x1, "y": h * 0.5}]})
            for i in range(1, 9):
                cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [
                    {"x": w * (x1 + (x2 - x1) * i / 8), "y": h * 0.5}]})
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            page.wait_for_timeout(400)
            c = page.evaluate(STATE)["rows"][0]["count"]
            check(c == want, tag, f"swipe {'left' if x2 < x1 else 'right'}: {c}, not {want}")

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

    # all four colours, all expanded
    page.evaluate("""() => { conn.solved = conn.puzzle.categories.map(c => ({ ...c })); conn.items = [];
      renderConnections(); renderSolvedRows(); expandAllConnRows(); }""")
    page.wait_for_timeout(700)
    ratios = page.evaluate(CONTRAST)
    check(len(ratios) == 4, tag, f"colours {list(ratios)}")
    for colour, r in ratios.items():
        for part in ("title", "chip", "dockChip", "dockActive", "word", "gloss", "ref", "verse", "translation", "count"):
            check(r[part] >= 4.5, tag, f"contrast {colour} {part} {r[part]}")
    if fs == "2" and h == 896:
        print("  contrast", ratios)
    for i in range(4):
        top = page.evaluate("i => document.querySelectorAll('.conn-solved-row')[i].querySelector('.verse-slide.active .verse-slide-en').getBoundingClientRect().top + scrollY", i)
        to(top - 220)
        d = page.evaluate(DOCK)
        check([k for k, x in enumerate(d) if x["on"] and x["box"]["t"] > 0 and x["box"]["b"] < 400] == [i], tag, f"dock of category {i + 1}")
        page.screenshot(path=f"{SHOTS}/{tag}-5-{list(ratios)[i]}.png")
    fit = page.evaluate(FIT, published_sets())
    print("  docked text", fit)
    check(not fit["over"] and fit["cut"] <= 1 and fit["small"] >= 12, tag, f"words too long for the dock: {fit}")
    s = page.evaluate(STATE)
    check(s["overflow"] <= 0, tag, f"sideways overflow {s['overflow']}")
    check(not errors, tag, f"page errors {errors}")
    ctx.close()


def published_sets():
    sets = {}
    for path in glob.glob(os.path.join(os.path.dirname(__file__), "..", "data", "history", "*.json")):
        with open(path) as f:
            data = json.load(f)
        for cat in (data.get("connections") or data.get("puzzle") or data).get("categories", []):
            words = tuple(i["ar"] if isinstance(i, dict) else i for i in cat["items"])
            if len(words) == 4:
                sets[words] = 1
    return [list(w) for w in sets]


def case(args):
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        run(browser, *args)
        browser.close()
    return fails


def main():
    os.makedirs(SHOTS, exist_ok=True)
    cases = [(w, h, fs, theme) for (w, h), fs, theme in
             itertools.product([(443, 896), (360, 740)], "012", ["dark", "light"])]
    cases.append((1280, 800, "0", "light", False))
    with multiprocessing.Pool(min(6, (os.cpu_count() or 1) + 2), maxtasksperchild=1) as pool:
        failed = [f for fs in pool.imap_unordered(case, cases, chunksize=1) for f in fs]
    print("FAILED\n" + "\n".join(failed) if failed else "All Connections reader checks passed.")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
