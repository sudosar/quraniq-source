"""
Playwright check: the results sheet shared by every game.

- fits the screen at every size; the header and actions stay on screen, the
  verse card is never cut, and the rest scrolls with a visible "More" button
- X, backdrop tap, swipe down, grab handle and Escape close it; a short drag or
  scrolling back up does not; "View Results & Share" opens it again unchanged
- "Next game" goes to the next unplayed game, and reads "Done" when none is left
- share, copy and auto-play still work; no sideways overflow, no page errors

Run: python3 tests/results_sheet.py
Same requirements as nav_status.py (server on :8765, Chrome), whose page set-up
and saved progress it reuses. Screenshots land in tests/screenshots/results-sheet/.
"""
import os
import sys

from playwright.sync_api import sync_playwright

import nav_status as nav
from nav_status import CHROME, GAMES, check, fails

SHOTS = os.path.join(os.path.dirname(__file__), "screenshots", "results-sheet")

# The owner's result: solved in 1 after 4 hints
HINTED_HARF = """
() => {
  const s = JSON.parse(localStorage.getItem('quraniq_state')), k = Object.keys(s).find(k => k.startsWith('harf_'));
  const n = [...harf.word].length, w = [...harf.word];
  s[k] = { ...s[k], board: Array(5).fill(w), hintsUsed: 4, hintRows: [0, 1, 2, 3], currentRow: 4,
    evaluations: [0, 1, 2, 3].map(h => w.map((_, i) => i === h % n ? 'correct' : 'absent')).concat([w.map(() => 'correct')]) };
  localStorage.setItem('quraniq_state', JSON.stringify(s));
}
"""

# nav_status leaves Root Hive's result card out; with a few words found it has one
HIVE_CARD = """
() => {
  const s = JSON.parse(localStorage.getItem('quraniq_state')), k = Object.keys(s).find(k => k.startsWith('roothive_'));
  if (!s[k].revealed) return;
  Object.assign(s[k], { found: hive.puzzle.words.slice(0, 6).map(w => w.w), shown: { revealed: true } });
  localStorage.setItem('quraniq_state', JSON.stringify(s));
}
"""

# Clipboard, native share and audio stand-ins that record what they were given
STUBS = """
  window.calls = { copy: [], share: [], audio: [] };
  Object.defineProperty(navigator, 'clipboard', { value: { writeText: async t => { calls.copy.push(t); } } });
  Object.defineProperty(navigator, 'share', { value: async d => { calls.share.push(d.text); }, configurable: true });
  document.addEventListener('DOMContentLoaded', () => { window.playQuranAudio = r => calls.audio.push(r); });
"""

GEOMETRY = """
() => {
  const $ = id => document.getElementById(id);
  const box = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; };
  const shown = [...$('result-sheet').querySelectorAll('button')].filter(b => b.getClientRects().length && getComputedStyle(b).visibility === 'visible');
  const hit = e => { const b = e.getBoundingClientRect(); return e.contains(document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2)); };
  const sc = $('result-scroll'), v = $('result-verse');
  return { W: innerWidth, H: innerHeight, sheet: box($('result-sheet')), hero: box(document.querySelector('.result-hero')),
    title: box($('result-title')), stars: box($('result-stars')), close: box($('result-close')), closeHit: hit($('result-close')),
    foot: box(document.querySelector('.result-footer')), next: $('result-next-btn').textContent,
    buttons: shown.map(b => ({ id: b.id, box: box(b), cut: b.scrollWidth > b.clientWidth + 1 || b.scrollHeight > b.clientHeight + 1 })),
    pinnedHit: shown.filter(b => b.closest('.result-footer')).every(hit),
    scroll: { box: box(sc), top: sc.scrollTop, max: sc.scrollHeight - sc.clientHeight, side: sc.scrollWidth - sc.clientWidth },
    more: document.querySelector('.result-body').classList.contains('has-more'),
    verseCut: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1,
    inner: [...sc.querySelectorAll('*')].every(e => { const b = e.getBoundingClientRect(); return !b.width || (b.left >= -.5 && b.right <= innerWidth + .5); }),
    last: box(sc.lastElementChild), overflow: document.documentElement.scrollWidth - innerWidth };
}
"""

is_open = "isResultSheetOpen()"


def seed(page, done, hash_="connections"):
    nav.seed(page, done, hash_=hash_)
    page.evaluate(HIVE_CARD)
    nav.load(page, hash_)


def swipe(page, x, y, dy, steps=8, pause=16, dx=0):
    """A real touch gesture, so the browser's own scrolling takes part."""
    cdp = page.context.new_cdp_session(page)
    send = lambda kind, pts: cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": pts})
    send("touchStart", [{"x": x, "y": y}])
    for i in range(1, steps + 1):
        send("touchMove", [{"x": x + dx * i / steps, "y": y + dy * i / steps}])
        page.wait_for_timeout(pause)
    page.wait_for_timeout(130)  # at rest: distance decides, not speed
    send("touchEnd", [])
    cdp.detach()
    page.wait_for_timeout(500)


def reopen(page, game):
    page.evaluate("document.querySelectorAll('.toast').forEach(t => t.remove())")
    page.locator(f"#{game}-game .view-results-btn").click()
    page.wait_for_timeout(750)


def content(page):
    return page.evaluate("['result-title','result-verse','result-grid','result-stars','result-stats'].map(i => document.getElementById(i).textContent)")


def geometry(page, tag):
    g = page.evaluate(GEOMETRY)
    s = g["sheet"]
    check(s["t"] >= 8 and s["b"] <= g["H"] + .5 and s["l"] >= 0 and s["r"] <= g["W"] + .5, tag, f"sheet off screen {s}")
    check(g["title"]["b"] <= g["hero"]["b"] and g["title"]["t"] >= g["hero"]["t"], tag, "title outside the header")
    check(not g["stars"]["h"] or g["title"]["b"] <= g["hero"]["b"] and g["stars"]["b"] <= g["hero"]["b"]
          and g["stars"]["r"] <= g["hero"]["r"], tag, "crescents outside the header")
    check(g["closeHit"] and g["close"]["w"] >= 44 and g["close"]["h"] >= 44, tag, f"close button {g['close']}")
    check(g["pinnedHit"] and g["foot"]["b"] <= g["H"] + .5, tag, "actions covered or off screen")
    for b in g["buttons"]:
        check(b["box"]["h"] >= 44 and not b["cut"], tag, f"button {b}")
    check(not g["verseCut"], tag, "verse card cut")
    check(g["overflow"] <= 0 and g["scroll"]["side"] <= 0 and g["inner"], tag, "sideways overflow")
    check(g["more"] == (g["scroll"]["max"] > 12), tag, f"More button {g['more']} with {g['scroll']['max']} to scroll")
    check(g["scroll"]["box"]["h"] >= 120, tag, f"scroll area only {g['scroll']['box']['h']}")
    page.evaluate("document.getElementById('result-scroll').scrollTop = 1e5")
    page.wait_for_timeout(250)
    e = page.evaluate(GEOMETRY)
    check(e["last"]["b"] <= e["foot"]["t"] + .5 and not e["more"], tag, "the end cannot be scrolled into view")
    page.evaluate("document.getElementById('result-scroll').scrollTop = 0")
    page.wait_for_timeout(250)
    return g


def dismissals(page, game, tag, g, touch):
    before = content(page)
    sheet, hero = g["sheet"], g["hero"]
    mid = g["W"] / 2

    def closed(how, expect=True):
        page.wait_for_timeout(400)
        check(page.evaluate(is_open) != expect, tag, f"{how}: open={page.evaluate(is_open)}")
        if not expect:
            return
        check(page.evaluate("app.currentMode") == game, tag, f"{how} left the game")
        check(page.locator(".toast").count() >= 1, tag, f"{how}: no word on where the result went")
        reopen(page, game)
        check(page.evaluate(is_open) and content(page) == before, tag, f"{how}: reopened result differs")

    at = (lambda x, y: page.touchscreen.tap(x, y)) if touch else (lambda x, y: page.mouse.click(x, y))
    at(g["close"]["l"] + 24, g["close"]["t"] + 24)
    closed("X")
    at(mid, sheet["t"] / 2)
    closed("backdrop")
    page.keyboard.press("Escape")
    closed("Escape")
    if not touch:
        return
    at(mid, sheet["t"] + 12)
    closed("grab handle")
    swipe(page, mid, hero["t"] + 40, 220)
    closed("swipe on header")
    swipe(page, mid, g["scroll"]["box"]["t"] + 40, 220)
    closed("swipe on the verse")
    swipe(page, mid, hero["t"] + 40, 60)
    closed("short drag", False)
    check(abs(page.evaluate(GEOMETRY)["sheet"]["t"] - sheet["t"]) < 1, tag, "short drag did not spring back")
    swipe(page, 60, hero["t"] + 40, 50, dx=200)
    closed("sideways drag", False)
    if g["scroll"]["max"] > 30:
        low = g["scroll"]["box"]["b"] - 70
        swipe(page, 40, low, -150)
        top = page.evaluate(GEOMETRY)["scroll"]["top"]
        check(top > 10, tag, "swiping up does not scroll the result")
        swipe(page, 40, g["scroll"]["box"]["t"] + 30, 200)
        closed("scrolling back up", False)


def actions(page, game, tag):
    page.evaluate("calls.copy = []; calls.share = []; calls.audio = []")
    want = page.evaluate("g => { const r = app.lastResults[g]; return r.dynamicShareFn ? r.dynamicShareFn() : r.shareText; }", game)
    page.locator("#share-btn").click()
    page.locator("#copy-btn").click()
    page.wait_for_timeout(100)
    calls = page.evaluate("calls")
    check(calls["share"] == [want] and calls["copy"] == [want], tag, f"share/copy {calls}")
    check(page.locator("#share-toast").is_visible(), tag, "no copied message")
    if page.locator("#result-autoplay-btn").is_visible():
        label = lambda: page.locator("#result-autoplay-btn").inner_text()
        page.locator("#result-autoplay-btn").click()
        check("off" in label(), tag, label())
        page.locator("#result-autoplay-btn").click()
        check("on" in label() and len(page.evaluate("calls.audio")) == 1, tag, f"auto-play {label()}")
    page.wait_for_timeout(2200)


def run(browser, w, h, fs, theme, touch=True, games=GAMES, full=False):
    tag = f"{w}x{h}-fs{fs}-{theme}"
    print(tag)
    ctx, page = nav.open_page(browser, w, h, fs, theme, touch)
    page.add_init_script(STUBS)
    seed(page, GAMES)
    page.evaluate(HINTED_HARF)
    for game in games:
        t = f"{tag} {game}"
        nav.load(page, game)
        reopen(page, game)
        g = geometry(page, t)
        check(g["next"].startswith("Done"), t, f"all finished, yet {g['next']!r}")
        page.mouse.move(1, 1)  # off the buttons: no hover in the picture
        page.wait_for_timeout(250)
        page.screenshot(path=f"{SHOTS}/{tag}-{game}.png")
        if full:
            dismissals(page, game, t, g, touch)
            actions(page, game, t)
            page.locator("#result-next-btn").click()
            page.wait_for_timeout(400)
            check(not page.evaluate(is_open) and page.evaluate("app.currentMode") == game, t, "Done did not close in place")
    if full:
        next_game(page, tag)
    check(not page.errors, tag, page.errors)
    ctx.close()


def next_game(page, tag):
    for done, game, want in [(["harf"], "harf", "deduction"), (["harf", "deduction", "scramble"], "harf", "roothive"),
                             (["deduction", "scramble", "roothive"], "roothive", "connections"),
                             (["connections", "harf", "deduction"], "connections", "scramble"),
                             (["connections", "deduction", "scramble", "roothive"], "scramble", "harf")]:
        t = f"{tag} {game}, done {done}"
        seed(page, done, hash_=game)
        reopen(page, game)
        name = page.evaluate("g => DAILY_GAMES[g].name", want)
        label = page.locator("#result-next-btn").inner_text()
        check(label == f"Next game: {name} →", t, label)
        page.locator("#result-next-btn").click()
        page.wait_for_timeout(300)
        check(page.evaluate("[app.currentMode, scrollY]") == [want, 0], t, f"went to {page.evaluate('app.currentMode')}")
        check(page.evaluate("!document.querySelector('.modal:not(.hidden)')"), t, "a dialog is still open")
        page.evaluate("g => switchMode(g)", game)
        reopen(page, game)
        check(page.evaluate(is_open), t, "result lost after Next game")


def fresh_connections(browser):
    """The first result after finishing Connections asks for a review and has no share buttons."""
    tag = "connections just finished"
    ctx, page = nav.open_page(browser, 443, 896, 2, "light", True)
    page.add_init_script(STUBS)
    nav.seed(page, ["connections"])
    page.evaluate("showConnResult(true)")
    page.wait_for_timeout(700)
    g = geometry(page, tag)
    check(g["next"] == "Next game: Harf by Harf →" and not page.locator("#share-btn").is_visible(), tag, g["next"])
    page.screenshot(path=f"{SHOTS}/connections-just-finished.png")
    page.locator(".conn-explore-cta").tap()
    page.wait_for_timeout(900)
    check(not page.evaluate(is_open) and page.locator(".verse-carousel.expanded").count() > 0, tag, "review did not open")
    reopen(page, "connections")
    check(page.locator("#share-btn").is_visible(), tag, "share missing on the full result")
    check(not page.errors, tag, page.errors)
    ctx.close()


def main():
    os.makedirs(SHOTS, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME) if CHROME else p.chromium.launch()
        for w, h in [(443, 896), (360, 740)]:
            for fs in (0, 1, 2):
                for theme in ("light", "dark"):
                    run(browser, w, h, fs, theme, full=(fs == 2 and theme == "light"))
        run(browser, 740, 360, 2, "light", games=["harf", "scramble"])
        run(browser, 1280, 800, 0, "light", touch=False, full=True, games=["harf", "connections"])
        fresh_connections(browser)
        browser.close()
    print("\n" + (f"{len(fails)} FAILED" if fails else "All results sheet checks passed."))
    return bool(fails)


if __name__ == "__main__":
    sys.exit(main())
