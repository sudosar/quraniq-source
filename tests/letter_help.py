"""
Playwright check: Harf by Harf's Letter help, and the learning card on results.

- off (the default): plain keys, no labels, and a slow firm press still types
- on: labels fit, a tap types and plays that letter's clip, a hold plays it and
  shows the card without typing, a moving finger cancels the hold
- kept after a reload; key colours survive switching; no score or moon change
- clip missing: the card shows instead
- the tip is only for players who have never finished a game, and can be dismissed
- learning card after a win and a loss, with all, some or none of the new fields
- no sideways overflow, no page errors

Run: python3 tests/letter_help.py            (every screen, in parallel)
     python3 tests/letter_help.py 443 896 2 light [keys|card]
Same requirements as nav_status.py (server on :8765, Chrome), whose page set-up
it reuses. Screenshots land in $SHOTS, or tests/screenshots/letter-help/.
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

SCREENS = ["443 896 2 light", "443 896 2 dark", "360 740 0 light", "360 740 2 light", "360 740 2 dark", "1280 800 0 light"]
if len(sys.argv) == 1:
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda s: subprocess.run([sys.executable, __file__, *s.split()], capture_output=True, text=True),
                                [f"{s} {part}" for part in ("keys", "card") for s in SCREENS]))
    for r in results:
        print(r.stdout, r.stderr if r.returncode else "", end="")
    sys.exit(any(r.returncode for r in results))

import nav_status as nav
from nav_status import check, fails
from playwright.sync_api import sync_playwright

w, h, fs, theme = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4]
touch = w < 700
PARTS = sys.argv[5:] or ["keys", "card"]
tag = f"{w}x{h}-fs{fs}-{theme}"
OUT = os.environ.get("SHOTS") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshots", "letter-help")
os.makedirs(OUT, exist_ok=True)
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
with open(os.path.join(ROOT, "data", "audio", "letters", "manifest.json"), encoding="utf-8") as f:
    CLIPS = {c["key"]: c["file"] for c in json.load(f)["clips"]}

# Record what is played: letter clips by file, word and verse audio by URL
SPY = """
window.__played = [];
const names = new Map(), decode = BaseAudioContext.prototype.decodeAudioData, start = AudioBufferSourceNode.prototype.start;
const buffer = Response.prototype.arrayBuffer;
Response.prototype.arrayBuffer = async function () { const b = await buffer.call(this); names.set(b, this.url.split('/').pop()); return b; };
BaseAudioContext.prototype.decodeAudioData = function (data, ok, no) { const n = names.get(data); return decode.call(this, data, b => { names.set(b, n); ok(b); }, no); };
AudioBufferSourceNode.prototype.start = function (...a) { __played.push(names.get(this.buffer)); return start.apply(this, a); };
HTMLMediaElement.prototype.play = function () { __played.push(this.src); return Promise.resolve(); };
"""
PLAYER = "localStorage.setItem('quraniq_stats_v2', JSON.stringify({harf:{played:5,won:4,streak:1,maxStreak:2,lastDay:-1,distribution:{1:0,2:0,3:1,4:1,5:2,6:0}}}));"
WBW = {"verse": {"words": [{"char_type_name": "word", "text_uthmani": t, "translation": {"text": "x"}, "audio_url": f"wbw/t_{i:03}.mp3"}
                           for i, t in enumerate(["إِنَّ", "ٱللَّهَ", "سَمِيعٌۢ", "بَصِيرٌ"], 1)]}}
NEW_FIELDS = {"word": "بصير", "display": "بَصِير", "translit": "baṣīr", "meaning": "All-Seeing", "root": "بصر", "wordPosition": 4}

GEOMETRY = """
() => {
  const box = e => e.getBoundingClientRect(), kb = document.getElementById('harf-keyboard');
  const cut = [...kb.querySelectorAll('.key')].filter(k => [...k.children].some(c => {
    const a = box(c), b = box(k); return a.left < b.left - .5 || a.right > b.right + .5 || a.bottom > b.bottom + .5 || a.top < b.top - 3; }));
  const board = box(document.getElementById('harf-board'));
  return { cut: cut.map(k => k.id), minKey: Math.min(...[...kb.querySelectorAll('.key')].map(k => box(k).width)),
    latin: kb.querySelector('.key-latin') && parseFloat(getComputedStyle(kb.querySelector('.key-latin')).fontSize),
    over: document.documentElement.scrollWidth - innerWidth, kbBottom: box(kb).bottom, vh: innerHeight, page: document.documentElement.scrollHeight,
    tip: document.getElementById('letter-help-tip') && box(document.getElementById('letter-help-tip')).top, cell: box(document.querySelector('.harf-cell')).width, boardTop: board.top };
}
"""


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=nav.CHROME, args=["--no-sandbox"])
        ctx, p = nav.open_page(browser, w, h, fs, theme, touch)
        extra = {}  # fields laid over today's Harf puzzle

        def daily(r):
            data = r.fetch().json()
            data["date"] = nav.datetime.datetime.now(nav.datetime.timezone.utc).date().isoformat()
            for k in NEW_FIELDS:
                if k not in ("word", "display"):
                    data["puzzle"].pop(k, None)
            data["puzzle"].update(extra)
            r.fulfill(json=data)
        p.route("**/data/daily_harf.json*", daily)
        p.route("https://api.quran.com/**", lambda r: r.fulfill(json=WBW, headers={"Access-Control-Allow-Origin": "*"}))
        p.add_init_script(SPY)
        cdp = ctx.new_cdp_session(p)

        def press(sel, ms=60, move=0):
            """A real finger (or mouse), through the browser's own gesture handling."""
            r = p.locator(sel).bounding_box()
            x, y = r["x"] + r["width"] / 2, r["y"] + r["height"] / 2
            if touch:
                send = lambda t, pts: cdp.send("Input.dispatchTouchEvent", {"type": t, "touchPoints": pts})
                send("touchStart", [{"x": x, "y": y}])
                if move:
                    p.wait_for_timeout(100)
                    send("touchMove", [{"x": x + move, "y": y}])
                p.wait_for_timeout(ms)
                held = p.locator("#letter-card").count()
                send("touchEnd", [])
            else:
                p.mouse.move(x, y)
                p.mouse.down()
                if move:
                    p.mouse.move(x + move, y)
                p.wait_for_timeout(ms)
                held = p.locator("#letter-card").count()
                p.mouse.up()
            p.wait_for_timeout(150)
            return held
        typed = lambda: p.evaluate("(harf.board[harf.currentRow] || []).slice(0, harf.currentCol).join('')")
        played = lambda: p.evaluate("__played.splice(0)")
        shot = lambda name: p.screenshot(path=f"{OUT}/{tag}-{name}.png", animations="disabled")
        clear = lambda: p.evaluate("while (harf.currentCol) deleteHarfLetter()")

        tip = p.locator("#letter-help-tip")
        if "keys" in PARTS:
            # ---- Off: a player who has finished games sees the keyboard as it always was
            p.add_init_script("if (!localStorage.getItem('test_new')) {" + PLAYER + "}")
            nav.load(p, "harf")
            off = p.evaluate("document.getElementById('harf-keyboard').outerHTML")
            check("letter-help" not in off and "key-latin" not in off, tag, "off: keyboard has Letter help markup")
            check(p.evaluate("[...document.querySelectorAll('#harf-keyboard .key:not(.key-action)')].every(k => k.textContent === k.id.slice(3) && k.getAttribute('aria-label') === k.textContent && !k.children.length)"), tag, "off: plain keys")
            check(p.locator("#letter-help-tip").count() == 0, tag, "off: tip shown to an experienced player")
            for ms in (60, 700, 1200):
                press("#hk-ب", ms)
            check(typed() == "ببب", tag, f"off: slow presses typed {typed()!r}")
            check(played() == [] and p.locator("#letter-card").count() == 0, tag, "off: sound or card")
            clear()
            p.evaluate("colorHarfKey('ب', 'correct')")
            plain = p.evaluate(GEOMETRY)
            shot("off")

            # ---- The menu switch
            p.locator("#menu-btn").click()
            p.wait_for_timeout(350)
            sw = p.locator("#letter-help-switch")
            sw.scroll_into_view_if_needed()
            check(sw.get_attribute("aria-checked") == "false", tag, "switch starts off")
            sw.click()
            check(sw.get_attribute("aria-checked") == "true", tag, "switch did not turn on")
            shot("menu")
            p.locator("#sidebar-close").click()
            p.wait_for_function("letterAudio.ctx && letterAudio.ctx.state === 'running'")
            p.wait_for_timeout(700)

            # ---- On: labels
            g = p.evaluate(GEOMETRY)
            check(set(g["cut"]) <= set(plain["cut"]), tag, f"labels do not fit: {g['cut']}")
            check(g["latin"] >= 12 and g["over"] <= 0, tag, f"label {g['latin']}px, overflow {g['over']}")
            check(g["cell"] >= 32 and g["kbBottom"] <= g["vh"] + 1, tag, f"cell {g['cell']}, keyboard ends {g['kbBottom']} of {g['vh']}")
            check(g["page"] == plain["page"] and abs(g["cell"] - plain["cell"]) <= 1, tag, f"page {plain['page']} -> {g['page']}, cell {plain['cell']} -> {g['cell']}")
            check("correct" in p.locator("#hk-ب").get_attribute("class"), tag, "key colour lost on switching")
            check(p.locator("#hk-ث").get_attribute("aria-label") == "ث, thāʾ: th as in think", tag, "aria-label")
            p.wait_for_function("document.querySelectorAll('.toast').length === 0")
            shot("on")

            # ---- Tap: types and plays that key's clip, for every key
            for key, clip in CLIPS.items():
                p.locator(f"#hk-{key}").tap() if touch else p.locator(f"#hk-{key}").click()
                p.wait_for_function("__played.length", timeout=3000)
                got = (typed(), played())
                check(got == (key, [clip]), tag, f"tap {key}: {got}")
                clear()
            check(p.locator("#letter-card").count() == 0, tag, "tap shows a card")

            # ---- Hold: plays, shows the card, types nothing
            held = press("#hk-ث", 700)
            card = " ".join(p.locator("#letter-card").inner_text().split())
            check(held and "ثاء · thāʾ th as in think" in card, tag, f"hold card: {card!r}")
            check((typed(), played()) == ("", ["tha.mp3"]), tag, f"hold typed {typed()!r}")
            shot("hold")
            press("#hk-ع", 700)
            card = p.locator("#letter-card").bounding_box()
            check("No English match" in p.locator("#letter-card").inner_text() and card["x"] >= 0 and card["x"] + card["width"] <= w, tag, "card for ع")
            played()
            press("#hk-ب")
            check((typed(), played(), p.locator("#letter-card").count()) == ("ب", ["ba.mp3"], 0), tag, "tap after a hold")
            clear()
            press("#hk-ت", 700, move=14)
            check(p.locator("#letter-card").count() == 0 and "ta.mp3" not in played()[:-1], tag, "a moving finger still counts as a hold")
            clear()
            check(p.evaluate("(() => { const e = new MouseEvent('contextmenu', { bubbles: true, cancelable: true }); document.getElementById('hk-ب').dispatchEvent(e); return e.defaultPrevented; })()"), tag, "long-press menu not blocked")
            press("#hk-⌫", 700)
            check(p.locator("#letter-card").count() == 0, tag, "Delete has a card")
            played()

            # ---- Kept after a reload; the very first touch can be a hold
            nav.load(p, "harf")
            check(p.locator("#hk-ث .key-latin").inner_text() == "th", tag, "not kept after reload")
            press("#hk-ث", 700)
            p.wait_for_timeout(300)
            check((typed(), played()) == ("", ["tha.mp3"]), tag, "first hold after a reload")

            # ---- Clip missing (offline, bad file): card instead, letter still typed
            p.route("**/audio/letters/qaf.mp3", lambda r: r.abort())
            p.evaluate("delete letterAudio.clips.qaf; speechSynthesis.getVoices = () => []")
            press("#hk-ق")
            p.wait_for_selector("#letter-card", timeout=2000)
            check(typed() == "ق" and played() == [], tag, "missing clip")
            clear()

            # ---- Off again: exactly as before
            p.evaluate("setLetterHelp(false)")
            back = p.evaluate("(() => { const k = document.getElementById('harf-keyboard').cloneNode(true); k.removeAttribute('data-letter-help-bound'); return k.outerHTML; })()")
            check(back == off, tag, "switching off does not restore the keyboard")
            press("#hk-ب", 700)
            check((typed(), played()) == ("ب", []), tag, "off again: slow press")

            # ---- Tip: newcomers only
            p.evaluate("localStorage.setItem('test_new', 1); ['quraniq_stats_v2', 'quraniq_state', 'quraniq_letter_help'].forEach(k => localStorage.removeItem(k))")
            nav.load(p, "harf")
            check(" ".join(tip.inner_text().split()).startswith("New to Arabic letters? Turn on Letter help"), tag, "tip missing for a newcomer")
            g = p.evaluate(GEOMETRY)
            check(g["over"] <= 0 and g["kbBottom"] <= g["vh"] + 1 and 0 < g["tip"] < g["boardTop"], tag, f"tip: {g}")
            shot("tip")
            p.locator(".letter-help-tip-close").click()
            nav.load(p, "harf")
            check(tip.count() == 0, tag, "tip came back after being dismissed")
            p.evaluate("localStorage.removeItem('quraniq_letter_help_tip')")
            nav.load(p, "harf")
            p.locator(".letter-help-tip-on").click()
            check(tip.count() == 0 and p.locator(".key-latin").count() == 36, tag, "tip does not turn help on")
            p.evaluate("setLetterHelp(false)")
            check(tip.count() == 1, tag, "tip hidden before any game was finished")

        if "card" in PARTS:
            # ---- Learning card, through real games
            def play(won, fields, name):
                extra.clear()
                extra.update(fields)
                p.evaluate("['quraniq_stats_v2', 'quraniq_state'].forEach(k => localStorage.removeItem(k)); localStorage.setItem('quraniq_letter_help', '1')")
                nav.load(p, "harf")
                p.evaluate("window.__scores = []; window.submitFirebaseScore = async (g, m) => { __scores.push([g, m]); }")
                word = p.evaluate("harf.word")
                other = p.evaluate("Object.values(_quranWordsCache).flat().find(w => /^[ء-ي]+$/.test(w) && w.length === harf.wordLen && foldArabicLetters(w) !== foldArabicLetters(harf.word))")
                for guess in ([word] if won else [other] * 6):
                    for ch in guess:
                        p.evaluate("c => document.getElementById('hk-' + c).click()", ch)
                    p.evaluate("document.getElementById('hk-⏎').click()")
                    p.wait_for_function("!harf.animating")
                p.wait_for_selector("#result-modal:not(.hidden)", timeout=4000)
                p.wait_for_timeout(500)
                scores = p.evaluate("__scores.filter(s => s[0])")  # the leaderboard also calls it empty, to catch up
                check(scores and all(s == ["harf", 5 if won else 0] for s in scores), tag, f"{name}: score {scores}")
                check(tip.count() == 0, tag, f"{name}: tip after a finished game")
                s = p.evaluate("""() => { const e = document.getElementById('result-learn'), r = e.getBoundingClientRect(), v = document.getElementById('result-verse').getBoundingClientRect();
                  return { shown: !e.hidden && r.height > 0, text: e.innerText.replace(/\\s+/g, ' ').trim(), above: r.bottom <= v.top, h: r.height,
                    cut: e.scrollWidth > e.clientWidth + 1, over: document.documentElement.scrollWidth - innerWidth, play: !!e.querySelector('button') }; }""")
                check(s["shown"] and s["above"] and s["play"] and not s["cut"] and s["over"] <= 0 and s["h"] <= (160 if name == "card-partial" else 130), tag, f"{name}: {s}")
                check("undefined" not in s["text"] and "null" not in s["text"], tag, f"{name}: {s['text']}")
                shot(name)
                return s["text"]

            text = play(True, NEW_FIELDS, "card-win")
            check(text == "▶ بَصِير baṣīr All-Seeing Root ب ص ر", tag, f"win card: {text}")
            played()
            p.locator(".result-learn-play").click()
            p.wait_for_timeout(200)
            check(played() == ["https://audio.qurancdn.com/wbw/t_004.mp3"], tag, "word audio")
            p.locator("#result-close").click()
            p.wait_for_timeout(400)
            p.locator("#harf-game .view-results-btn").click()
            p.wait_for_timeout(300)
            check(p.locator("#result-learn").inner_text().split()[-1] == "ر", tag, "card missing when results are opened again")
            text = play(False, NEW_FIELDS, "card-loss")
            check("baṣīr" in text, tag, f"loss card: {text}")
            text = play(True, {}, "card-old-data")
            check(text == f"▶ {p.evaluate('harf.puzzle.display')}", tag, f"old data card: {text}")
            text = play(True, {**NEW_FIELDS, "translit": None, "root": 7, "meaning": "in the way that they were being divided amongst themselves"}, "card-partial")
            check("Root" not in text and "divided" in text, tag, f"partial card: {text}")

            # ---- Other games have no learning card
            p.evaluate("app.currentMode = 'deduction'; showResultModal({ icon: 'x', title: 'x', arabic: 'x', translation: '2:2 - x', moons: 1 })")
            check(p.evaluate("document.getElementById('result-learn').hidden"), tag, "card shown in another game")
        check(not p.errors, tag, f"page errors {p.errors}")
        browser.close()
    print(f"{tag} {'+'.join(PARTS)}: {'%d FAILED' % len(fails) if fails else 'all Letter help checks passed'}")
    return bool(fails)


if __name__ == "__main__":
    sys.exit(main())
