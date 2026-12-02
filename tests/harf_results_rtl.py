"""
Playwright regression check for issue #278 (Harf results squares flipped).

The board renders dir="rtl", so the first typed letter sits rightmost.
showHarfResult built the emoji grid in typed order with no reversal, so
the modal grid and the share text were mirrored against the board.

Fix under test: each row is reversed when the grid is built, in both the
normal and hint-row branches, so the grid matches the board order.

Check: seed a known evaluation (normal row + hint row), call
showHarfResult in cache-only mode, and assert app.lastResults['harf']
carries the reversed grid and the share text contains it. Also pins the
premise: the board really is dir="rtl".

Run: python3 tests/harf_results_rtl.py
Requires: a local server on :8765 (python3 -m http.server 8765) and
playwright chromium (python3 -m playwright install chromium).
"""
import sys

from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8765/"

SETUP_JS = """
(a) => {
  harf.evaluations = [a.normal, a.hint];
  harf.hintRows = [1];
  harf.hintsUsed = 1;
  showHarfResult(true, true);
  const d = app.lastResults['harf'];
  return {
    grid: d.emojiGrid,
    shareHasGrid: d.shareText.includes(d.emojiGrid),
    boardDir: document.getElementById('harf-board').getAttribute('dir'),
  };
}
"""


def main():
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        # Block every non-local request: external egress from this host
        # hangs and delays DOMContentLoaded (see stale_state_regression).
        def _route_handler(route):
            if route.request.url.startswith("http://localhost:8765/"):
                route.continue_()
            else:
                route.abort()

        page.route("**/*", _route_handler)
        page.add_init_script(
            "localStorage.setItem('quraniq_onboarded', '1');"
            "localStorage.setItem('quraniq_current_mode', 'harf')"
        )
        page.goto(BASE_URL, wait_until="domcontentloaded")
        page.wait_for_function(
            "() => typeof harf !== 'undefined' && !!harf.puzzle", timeout=15000
        )
        n = page.evaluate("() => harf.wordLen")
        print(f"word length: {n}")
        # Normal row: first typed letter correct, second present, rest absent.
        normal = ["correct", "present"] + ["absent"] * (n - 2)
        # Hint row: the revealed letter is the first typed one.
        hint = ["correct"] + ["absent"] * (n - 1)
        # Board order (RTL: first typed = rightmost) means the LTR grid
        # must show each row reversed.
        want_row0 = "⬛" * (n - 2) + "🟨🟩"
        want_row1 = "⬜" * (n - 1) + "💡"
        want_grid = want_row0 + "\n" + want_row1

        got = page.evaluate(SETUP_JS, {"normal": normal, "hint": hint})
        print(f"board dir: {got['boardDir']}")
        print(f"grid:\n{got['grid']}")
        if got["boardDir"] != "rtl":
            failures.append(f"board dir is {got['boardDir']!r}, expected 'rtl'")
        if got["grid"] != want_grid:
            failures.append(
                f"grid mismatch:\n  got:      {got['grid']!r}\n"
                f"  expected: {want_grid!r}"
            )
        if not got["shareHasGrid"]:
            failures.append("share text does not contain the grid")
        page.close()
        browser.close()

    if failures:
        print("\nFAIL:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nAll Harf RTL grid checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
