"""
Playwright check: the game tabs' done/to-play marks, and the tabs sticking
under the app header once one of today's games is finished.

- fresh day, some done, all done; yesterday's progress does not count
- header, tabs and the Connections category title stack without gap or overlap
- finishing a game while scrolled down slides the tabs in
- no sideways overflow, no page errors

Run: python3 tests/nav_status.py
Requires: a local server on :8765 (python3 -m http.server 8765) and Chrome
(CHROME=/path/to/chrome) or playwright chromium. Everything off localhost is
blocked, so nothing reaches Firebase or the leaderboard. Screenshots land in
tests/screenshots/nav-status/.
"""
import datetime
import itertools
import json
import os
import shutil
import sys
import time

from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8765/"
SHOTS = os.path.join(os.path.dirname(__file__), "screenshots", "nav-status")
CHROME = os.environ.get("CHROME") or shutil.which("google-chrome")
GAMES = ["connections", "harf", "deduction", "scramble", "roothive"]

# Saved progress as each game writes it; `day` shifts it (-1 = yesterday)
SEED = """
([done, day]) => {
  const date = new Date(Date.now() + day * DAY_MS).toISOString().slice(0, 10);
  const n = getDayNumber() + day, out = {};
  const put = (k, s) => { out[k + n] = { ...s, puzzleDate: date }; };
  const has = g => done.includes(g);
  const cats = conn.puzzle.categories;
  put('conn_', { solved: has('connections') ? cats : cats.slice(0, 1), mistakes: 3, gameOver: has('connections'),
    correctCount: has('connections') ? 4 : 1 });
  if (has('harf')) put('harf_', { board: [harf.word.split ? harf.word.split('') : [...harf.word]], currentRow: 0,
    gameOver: true, evaluations: [[...harf.word].map(() => 'correct')], hintsUsed: 0, hintRows: [] });
  put('ded_', { cluesRevealed: 2, selections: {}, gameOver: has('deduction'), won: false });
  put('scr_', { placed: has('scramble') ? scr.puzzle.words : [], available: has('scramble') ? [] : scr.puzzle.words,
    moves: 1, hintsUsed: 0, gameOver: has('scramble'), won: has('scramble') });
  put('roothive_', { sig: hiveSignature(hive.puzzle), found: [], hints: {}, moons: 2,
    shown: {}, revealed: has('roothive') });
  localStorage.setItem('quraniq_state', JSON.stringify(out));
}
"""

STATE = """
() => {
  const box = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; };
  const nav = document.getElementById('mode-selector');
  const row = document.querySelector('.conn-solved-row.is-expanded.is-stuck');
  return { header: box(document.getElementById('header')), nav: box(nav), sticky: nav.classList.contains('is-sticky'),
    navScroll: nav.scrollWidth - nav.clientWidth,
    tabs: [...nav.querySelectorAll('.mode-tab')].map(t => ({ mode: t.dataset.mode, status: t.dataset.status,
      label: t.getAttribute('aria-label'), box: box(t), mark: box(t.querySelector('.mode-status')),
      text: box([...t.querySelectorAll('.mode-name, .mode-name-short')].find(n => n.offsetWidth)) })),
    cat: row && { head: box(row.querySelector('.conn-solved-header')), title: box(row.querySelector('.conn-solved-category')) },
    y: scrollY, mode: app.currentMode, overflow: document.documentElement.scrollWidth - innerWidth };
}
"""

fails = []


def check(ok, tag, detail):
    if not ok:
        fails.append(f"{tag}: {detail}")
        print("  FAIL", tag, detail)


def route(r):
    url = r.request.url
    if not url.startswith(BASE_URL):
        return r.abort()
    if "/data/daily" in url:  # whatever is checked in, serve it as today's
        data = r.fetch().json()
        data["date"] = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        return r.fulfill(json=data)
    return r.continue_()


def open_page(browser, w, h, fs, theme, touch):
    ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch,
                              device_scale_factor=2 if touch else 1, service_workers="block")
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.route("**/*", route)
    seen = json.dumps({g: True for g in GAMES})
    page.add_init_script(f"""localStorage.setItem('quraniq_onboarded','1');
      localStorage.setItem('quraniq_help_seen','{seen}');
      localStorage.setItem('quraniq-font-size','{fs}'); localStorage.setItem('quraniq_theme','{theme}');""")
    load(page)
    return ctx, page


def load(page, hash_="connections"):
    page.goto(f"{BASE_URL}?r={time.time()}#{hash_}", wait_until="load")  # a hash change alone would not reload
    page.wait_for_function("conn.puzzle && harf.word && ded.puzzle && scr.puzzle && hive.puzzle")
    page.wait_for_timeout(400)


def seed(page, done, day=0, hash_="connections"):
    page.evaluate(SEED, [done, day])
    load(page, hash_)


def marks(page, tag, done):
    s = page.evaluate(STATE)
    got = [t["mode"] for t in s["tabs"] if t["status"] == "done"]
    check(got == done, tag, f"done tabs {got}, expected {done}")
    check(s["sticky"] == bool(done), tag, f"sticky={s['sticky']}")
    check(s["overflow"] <= 0 and s["navScroll"] <= 0, tag, f"overflow {s['overflow']} {s['navScroll']}")
    for a, b in zip(s["tabs"], s["tabs"][1:] + [None]):
        m, t = a["mark"], a["box"]
        check(m["w"] > 7 and m["t"] >= t["t"] and m["r"] <= t["r"] + .5, tag, f"mark outside tab {a}")
        check(m["b"] <= a["text"]["t"] + 1 or m["r"] <= a["text"]["l"] + 1, tag, f"mark on the name {a}")
        check(("completed today" in a["label"]) == (a["status"] == "done"), tag, a["label"])
        check(t["h"] >= 44, tag, f"tab too small {t}")
        if b:
            check(t["r"] <= b["box"]["l"] + .5, tag, "tabs overlap")
    return s


def run(browser, w, h, fs, theme, touch=True):
    tag = f"{w}x{h}-fs{fs}-{theme}"
    print(tag)
    ctx, page = open_page(browser, w, h, fs, theme, touch)
    shot = lambda name: page.screenshot(path=f"{SHOTS}/{tag}-{name}.png")
    tap = (lambda l: l.tap()) if touch else (lambda l: l.click())

    def to(y):
        page.evaluate("y => scrollTo(0, y)", y)
        page.wait_for_timeout(450)

    # Fresh day; then the same with yesterday's games all done
    marks(page, tag + " fresh", [])
    shot("0-fresh")
    seed(page, GAMES, day=-1)
    marks(page, tag + " yesterday done", [])
    seed(page, [])
    marks(page, tag + " in progress", [])
    page.evaluate("document.body.style.paddingBottom = '2000px'")
    to(300)
    s = page.evaluate(STATE)
    check(s["nav"]["b"] < 0, tag, "tabs should scroll away before any game is finished")

    # Some done
    mixed = ["connections", "deduction"]
    seed(page, mixed)
    marks(page, tag + " mixed", mixed)
    shot("1-mixed")
    page.evaluate("expandAllConnRows()")
    page.wait_for_timeout(600)
    top = page.evaluate("document.querySelector('.conn-solved-row').getBoundingClientRect().top + scrollY")

    def stacked(label):
        s = page.evaluate(STATE)
        check(abs(s["nav"]["t"] - s["header"]["b"]) < .6, tag, f"{label}: tabs not under header {s['nav']} {s['header']}")
        c = s["cat"]
        check(bool(c), tag, f"{label}: no stuck category title")
        if c:
            check(abs(c["head"]["t"] - s["nav"]["b"]) < .6, tag, f"{label}: title {c['head']['t']} vs tabs {s['nav']['b']}")
            check(c["title"]["t"] >= s["nav"]["b"], tag, f"{label}: title covered by tabs")
            # every pixel row from the header down to the title is header, tabs or title: no gap
            bad = page.evaluate("""y => { for (let i = 1; i < y; i++)
                if (!document.elementFromPoint(innerWidth / 2, i)?.closest('#header, #mode-selector, .conn-solved-header')) return i;
                return 0; }""", (c["title"]["t"] + c["title"]["b"]) / 2)
            check(not bad, tag, f"{label}: gap at y={bad}")
        return s

    to(top + 150)
    stacked("mid-verse")
    shot("2-stuck")

    # While compacting, title and tabs never overlap
    to(0)
    worst = page.evaluate("""async y => { let worst = 99; const t0 = performance.now(); scrollTo(0, y);
      while (performance.now() - t0 < 400) { await new Promise(requestAnimationFrame);
        worst = Math.min(worst, document.querySelector('.conn-solved-category').getBoundingClientRect().top
          - document.getElementById('mode-selector').getBoundingClientRect().bottom); }
      return worst; }""", top + 150)
    check(worst >= 0, tag, f"title under the tabs while compacting ({worst})")

    # Text size changed while stuck
    for size in (1, 2, 0, int(fs)):
        page.evaluate("s => applyFontSize(s)", size)
        page.wait_for_timeout(500)
        s = page.evaluate(STATE)
        check(abs(s["nav"]["t"] - s["header"]["b"]) < .6, tag, "tabs moved on text size change")
        if s["cat"]:
            check(abs(s["cat"]["head"]["t"] - s["nav"]["b"]) < .6, tag, f"gap after text size {size}")

    # Switch games from deep in the page: same switch as ever, opening at the top
    to(top + 150)
    for mode in ("harf", "deduction", "scramble", "roothive", "connections"):
        tap(page.locator(f"#tab-{mode}"))
        page.wait_for_timeout(150)
        s = page.evaluate(STATE)
        check(s["mode"] == mode and s["y"] == 0, tag, f"tap {mode}: {s['mode']} at {s['y']}")
        check(page.evaluate("document.querySelector('.game-mode.active').id") == mode + "-game", tag, "wrong panel")
    to(top + 150)
    before = page.evaluate("scrollY")
    tap(page.locator("#tab-connections"))
    page.wait_for_timeout(150)
    check(page.evaluate("scrollY") == before > 0, tag,
          f"tapping the open game's tab moved the page {before} {page.evaluate('[scrollY, document.documentElement.scrollHeight, document.querySelectorAll(`.is-expanded`).length]')}")

    # Reset (new day while the page is open)
    page.evaluate("() => { window.__d = getDayNumber; getDayNumber = () => __d() + 1; updateNavStatus(); }")
    s = page.evaluate(STATE)
    check(all(t["status"] == "pending" for t in s["tabs"]), tag, "marks kept on a new day")
    page.evaluate("() => { getDayNumber = __d; }")

    # All done
    seed(page, GAMES, hash_="roothive")
    marks(page, tag + " all", GAMES)
    shot("3-all-done")

    # Finish Connections for real from down the page: tabs slide in, titles move with them
    seed(page, [])
    page.evaluate("""() => { const rest = conn.puzzle.categories.slice(1);
      conn.solved = conn.puzzle.categories.slice(0, 3); conn.items = rest[2].items; conn.selected = [...conn.items];
      renderConnections(); renderSolvedRows(); expandAllConnRows();
      document.body.style.paddingBottom = '2000px'; }""")  # rows re-render collapsed: keep the page tall
    page.wait_for_timeout(500)
    to(top + 150)
    check(page.evaluate(STATE)["nav"]["b"] < 0, tag, "tabs stuck too early")
    ys = page.evaluate("""async () => { submitConnections(); const out = [], t0 = performance.now();
      while (performance.now() - t0 < 400) { await new Promise(requestAnimationFrame);
        out.push(document.getElementById('mode-selector').getBoundingClientRect().top); }
      return out; }""")
    check(len([y for y in ys if min(ys) + 1 < y < max(ys) - 1]) >= 2, tag, f"no slide-in {ys[:4]}..{ys[-1:]}")
    s = page.evaluate(STATE)
    check(s["sticky"] and abs(s["nav"]["t"] - s["header"]["b"]) < .6, tag, "tabs did not stick on completion")
    check(s["tabs"][0]["status"] == "done", tag, "tab not marked on completion")

    check(not page.errors, tag, f"page errors {page.errors}")
    ctx.close()


def main():
    os.makedirs(SHOTS, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        for (w, h), fs, theme in itertools.product([(443, 896), (360, 740)], "012", ["dark", "light"]):
            run(browser, w, h, fs, theme)
        for theme in ("light", "dark"):
            run(browser, 1280, 800, "0", theme, touch=False)
        browser.close()
    print("FAILED" if fails else "All navbar checks passed.")
    return bool(fails)


if __name__ == "__main__":
    sys.exit(main())
