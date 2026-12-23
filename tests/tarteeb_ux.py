"""
Playwright check: Tarteeb played with real touch events (#300).

- a full game by tap only and a full game by drag only; the result sheet opens
- the next step and a free space are on screen whenever a part is picked up
- a wrong check marks right/wrong parts and costs one try; the same order again is free
- undo, start over, put back, swap, slow tap, missed drop, locked parts, reload
- dragging never scrolls the page under the finger; a quick swipe still scrolls
- 44px targets, nothing clipped, no sideways overflow, no page errors
- mouse click and drag, and keyboard, on desktop

Run: python3 tests/tarteeb_ux.py
Same requirements as nav_status.py (server on :8765, Chrome), whose page set-up
it reuses. Screenshots land in tests/screenshots/tarteeb-ux/.
"""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

from playwright.sync_api import sync_playwright

import nav_status as nav
from nav_status import CHROME, check, fails

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(os.path.dirname(__file__), "screenshots", "tarteeb-ux")
LONG = os.path.join(ROOT, "data/history/2026-05-10.json")  # 7 parts, the longest 106 letters

GEOMETRY = """
() => {
  const game = document.getElementById('scramble-game');
  const seen = [...game.querySelectorAll('*')].filter(e => e.getClientRects().length);
  const name = e => e.id || e.className;
  return {
    side: document.documentElement.scrollWidth - innerWidth,
    out: seen.filter(e => { const r = e.getBoundingClientRect(); return r.left < -.5 || r.right > innerWidth + .5; }).map(name),
    cut: seen.filter(e => e.scrollWidth > e.clientWidth + 2 && e.clientWidth && getComputedStyle(e).display !== 'inline').map(name),
    small: seen.filter(e => e.matches('button,[role=button]')).filter(e => { const r = e.getBoundingClientRect(); return r.width < 44 || r.height < 44; }).map(name),
    grips: [...game.querySelectorAll('.scramble-grip')].every(e => { const r = e.getBoundingClientRect(); return r.width >= 44 && r.height >= 44; }),
  };
}
"""
STATE = """() => ({ placed: scr.placed, pool: scr.available, moves: scr.moves, held: scr.held, over: scr.gameOver, won: scr.won,
  words: scr.puzzle.words, y: scrollY, guide: document.getElementById('scramble-guide-text').textContent,
  progress: document.getElementById('scramble-progress').textContent,
  tags: [...document.querySelectorAll('.scramble-slot')].map(e => e.querySelector('.scramble-slot-tag')?.textContent || ''),
  clones: document.querySelectorAll('.scramble-clone').length })"""


class Player:
    def __init__(self, browser, w, h, fs, theme, touch=True, long=False, mode=""):
        self.tag = f"{w}x{h}-fs{fs}-{theme}{'-long' if long else ''}{mode}"
        self.touch = touch
        self.ctx, self.page = nav.open_page(browser, w, h, fs, theme, touch)
        self.page.route("https://fonts.g*/**", lambda r: r.continue_())  # real Arabic font, real line breaks
        if long:
            puzzle = json.load(open(LONG))["scramble"]
            self.page.route("**/data/daily_scramble.json*", lambda r: self.serve(r, puzzle))
        nav.load(self.page, "scramble")
        self.page.evaluate("document.fonts.ready")
        self.page.wait_for_timeout(300)
        self.cdp = self.ctx.new_cdp_session(self.page)

    @staticmethod
    def serve(r, puzzle):
        data = r.fetch().json()
        data["date"] = nav.datetime.datetime.now(nav.datetime.timezone.utc).date().isoformat()
        data["puzzle"] = puzzle.get("puzzle", puzzle)
        r.fulfill(json=data)

    def ok(self, cond, detail):
        check(cond, self.tag, detail)

    def state(self):
        return self.page.evaluate(STATE)

    def shot(self, name):
        self.page.screenshot(path=f"{SHOTS}/{self.tag}-{name}.png", scale="css")

    def send(self, kind, x=None, y=None):
        if self.touch:
            self.cdp.send("Input.dispatchTouchEvent", {"type": f"touch{kind}", "touchPoints": [] if kind == "End" else [{"x": x, "y": y}]})
        elif kind == "Start":
            self.page.mouse.move(x, y)
            self.page.mouse.down()
        elif kind == "Move":
            self.page.mouse.move(x, y)
        else:
            self.page.mouse.up()

    def at(self, sel, grip=False, must_see=False):
        """A point on the element that a finger can really hit, scrolling to it if need be."""
        point = """([sel, grip]) => {
          const el = document.querySelector(sel), r = (grip ? el.querySelector('.scramble-grip') : el).getBoundingClientRect();
          const x = r.left + r.width / 2, y = r.top + r.height / 2, hit = document.elementFromPoint(x, y);
          return { x, y, on: !!hit && el.contains(hit) } }"""
        p = self.page.evaluate(point, [sel, grip])
        if not p["on"]:
            self.ok(not must_see, f"{sel} not reachable on screen")
            self.page.evaluate("s => document.querySelector(s).scrollIntoView({ block: 'center' })", sel)
            self.page.wait_for_timeout(120)
            p = self.page.evaluate(point, [sel, grip])
            self.ok(p["on"], f"{sel} is covered")
        return p["x"], p["y"]

    def settle(self):
        self.page.evaluate("""() => new Promise(done => { let y = scrollY, n = 0;
          const f = () => { n = scrollY === y ? n + 1 : 0; y = scrollY; n > 6 ? done() : requestAnimationFrame(f); }; f(); })""")

    def tap(self, sel, hold=40, must_see=False):
        x, y = self.at(sel, must_see=must_see)
        self.send("Start", x, y)
        self.page.wait_for_timeout(hold)
        self.send("End", x, y)
        self.page.wait_for_timeout(90)
        self.settle()

    def drag(self, sel, to, grip=True, press=0, shot=None, drop=True):
        """Finger drag to a selector, following it if the page auto-scrolls."""
        x, y = self.at(sel, grip)
        self.send("Start", x, y)
        self.page.wait_for_timeout(press or 30)
        h = self.page.viewport_size["height"]
        for i in range(160):
            b = self.page.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }", to)
            tx, ty = b[0], max(90, min(h - 12, b[1]))
            dx, dy = tx - x, ty - y
            far = max(abs(dx), abs(dy))
            if far < 1 and abs(b[1] - ty) < 1 and i > 4:
                break
            step = min(1, 28 / far) if far else 0
            x, y = x + dx * step, y + dy * step
            self.send("Move", x, y)
            self.page.wait_for_timeout(16)
        self.page.wait_for_timeout(60)
        if shot:
            self.shot(shot)
        mid = self.state()
        if drop:
            self.send("End", x, y)
            self.page.wait_for_timeout(120)
            self.settle()
        return mid

    def pool(self, word):
        return f'#scramble-words [data-zone=pool][data-i="{self.state()["pool"].index(word)}"]'

    def geometry(self, when):
        g = self.page.evaluate(GEOMETRY)
        small = [n for n in g["small"]]
        self.ok(g["side"] <= 0 and not g["out"], f"{when}: overflow {g['side']} {g['out']}")
        self.ok(not g["cut"], f"{when}: clipped {g['cut']}")
        self.ok(not small and g["grips"], f"{when}: small targets {small}")

    def finish(self):
        self.page.wait_for_timeout(1500)
        self.ok(self.page.evaluate("isResultSheetOpen()"), "no results sheet")
        s = self.state()
        self.ok(s["won"] and s["placed"] == s["words"] and s["clones"] == 0, f"not won {s}")
        self.shot("9-result")
        self.ok(not self.page.errors, f"page errors {self.page.errors}")
        self.ctx.close()


slot = lambda i: f'.scramble-slot[data-i="{i}"]'


def wrong_then_right(p, move):
    """All placed with 1 and 2 the wrong way round: check, see marks, fix, win."""
    s = p.state()
    n = len(s["words"])
    p.ok(s["progress"].replace("\xa0", " ") == f"{n} of {n} placed" and "Check my order" in s["guide"], f"not told to check: {s['guide']}")
    p.tap("#scramble-check", must_see=True)
    s = p.state()
    p.ok(s["moves"] == 1 and not s["over"], "wrong check should cost one try")
    p.ok(s["tags"] == ["✗", "✗"] + ["✓"] * (n - 2), f"marks {s['tags']}")
    p.ok(s["guide"].startswith("Good try!"), s["guide"])
    p.page.wait_for_timeout(600)  # the wrong parts shake for half a second
    p.geometry("after check")
    p.shot("4-wrong-check")
    p.page.wait_for_timeout(1700)
    p.ok(p.state()["tags"][0] == "✗", "marks must stay until the part moves")
    p.tap("#scramble-check")
    s = p.state()
    p.ok(s["moves"] == 1 and "Same order" in s["guide"], "same order again must be free")
    move(slot(0), slot(1))
    s = p.state()
    p.ok(s["placed"] == s["words"] and s["tags"][:2] == ["", ""], f"swap failed {s['tags']}")
    p.tap("#scramble-check")
    p.page.wait_for_timeout(100)
    p.shot("5-won")
    p.finish()


def tap_game(p):
    words = p.state()["words"]
    n = len(words)
    p.geometry("start")
    p.shot("1-start")
    s = p.state()
    p.ok(s["placed"] == [None] * n and "Tap a part" in s["guide"], f"start {s}")
    p.tap(slot(0))
    p.ok("First tap a part" in p.state()["guide"], "empty space tapped first: no help")
    p.at("#scramble-words [data-i='0']", must_see=True)  # ...and the parts come into view

    order = [1, 0] + list(range(2, n))  # space -> word; 1 and 2 swapped
    half = n // 2
    for i, w in enumerate(order):
        hold = 700 if i == 1 else 40  # one slow press counts as a tap too
        p.tap(p.pool(words[w]), hold=hold)
        s = p.state()
        p.ok(s["held"] and s["pool"][s["held"]["i"]] == words[w], f"part {i} not picked up {s['held']}")
        p.ok("numbered space" in s["guide"], s["guide"])
        p.ok(p.page.locator(".scramble-slot.target").count() == n, "every space should light up")
        if i == half:
            p.geometry("picked up")
            p.shot("2-picked-up")
        p.tap(slot(i), must_see=True)
        s = p.state()
        p.ok(s["placed"][i] == words[w] and s["held"] is None, f"part {i} not placed")
        p.ok(s["progress"].replace("\xa0", " ") == f"{i + 1} of {n} placed", s["progress"])

        if i == 1:
            p.tap(slot(0))                       # pick up a placed part...
            p.shot("3-move-placed")
            p.tap(slot(0))                       # ...and put it down again
            p.ok(p.state()["held"] is None, "second tap should put it down")
            p.tap(slot(0))
            p.tap(".scramble-return")            # ...or back below
            p.ok(p.state()["placed"][0] is None and len(p.state()["pool"]) == n - 1, "put back failed")
            p.tap("#scramble-undo")
            p.ok(p.state()["placed"][0] == words[1], "undo failed")
            p.tap("#scramble-reset")
            s = p.state()
            p.ok(s["placed"] == [None] * n and sorted(s["pool"]) == sorted(words), "start over failed")
            p.ok("Cleared" in s["guide"], s["guide"])
            p.tap("#scramble-undo")
            nav.load(p.page, "scramble")         # leaving and coming back keeps the parts
            shown = p.page.locator(".scramble-slot.filled").count()
            p.ok(p.state()["placed"][:2] == [words[1], words[0]] and shown == 2, f"lost on reload, {shown} shown")

    def swap(a, b):
        p.tap(a)
        p.tap(b)
    wrong_then_right(p, swap)


def drag_game(p):
    words = p.state()["words"]
    n = len(words)
    order = [1, 0] + list(range(2, n))

    if p.touch:  # a quick swipe over the parts scrolls, and moves nothing
        p.page.evaluate("scrollTo(0, 0)")
        p.settle()
        x, y = p.at("#scramble-words [data-i='0']")
        y0 = p.state()["y"]
        p.send("Start", x, y)
        for i in range(1, 9):
            p.send("Move", x, y - 14 * i)
            p.page.wait_for_timeout(10)
        p.send("End")
        p.page.wait_for_timeout(400)
        p.settle()
        s = p.state()
        p.ok(s["y"] > y0, "swipe did not scroll")
        p.ok(len(s["pool"]) == n and s["held"] is None and s["clones"] == 0, "swipe moved a part")

    for i, w in enumerate(order):
        press = 0 if i % 2 == 0 or not p.touch else 260  # by the grip, or press anywhere
        mid = p.drag(p.pool(words[w]), slot(i), grip=not press, press=press, shot="6-dragging" if i == 2 else None)
        p.ok(mid["guide"].replace("\xa0", " ") == f"Let go to put it in space {i + 1}" and mid["clones"] == 1, f"mid-drag: {mid['guide']}")
        s = p.state()
        p.ok(s["placed"][i] == words[w] and s["clones"] == 0, f"drag {i} failed")
        if i == 1:
            # Let go off the board: still picked up, one tap finishes
            p.drag(p.pool(words[order[2]]), "#scramble-reference") if not p.touch else p.drag(p.pool(words[order[2]]), "#scramble-undo")
            p.ok(p.state()["held"] and p.state()["held"]["zone"] == "pool", "missed drop lost the part")
            p.tap(slot(2))
            p.ok(p.state()["placed"][2] == words[order[2]], "tap after missed drop")
            mid = p.drag(slot(2), ".scramble-return")
            p.ok("put it back" in mid["guide"] and p.state()["placed"][2] is None, f"drag back {mid['guide']}")
    wrong_then_right(p, lambda a, b: p.drag(a, b))


def hints(p):
    words = p.state()["words"]
    n = len(words)
    p.tap(p.pool(words[1]))
    p.tap(slot(0))
    p.tap("#scramble-hint")
    p.ok(p.page.locator(".scramble-word-hint").count() == n, "English not under every part")
    p.geometry("English shown")
    p.shot("7-english")
    p.tap("#scramble-hint")
    s = p.state()
    p.ok(s["placed"][0] == words[0] and words[1] in s["pool"] and s["tags"][0] == "🔒", "lock failed")
    p.tap(p.pool(words[1]))
    p.tap(slot(0))
    s = p.state()
    p.ok(s["held"] and "already right" in s["guide"], "locked space took a part")
    p.shot("8-locked")
    p.tap(slot(1))
    p.drag(slot(1), slot(0))
    p.ok(p.state()["placed"][0] == words[0], "locked part was moved by a drag")
    p.tap("#scramble-reset")
    s = p.state()
    p.ok(s["placed"] == [words[0]] + [None] * (n - 1) and len(s["pool"]) == n - 1, "start over must keep locked parts")
    p.tap("#scramble-hint")
    s = p.state()
    p.ok(s["placed"][:2] == words[:2] and p.page.locator("#scramble-hint").is_disabled(), "third hint")
    for i in range(2, n):
        p.tap(p.pool(words[i]))
        p.tap(slot(i))
    p.tap("#scramble-check")
    p.ok(p.page.locator("#scr-crescent-meter .active").count() == 2, "3 hints should leave 2 crescents")
    p.finish()


def lose(p):
    """Every try used up: game over, as before."""
    words = p.state()["words"]
    n = len(words)
    tries = max(n, 3)
    for i in range(n):
        p.tap(p.pool(words[(i + 1) % n]))
        p.tap(slot(i))
    for t in range(tries):
        p.tap("#scramble-check")
        p.ok(p.state()["moves"] == t + 1, "try not counted")
        if t < tries - 1:
            p.tap(slot(t % 2))
            p.tap(slot(t % 2 + 1))
    p.page.wait_for_timeout(1300)
    s = p.state()
    p.ok(s["over"] and not s["won"] and p.page.evaluate("isResultSheetOpen()"), "should be over")
    p.ok(not p.page.errors, f"page errors {p.page.errors}")
    p.ctx.close()


def keyboard(p):
    words = p.state()["words"]
    for i, w in enumerate(words):
        p.page.locator(p.pool(w)).focus()
        p.page.keyboard.press("Enter")
        p.page.locator(slot(i)).focus()
        p.page.keyboard.press("Space")
    p.page.locator("#scramble-check").focus()
    p.page.keyboard.press("Enter")
    p.finish()


def sticky_tabs(p):
    """Once a game is finished the tabs stick too; the guide sits under them."""
    nav.seed(p.page, ["connections"], hash_="scramble")
    words = p.state()["words"]
    p.page.evaluate("scrollTo(0, 330)")
    p.page.wait_for_timeout(500)
    gap = p.page.evaluate("document.getElementById('scramble-guide').getBoundingClientRect().top - document.getElementById('mode-selector').getBoundingClientRect().bottom")
    p.ok(abs(gap) < 2, f"guide is {gap}px from the tabs")
    for i, w in enumerate(words):
        p.tap(p.pool(w))
        if i == 1:
            p.shot("10-sticky-tabs")
        p.tap(slot(i), must_see=True)
    p.tap("#scramble-check", must_see=True)
    p.finish()


def old_progress(p):
    """Progress saved by the previous version (a shorter list, no gaps)."""
    words = p.state()["words"]
    p.page.evaluate("""() => { const s = JSON.parse(localStorage.getItem('quraniq_state') || '{}');
      const w = scr.puzzle.words; s['scr_' + app.dayNumber] = { placed: w.slice(0, 2), available: w.slice(2), moves: 1, hintsUsed: 0 };
      localStorage.setItem('quraniq_state', JSON.stringify(s)); }""")
    nav.load(p.page, "scramble")
    s = p.state()
    p.ok(s["placed"] == words[:2] + [None] * (len(words) - 2) and s["moves"] == 1, f"old progress {s['placed']}")
    for i in range(2, len(words)):
        p.tap(p.pool(words[i]))
        p.tap(slot(i))
    p.tap("#scramble-check")
    p.finish()


PHONE = dict(w=443, h=896, fs=2)
SMALL = dict(w=360, h=740, fs=2)
JOBS = [(game, dict(size, theme=theme)) for size in (PHONE, SMALL) for theme in ("light", "dark") for game in ("tap_game", "drag_game")]
JOBS += [("sticky_tabs", dict(SMALL, theme="light"))]
JOBS += [("tap_game", dict(w=360, h=740, fs=fs, theme="light")) for fs in (0, 1)]
JOBS += [(g, dict(SMALL, theme="dark", long=True)) for g in ("tap_game", "drag_game", "hints")]
JOBS += [(g, dict(PHONE, theme="light")) for g in ("hints", "lose", "old_progress")]
JOBS += [(g, dict(w=1280, h=800, fs=0, theme="light", touch=False)) for g in ("tap_game", "drag_game", "keyboard")]


def job(args):
    name, opts = args
    fails.clear()
    t0 = time.time()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME, headless=True, args=["--no-sandbox"])
        p = Player(browser, **opts, mode=f"-{name}")
        try:
            globals()[name](p)
        except Exception as e:
            p.shot("crash")
            check(False, p.tag, f"crashed: {e}")
        browser.close()
    print(f"{p.tag}: {'FAIL' if fails else 'ok'} {time.time() - t0:.0f}s", flush=True)
    return p.tag, list(fails)


if __name__ == "__main__":
    os.makedirs(SHOTS, exist_ok=True)
    only = sys.argv[1:]  # e.g. tap_game hints
    jobs = [j for j in JOBS if not only or j[0] in only]
    with ProcessPoolExecutor(min(6, 2 * (os.cpu_count() or 1))) as pool:
        results = list(pool.map(job, jobs))
    bad = [f for _, found in results for f in found]
    print(f"{len(results)} games played")
    print("\n".join(bad) if bad else "ALL OK")
    sys.exit(bool(bad))
