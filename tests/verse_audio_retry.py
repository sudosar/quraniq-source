"""
Playwright regression check for issue #279 (verse audio fails silently).

The Connections player gave zero feedback on failure (onerror / play()
rejection just flipped the button back to play), and quranAudio.cache
reused an Audio element that had failed once, so retrying never
re-fetched. A 300ms delayed autoplay on row expand / slide change also
fired outside the user-gesture window, so Chrome's autoplay policy could
reject it with NotAllowedError, again silently.

Fix under test:
  (a) on error: toast "Couldn't load recitation — tap to retry", drop the
      failed element from the cache, log the failing URL. A retry creates
      a fresh Audio element. Autoplay blocks get their own toast and keep
      the (healthy) element cached.
  (b) the two 300ms setTimeout autoplays in connections.js now call
      playQuranAudio synchronously, inside the click gesture.

Checks:
  1. Point the player at a local 404 URL and play: a toast with the
     retry message appears, the cache entry is evicted, a console
     warning names the failing URL, and a retry creates a fresh Audio
     element (not the cached failed one).
  2. Expanding a solved Connections row calls play synchronously:
     immediately after toggleCarousel returns, quranAudio.playing is
     true and a current element exists (with the old 300ms delay both
     would still be false/null at that instant).

Run: python3 tests/verse_audio_retry.py
Requires: a local server on :8765 (python3 -m http.server 8765) and
playwright chromium (python3 -m playwright install chromium).
"""
import sys

from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8765/"

SEED_ROW_JS = """
async () => {
  const res = await fetch('/data/daily_puzzle.json');
  const data = await res.json();
  const cats = data.puzzle.categories;
  const cat = cats.find(c => c.items && c.items[0] && c.items[0].verse) || cats[0];
  conn.puzzle = { id: 'daily', categories: cats };
  conn.solved = [{
    name: cat.name, nameEn: cat.nameEn, color: cat.color || 'purple',
    items: cat.items,
  }];
  renderSolvedRows();
  return { name: cat.nameEn, items: cat.items.length };
}
"""


def main():
    failures = []
    warnings = []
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
        page.on("console", lambda m: warnings.append(m.text)
                if m.type in ("warning", "error") else None)
        page.add_init_script(
            "localStorage.setItem('quraniq_onboarded', '1');"
            "localStorage.setItem('quraniq_current_mode', 'connections')"
        )
        page.goto(BASE_URL, wait_until="domcontentloaded")
        page.wait_for_selector("#connections-solved", state="attached",
                               timeout=10000)
        page.wait_for_function(
            "() => typeof quranAudio !== 'undefined'", timeout=10000
        )

        # --- Check 1: failed load toasts, evicts, logs, retries fresh ---
        page.evaluate(
            "() => { quranAudio.baseUrl = "
            "'http://localhost:8765/__nope__/'; }"
        )
        page.evaluate("() => playVerseAudio('1:1', null)")
        try:
            page.wait_for_selector(".toast", timeout=5000)
        except Exception:
            failures.append("1: no toast appeared after failed audio load")
            toast_text = None
        else:
            toast_text = page.evaluate(
                "() => document.querySelector('.toast').textContent"
            )
            print(f"[1] toast: {toast_text!r}")
            if toast_text != "Couldn't load recitation — tap to retry":
                failures.append(f"1: wrong toast text: {toast_text!r}")
        cached = page.evaluate("() => ('1:1' in quranAudio.cache)")
        print(f"[1] still cached after failure: {cached}")
        if cached:
            failures.append("1: failed Audio element still in cache")
        if not any("__nope__" in w and "001001.mp3" in w for w in warnings):
            failures.append(
                f"1: no console warning naming the failing URL: {warnings}"
            )
        fresh = page.evaluate(
            "() => { const first = quranAudio.current; "
            "playVerseAudio('1:1', null); "
            "return quranAudio.current !== first; }"
        )
        print(f"[1] retry created a fresh Audio element: {fresh}")
        if not fresh:
            failures.append("1: retry reused the failed cached Audio element")

        # --- Check 2: row-expand autoplay is synchronous ---
        page.evaluate(
            "() => { quranAudio.baseUrl = 'https://everyayah.com/data/'; }"
        )
        info = page.evaluate(SEED_ROW_JS)
        print(f"[2] seeded solved row: {info}")
        got = page.evaluate(
            "() => { toggleCarousel(0); return { playing: quranAudio.playing,"
            " hasCurrent: !!quranAudio.current }; }"
        )
        print(f"[2] immediately after toggleCarousel: {got}")
        if got["playing"] is not True or got["hasCurrent"] is not True:
            failures.append(
                "2: play() not called synchronously on row expand "
                f"(still delayed?): {got}"
            )
        page.close()
        browser.close()

    if failures:
        print("\nFAIL:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nAll verse-audio retry checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
