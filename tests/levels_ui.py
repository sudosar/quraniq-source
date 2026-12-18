"""
Playwright checks for player levels, the Insights card and the group
leaderboard. Firebase is replaced by an in-memory stub, the score endpoint by
a canned reply, and every other non-local request is blocked, so nothing
reaches a real backend.

Scenarios:
  A. Fresh profile: "Welcome", then Seeker after one lost game.
  B. Profile like the owner's (89 days, 1,829 verses, 111 surahs), endpoint
     refusing with 403: Advanced Student, exact next step, one-time note, and
     no invented ranking in the card or the share text.
  C. Same with an old saved ranking: shown only with its age, never shared.
  D. Endpoint answering: live ranking shown and shared.
  E. Group leaderboard: icons for synced members, none for old versions or
     junk values; own level written to the newest score entry only.
  F. Game tabs: chart rows and direction labels, stale streak, Hive average.

Run: python3 tests/levels_ui.py
Requires: a local server on :8765 (python3 -m http.server 8765) and
playwright chromium. Set CHROME to use another browser binary and SHOTS to a
folder to save screenshots.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

from playwright.sync_api import sync_playwright

BASE = "http://localhost:8765/"
TODAY = datetime.now(timezone.utc).date()
DAY = (TODAY - datetime(2025, 1, 1).date()).days
VERSES = [int(x) for x in (
    "7 286 200 176 120 165 206 75 129 109 123 111 43 52 99 128 111 110 98 135 112 78 118 64 77 227 93 88 69 60 34 30 73 "
    "54 45 83 182 88 75 85 54 53 89 59 37 35 38 29 18 45 60 49 62 55 78 96 29 22 24 13 14 11 11 18 12 12 30 52 52 44 28 "
    "28 20 56 40 31 50 40 46 42 29 19 36 25 22 17 19 26 30 20 15 21 11 8 8 19 5 8 8 11 11 8 3 9 5 4 7 3 6 3 5 4 5 6").split()]

FIREBASE_STUB = """
(() => {
  const root = window.__db = %s;
  window.__writes = [];
  const keys = p => p.split('/').filter(Boolean);
  const read = p => keys(p).reduce((o, k) => (o == null ? null : o[k] ?? null), root);
  const write = (p, v) => {
    window.__writes.push([p, v]);
    const ks = keys(p), last = ks.pop();
    const o = ks.reduce((n, k) => (n[k] ??= {}), root);
    if (v === null) delete o[last]; else o[last] = v;
  };
  const snap = v => ({ val: () => (v == null ? null : JSON.parse(JSON.stringify(v))), exists: () => v != null });
  const ref = p => ({
    child: c => ref(p + '/' + c),
    once: async () => snap(read(p)),
    set: async v => write(p, v),
    remove: async () => write(p, null),
    update: async v => Object.entries(v).forEach(([k, x]) => write(p + '/' + k, x)),
    transaction: async f => {
      const r = f(snap(read(p)).val());
      if (r === undefined) return { committed: false };
      write(p, r); return { committed: true };
    },
    orderByKey: () => ({ limitToLast: n => ({ once: async () => {
      const v = read(p) || {};
      const ks = Object.keys(v).sort().slice(-n);
      return snap(ks.length ? Object.fromEntries(ks.map(k => [k, v[k]])) : null);
    } }) }),
    on() {}, off() {}
  });
  const auth = () => ({
    setPersistence: async () => {},
    onAuthStateChanged: cb => { setTimeout(() => cb({ uid: 'me' }), 0); return () => {}; },
    signInAnonymously: async () => {}
  });
  auth.Auth = { Persistence: { LOCAL: 'local' } };
  const database = () => ({ ref });
  database.ServerValue = { TIMESTAMP: 1 };
  window.firebase = { apps: [], initializeApp: () => ({}), auth, database };
})();
"""


def date(days_ago):
    return (TODAY - timedelta(days=days_ago)).isoformat()


def game(played, won, best, last=None, dist=None, streak=3):
    return {"played": played, "won": won, "streak": streak, "maxStreak": best,
            "lastDay": DAY - 1 if last is None else last, "distribution": dist or {}}


def owner_profile(**extra):
    # 1,829 real verses spread over 111 surahs
    refs, ayah = [], 1
    while len(refs) < 1829:
        refs += [f"{s + 1}:{ayah}" for s in range(111) if ayah <= VERSES[s]]
        ayah += 1
    return {
        "quraniq_stats_v2": {
            "connections": game(80, 74, 18, dist={"1": 4, "2": 10, "3": 20, "4": 40}),
            "harf": game(89, 86, 41, last=DAY - 3, dist={"3": 40, "4": 46}, streak=41),
            "deduction": game(70, 66, 20, dist={"1": 1, "2": 30, "6": 35}),
            "scramble": game(75, 70, 22, dist={"1": 70}),
            "roothive": game(10, 10, 5, dist={"3": 5, "4": 5}),
        },
        "quraniq_verses": {"refs": refs[:1829]},
        **extra,
    }


def main():
    failures = []

    def check(name, ok, detail=""):
        print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok else f' -> {detail}'}")
        if not ok:
            failures.append(name)

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME"),
                                    args=["--no-sandbox"])

        def open_app(store, endpoint=403, db=None):
            """New isolated profile. endpoint: HTTP status to refuse with, or a reply dict."""
            ctx = browser.new_context(viewport={"width": 390, "height": 844},
                                      service_workers="block",
                                      permissions=["clipboard-read", "clipboard-write"])
            page = ctx.new_page()
            page.errors = []
            page.posts = []
            page.on("pageerror", lambda e: page.errors.append(str(e)))

            def route(r):
                url = r.request.url
                if url.startswith(BASE):
                    return r.continue_()
                if "firebase-app-compat" in url:
                    return r.fulfill(content_type="text/javascript",
                                     body=FIREBASE_STUB % json.dumps(db or {}))
                # utils.js SCORE_ENDPOINT
                if "AKfycbylXgj7bNBzWfq4" in url and r.request.method == "POST":
                    page.posts.append(json.loads(r.request.post_data))
                    if isinstance(endpoint, dict):
                        return r.fulfill(json=endpoint, headers={"Access-Control-Allow-Origin": "*"})
                    return r.fulfill(status=endpoint, body="<html>Access denied</html>",
                                     headers={"Access-Control-Allow-Origin": "*"})
                return r.abort()

            ctx.route("**/*", route)
            seed = {"quraniq_onboarded": "1", "quraniq_audio_mute": "1", **store}
            ctx.add_init_script("if (!localStorage.__seeded) { localStorage.__seeded = 1;" + "".join(
                f"localStorage.setItem({json.dumps(k)}, {json.dumps(v if isinstance(v, str) else json.dumps(v))});"
                for k, v in seed.items()) + "}")
            page.goto(BASE, wait_until="domcontentloaded")
            page.wait_for_function("() => typeof app !== 'undefined' && getActivePuzzleDate()")
            return page

        def insights(page, settled="unavailable"):
            page.evaluate("() => { showStatsModal(); document.querySelector('[data-stats-mode=insights]').click(); }")
            if settled:
                page.wait_for_function(
                    "t => document.querySelector('.percentile-bar-container')?.textContent.includes(t)", arg=settled)
            return page.inner_text("#performance-insights")

        def shot(page, name):
            if os.environ.get("SHOTS"):
                page.screenshot(path=os.path.join(os.environ["SHOTS"], f"{name}.png"))

        def share_text(page):
            page.evaluate("() => { document.getElementById('copy-insights-btn').click(); }")
            page.wait_for_timeout(100)
            return page.evaluate("() => navigator.clipboard.readText()")

        # --- A. Fresh profile ---
        page = open_app({})
        check("A fresh profile has no level", "Welcome!" in insights(page, settled=None))
        page.evaluate("() => { _servingStale = false; updateModeStats('harf', false, 0); updateModeStats('scramble', false, 0); }")
        text = insights(page)
        check("A one lost game makes a Seeker", page.inner_text(".scholar-title") == "Seeker", text)
        check("A next step", "1 more day and 10 more verses" in text or "10 more verses and 1 more day" in text, text)
        check("A two games on one day are one day", page.evaluate("() => loadProgress().days") == 1)
        check("A no note for new players", page.locator(".level-note").count() == 0)
        check("A no page errors", not page.errors, page.errors)
        shot(page, "A-fresh")

        # --- B. Owner-like profile, endpoint refusing ---
        page = open_app(owner_profile())
        text = insights(page)
        check("B Advanced Student", page.inner_text(".scholar-title") == "Advanced Student"
              and page.inner_text(".scholar-emoji") == "🌙", text)
        check("B next step", "1,289 more verses and 31 more days to Distinguished Student" in text, text)
        check("B unmet gates only", page.locator(".level-gate").count() == 2)
        check("B one-time note shown", "Levels now reflect how much of the Quran you've explored." in text, text)
        box = page.inner_text(".percentile-bar-container")
        check("B no figure when refused", not any(c.isdigit() for c in box) and "%" not in box, box)
        check("B no ranking bar when refused", page.locator(".percentile-fill").count() == 0)
        check("B score was sent", bool(page.posts) and page.posts[-1]["games"] == 324, page.posts)
        harf = page.inner_text('.game-insight-card[data-mode="harf"] .mini-pct')
        check("B Harf scored out of a reachable 100", harf == "98/100", harf)
        shared = share_text(page)
        check("B share text has level, no ranking", "🌙 Advanced Student" in shared and "Better than" not in shared, shared)
        check("B no page errors", not page.errors, page.errors)
        shot(page, "B-owner")
        page.reload(wait_until="domcontentloaded")
        page.wait_for_function("() => typeof app !== 'undefined' && getActivePuzzleDate()")
        check("B note is shown once only", "Levels now reflect" not in insights(page))

        # --- C. Old saved ranking, endpoint refusing ---
        old = {"percentile": 61, "totalPlayers": 41,
               "updated": (datetime.now(timezone.utc) - timedelta(days=309)).isoformat()}
        page = open_app(owner_profile(quraniq_percentile=old))
        insights(page)
        box = page.inner_text(".percentile-bar-container")
        check("C saved ranking carries its age", "Last result, 10 months ago: better than 61% of players (41 players on record)" in box, box)
        check("C saved ranking is not shared", "61%" not in share_text(page))
        shot(page, "C-saved")

        # --- D. Endpoint answering ---
        page = open_app(owner_profile(quraniq_percentile=old),
                        endpoint={"success": True, "percentile": 72, "totalPlayers": 25, "activeDays": 30})
        insights(page, settled="72%")
        box = page.inner_text(".percentile-bar-container")
        check("D live ranking", "25 players active in the last 30 days" in box and "61" not in box, box)
        check("D live ranking is shared", "Better than 72% of players" in share_text(page))

        # --- E. Group leaderboard ---
        def member(name, level=None):
            entry = {"harf": 4, "total": 4}
            scores = {date(9): dict(entry), date(2): dict(entry)}
            if level is not None:
                scores[date(9)]["level"] = level
            return {"displayName": name, "scores": scores, "versesExplored": 100, "quranPercent": 1.6}

        db = {
            "users": {
                "me": {**member("Owner"), "groups": {"ABC123": True}},
                "u2": member("Aisha", 7), "u3": member("Oldversion"),
                "u4": member("Junk", "<img src=x>"), "u5": member("Toohigh", 99),
                "u6": member("Bilal", 8),
            },
            "groups": {"ABC123": {"name": "Family", "memberCount": 6,
                                  "members": {u: True for u in ["me", "u2", "u3", "u4", "u5", "u6"]}}},
        }
        page = open_app(owner_profile(), db=db)
        page.wait_for_function("() => FB_STATE.initialized && Object.keys(FB_STATE.groups).length")
        page.evaluate("() => openLeaderboard()")
        page.wait_for_selector(".lb-row:not(.lb-header)")
        rows = page.evaluate("""() => Object.fromEntries([...document.querySelectorAll('.lb-row:not(.lb-header)')].map(r =>
            [r.querySelector('.lb-player-name').textContent, r.querySelector('.lb-level')?.textContent || null]))""")
        check("E level icons", rows == {"Owner": "🌙", "Aisha": "🏆", "Bilal": "👑",
                                        "Oldversion": None, "Junk": None, "Toohigh": None}, rows)
        page.wait_for_function(f"() => __db.users.me.scores['{date(2)}'].level === 5")
        level_writes = page.evaluate("() => __writes.map(w => w[0]).filter(p => p.endsWith('/level'))")
        check("E own level synced once, to the newest entry",
              level_writes == [f"users/me/scores/{date(2)}/level"], level_writes)
        page.click(".lb-level >> text=🏆")
        check("E tapping an icon names the level", "Quranic Scholar" in page.inner_text(".toast"))
        overflow = page.evaluate("() => [...document.querySelectorAll('.lb-player-top')].some(e => e.scrollWidth > e.clientWidth + 1)")
        check("E row does not overflow", not overflow)
        shot(page, "E-leaderboard")
        page.evaluate("async () => { await submitFirebaseScore('harf', 5); await syncLevelToFirebase(); }")
        puzzle_date = page.evaluate("() => getActivePuzzleDate()")
        check("E level goes out with a new score",
              page.evaluate("d => __db.users.me.scores[d].level", puzzle_date) == 5)
        check("E no page errors", not page.errors, page.errors)

        # --- F. Game tabs ---
        def tab(mode):
            page.evaluate("m => { showStatsModal(); document.querySelector(`[data-stats-mode=${m}]`).click(); }", mode)
            return page.evaluate("""() => ({
                heading: document.getElementById('dist-heading').textContent,
                hint: document.querySelector('.dist-hint').textContent,
                rows: [...document.querySelectorAll('.dist-label')].map(e => e.textContent),
                streak: document.getElementById('stat-streak').textContent,
                pct: document.getElementById('stat-win-pct').textContent })""")

        conn, harf, ded, scr, hive = (tab(m) for m in ["connections", "harf", "deduction", "scramble", "roothive"])
        check("F Connections has 4 rows, higher is better",
              conn["rows"] == ["1", "2", "3", "4"] and "Higher" in conn["hint"], conn)
        check("F Harf: lower is better", len(harf["rows"]) == 6 and "Lower" in harf["hint"], harf)
        check("F Harf streak is 0 after missed days", harf["streak"] == "0", harf)
        check("F Connections streak still alive", conn["streak"] == "3", conn)
        check("F Who Am I and Tarteeb: lower is better",
              "Lower" in ded["hint"] and "Lower" in scr["hint"] and scr["rows"] == ["0", "1", "2", "3"], (ded, scr))
        check("F Hive shows average crescents", hive["pct"] == "3.5" and len(hive["rows"]) == 5, hive)
        tab("connections")
        shot(page, "F-connections")
        browser.close()

    if failures:
        print(f"\n{len(failures)} check(s) failed")
        return 1
    print("\nAll level UI checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
