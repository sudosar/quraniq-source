"""
Playwright regression test for issue #276 (stale-puzzle state poisoning).

The 18 Nov puzzle published late, so the app served the 17 Nov puzzle that
morning. A solved stale deduction game was saved under the real day number;
when the page reloaded on the fresh puzzle the old state was restored
against the new puzzle and scored all wrong.

Fix under test: every saved game state is stamped with the puzzle date
(stampPuzzleDate) and a state whose puzzleDate differs from the puzzle
being served is discarded on load (savedStateMatchesPuzzle). Dateless
legacy states are treated as current, never wiped blindly.

Also covers the secondary #276 fix: URL hash and mode stay in sync
(switchMode writes the hash; a hashchange listener switches the mode).

Scenarios (all against the live daily deduction puzzle, whatever its date):
  A. State stamped with a different (older) puzzle date -> discarded on
     reload: fresh game, no selections restored, fresh state re-saved with
     the active puzzle date.
  B. State stamped with the active puzzle date -> restored.
  C. Dateless legacy state -> restored (not wiped blindly).
  D. Setting location.hash to #harf switches the mode; clicking the
     Connections tab writes #connections back to the URL.

Run: python3 tests/stale_state_regression.py
Requires: a local server on :8765 (python3 -m http.server 8765) and
playwright chromium (python3 -m playwright install chromium).
"""
import os
import sys
from datetime import date, timedelta

from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8765/"

READ_PUZZLE_JS = """
() => {
  const cats = {};
  for (const [k, c] of Object.entries(ded.puzzle.categories)) {
    const wrong = (c.options || []).find(o => o !== c.answer) || '___not-an-answer___';
    cats[k] = { answer: c.answer, wrong };
  }
  return { date: getActivePuzzleDate(), day: app.dayNumber, cats };
}
"""

READ_DED_JS = """
() => ({ gameOver: ded.gameOver, won: ded.won,
         sel: Object.keys(ded.selections).length })
"""

READ_STORED_JS = """
(day) => {
  const s = JSON.parse(localStorage.getItem('quraniq_state') || '{}');
  return s['ded_' + day] || null;
}
"""

SEED_JS = """
(a) => {
  const s = JSON.parse(localStorage.getItem('quraniq_state') || '{}');
  const entry = { selections: a.selections, gameOver: true, won: true,
                  cluesRevealed: 0, order: {} };
  if (a.date !== null) entry.puzzleDate = a.date;
  s['ded_' + a.day] = entry;
  localStorage.setItem('quraniq_state', JSON.stringify(s));
}
"""


def wait_for_ded(page):
    page.wait_for_function(
        "() => typeof ded !== 'undefined' && !!ded.puzzle", timeout=15000
    )


def seed(page, day, date_str, selections):
    page.evaluate(SEED_JS, {"day": day, "date": date_str,
                            "selections": selections})


def main():
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        # Block every non-local request: Google Fonts / Tag Manager egress
        # from this host hangs and a pending external subresource delays
        # DOMContentLoaded, which makes page.goto time out. The test needs
        # no external resource (deduction data is local).
        def _route_handler(route):
            if route.request.url.startswith("http://localhost:8765/"):
                route.continue_()
            else:
                route.abort()

        page.route("**/*", _route_handler)
        # Skip the first-visit onboarding overlay and pin the mode so
        # every reload starts deterministically on Connections.
        page.add_init_script(
            "localStorage.setItem('quraniq_onboarded', '1');"
            "localStorage.setItem('quraniq_help_seen', JSON.stringify({connections: true, harf: true, deduction: true, scramble: true, roothive: true, juz: true}));"
            "localStorage.setItem('quraniq_current_mode', 'connections')"
        )
        page.goto(BASE_URL, wait_until="domcontentloaded")
        wait_for_ded(page)
        info = page.evaluate(READ_PUZZLE_JS)
        active_date = info["date"]
        day = info["day"]
        if not active_date:
            failures.append("active puzzle date is null (puzzle did not load?)")
            print("FAIL:")
            for f in failures:
                print(f"  - {f}")
            return 1
        print(f"active puzzle date: {active_date}, dayNumber: {day}")

        correct = {k: v["answer"] for k, v in info["cats"].items()}
        wrong = {k: v["wrong"] for k, v in info["cats"].items()}
        stale_date = (
            date.fromisoformat(active_date) - timedelta(days=1)
        ).isoformat()

        # --- Scenario A: stale-dated state must be discarded ---
        seed(page, day, stale_date, wrong)
        page.reload(wait_until="domcontentloaded")
        wait_for_ded(page)
        got = page.evaluate(READ_DED_JS)
        stored = page.evaluate(READ_STORED_JS, day)
        print(f"[A] after reload: {got}, stored puzzleDate: "
              f"{stored.get('puzzleDate') if stored else None}")
        if got["gameOver"] is not False:
            failures.append(f"A: stale state restored gameOver={got['gameOver']}")
        if got["sel"] != 0:
            failures.append(f"A: stale selections restored ({got['sel']})")
        if not stored or stored.get("puzzleDate") != active_date:
            failures.append("A: fresh state not re-saved with active puzzleDate")

        # --- Scenario B: current-dated state must be restored ---
        seed(page, day, active_date, correct)
        page.reload(wait_until="domcontentloaded")
        wait_for_ded(page)
        got = page.evaluate(READ_DED_JS)
        print(f"[B] after reload: {got}")
        if got["gameOver"] is not True or got["won"] is not True:
            failures.append(f"B: current-dated state not restored: {got}")

        # --- Scenario C: dateless legacy state must be restored ---
        seed(page, day, None, correct)
        page.reload(wait_until="domcontentloaded")
        wait_for_ded(page)
        got = page.evaluate(READ_DED_JS)
        print(f"[C] after reload: {got}")
        if got["gameOver"] is not True:
            failures.append(f"C: dateless legacy state wiped: {got}")

        # --- Scenario D: hash <-> mode stay in sync ---
        page.evaluate("() => { window.location.hash = '#harf'; }")
        try:
            page.wait_for_function(
                "() => app.currentMode === 'harf'", timeout=5000
            )
        except Exception:
            failures.append("D: hashchange to #harf did not switch mode")
        page.click('.mode-tab[data-mode="connections"]')
        try:
            page.wait_for_function(
                "() => window.location.hash === '#connections'", timeout=5000
            )
        except Exception:
            failures.append("D: switching to Connections did not write #connections")
        print(f"[D] mode={page.evaluate('() => app.currentMode')}, "
              f"hash={page.evaluate('() => window.location.hash')}")

        page.close()
        browser.close()

    if failures:
        print("\nFAIL:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nAll stale-state regression checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
