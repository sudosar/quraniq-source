#!/usr/bin/env python3
"""
Tests for the never-featured verse preference (Dec 2026 new-verse drought).

From 12 Dec 2026 (#294, which correctly scoped Connections refs in
all_verses to the 60-day cooldown) almost every published verse was one
players had already been shown: new verses/day fell from ~18 to ~2. These
tests pin the fix:

  * history["featured"] = every verse ever featured (all games, all time,
    surviving the 365-day history cleanup via an archive), separate from
    the cooldown sets, which are unchanged;
  * the Connections allowlist ranks never-featured passages first, accepts
    never-featured verses anywhere, and still accepts everything it used
    to (re-ranking must never reject a ref that used to pass);
  * Connections and Harf move a correctly cited word onto a never-featured
    verse with the same word form, and fall back to the model's verse when
    the fresh one fails any later gate (no lost categories);
  * Scramble offers a never-featured list and insists on it for the first
    attempts only, then accepts any verse (no starved game);
  * the #294 cooldown behaviour is untouched.

Offline: no API keys, no network. call_model, fetch_verse_text and the
grader are stubbed.
"""
import copy
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_daily_puzzle as gen
import verse_freshness as vf
from surah_ranges import offered_ranges, allowlist_accepts, ref_in_ranges, VERSES_PER_SURAH

PASS = 0
FAIL = 0


def test(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name}")
        if detail:
            print(f"    → {detail}")


ALL_REFS = [f"{s}:{a}" for s in range(1, 115) for a in range(1, VERSES_PER_SURAH[s - 1] + 1)]


def featured_all_but(fresh):
    """A featured map where only `fresh` refs have never been featured."""
    fresh = set(fresh)
    return {r: "2026-06-01" for r in ALL_REFS if r not in fresh}


def empty_history():
    tmp = tempfile.mkdtemp()
    old = gen.HISTORY_DIR
    gen.HISTORY_DIR = tmp
    try:
        h = gen.load_history()
    finally:
        gen.HISTORY_DIR = old
        shutil.rmtree(tmp)
    return h


def write_day(d, date_str, data):
    with open(os.path.join(d, f"{date_str}.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def day_str(days_ago):
    return (datetime.utcnow() - timedelta(days=days_ago)).strftime("%Y-%m-%d")


def conn_day(refs, theme="Theme"):
    return {"connections": {"categories": [{
        "name": "ت", "nameEn": theme, "color": "yellow",
        "items": [{"ar": f"w{r}", "en": "w", "ref": r, "verse": "v"} for r in refs],
    }]}}


# ── 1. featured_refs_in_day ─────────────────────────────────────────
print("\n1. featured_refs_in_day counts the four verse games only")
day = {
    "connections": {"categories": [{"items": [{"ref": "2:255"}, {"ref": "bad"}]}]},
    "harf": {"verseRef": "3:8"},
    "deduction": {"verse": "Some text (40:37)"},
    "scramble": {"reference": "Surah Al-Jumu'ah (62:10)"},
    "roothive": {"words": [{"senses": [{"ref": "9:9"}]}]},
}
got = vf.featured_refs_in_day(day)
test("connections, harf, deduction (legacy verse), scramble (reference)",
     got == {"2:255", "3:8", "40:37", "62:10"}, str(got))
test("root hive example verses are not counted", "9:9" not in got)
test("legacy 'wordle' key counts as harf", vf.featured_refs_in_day({"wordle": {"verseRef": "1:2"}}) == {"1:2"})
test("garbage day is empty", vf.featured_refs_in_day(None) == set() and vf.featured_refs_in_day({}) == set())
f = {}
vf.note_featured(f, {"1:1"}, "2026-01-02")
vf.note_featured(f, {"1:1"}, "2026-01-01")
test("note_featured keeps the latest date", f == {"1:1": "2026-01-02"})
test("freshness_key: never-featured sorts before oldest before newest",
     sorted(["1:3", "1:2", "1:1"], key=lambda r: vf.freshness_key(r, {"1:1": "2026-05-01", "1:2": "2026-01-01"}))
     == ["1:3", "1:2", "1:1"])
test("is_fresh is False when featured map unknown (no preference without data)",
     vf.is_fresh("1:1", {}) is False and vf.is_fresh("1:1", {"1:2": "x"}) is True)


# ── 2. load_history: featured ignores cooldown windows; #294 intact ──
print("\n2. load_history builds 'featured' across all history; cooldown sets unchanged (#294)")
tmp = tempfile.mkdtemp()
old_dir = gen.HISTORY_DIR
gen.HISTORY_DIR = tmp
try:
    write_day(tmp, day_str(90), conn_day(["80:28"], "Old"))
    write_day(tmp, day_str(5), conn_day(["95:1"], "Recent"))
    write_day(tmp, day_str(200), {"harf": {"verseRef": "3:8", "word": "x"}})
    h = gen.load_history()
    test("90-day Connections ref is featured", h["featured"].get("80:28") == day_str(90))
    test("90-day Connections ref is NOT on cooldown (#294 preserved)", "80:28" not in h["all_verses"])
    test("5-day Connections ref is featured AND on cooldown", "95:1" in h["featured"] and "95:1" in h["all_verses"])
    test("200-day harf ref is featured", "3:8" in h["featured"])
    h2 = gen.load_history(exclude_date=day_str(5))
    test("exclude_date also excludes that day from 'featured' (regenerating a day)", "95:1" not in h2["featured"])
finally:
    gen.HISTORY_DIR = old_dir
    shutil.rmtree(tmp)


# ── 3. 365-day cleanup archives featured refs ───────────────────────
print("\n3. 365-day cleanup keeps 'ever featured' in an archive")
tmp = tempfile.mkdtemp()
gen.HISTORY_DIR = tmp
try:
    old_day = day_str(400)
    write_day(tmp, old_day, conn_day(["26:200"]))
    write_day(tmp, day_str(10), conn_day(["26:201"]))
    h = gen.load_history()
    test("old history file deleted", not os.path.exists(os.path.join(tmp, f"{old_day}.json")))
    test("its refs stay featured in this run", h["featured"].get("26:200") == old_day)
    test("archive written inside the history dir",
         os.path.exists(os.path.join(tmp, vf.FEATURED_ARCHIVE_NAME)))
    test("the 400-day ref is not on cooldown", "26:200" not in h["all_verses"])
    h = gen.load_history()
    test("next run: still featured, read from the archive", h["featured"].get("26:200") == old_day)
    test("next run: recent day still read from history", "26:201" in h["featured"])
    test("archive file is not mistaken for a history day", len(h["connections"]["themes"]) == 1)
finally:
    gen.HISTORY_DIR = old_dir
    shutil.rmtree(tmp)

tmp = tempfile.mkdtemp()
gen.HISTORY_DIR = tmp
try:
    old_day = day_str(400)
    write_day(tmp, old_day, conn_day(["26:200"]))
    os.makedirs(os.path.join(tmp, vf.FEATURED_ARCHIVE_NAME))  # make the archive unwritable
    gen.load_history()
    test("archive write failure keeps the old file for the next run",
         os.path.exists(os.path.join(tmp, f"{old_day}.json")))
finally:
    gen.HISTORY_DIR = old_dir
    shutil.rmtree(tmp)


# ── 4. offered_ranges ranking ───────────────────────────────────────
print("\n4. offered_ranges ranks never-featured passages first; nothing else changes")
blocked = {"2:50", "3:100"}
test("no featured map: identical to before", offered_ranges(blocked) == offered_ranges(blocked, featured=None)
     and offered_ranges(blocked) == offered_ranges(blocked, featured={}))
fresh = [f"85:{a}" for a in range(1, 23)] + ["2:200", "2:201"]
feat = featured_all_but(fresh)
ranked = offered_ranges(blocked, featured=feat)
test("surah with most never-featured verses is offered first",
     list(ranked)[0] == 85, str(list(ranked)[:5]))
test("a short surah outside the top-20-by-size makes the list when it has fresh verses",
     85 in ranked and 85 not in offered_ranges(blocked), str(list(offered_ranges(blocked))))
test("still 20 surahs (fresh-less surahs fill the remaining slots)", len(ranked) == 20)
test("each surah keeps the run holding its fresh verses",
     ref_in_ranges("2:200", ranked), str(ranked.get(2)))
free_set = {f"{s}:{a}" for s, runs in offered_ranges(blocked, max_surahs=200).items()
            for lo, hi in runs for a in range(lo, hi + 1)}
test("ranking never offers a blocked ref",
     not any(ref_in_ranges(b, ranked) for b in blocked))


# ── 5. allowlist acceptance is a superset of the old one ────────────
print("\n5. allowlist_accepts: old runs + fresh-ranked runs + any never-featured verse")
legacy = offered_ranges(blocked)
legacy_ref = next(f"{s}:{runs[0][0]}" for s, runs in legacy.items() if not ref_in_ranges(f"{s}:{runs[0][0]}", ranked))
test("a ref the old allowlist accepted is still accepted", allowlist_accepts(legacy_ref, ranked, feat, legacy))
test("without legacy ranges that same ref would be rejected (why legacy is passed)",
     not allowlist_accepts(legacy_ref, ranked, feat))
test("never-featured verse outside every run is accepted", allowlist_accepts("2:201", {}, feat))
test("featured verse outside every run is rejected", not allowlist_accepts("2:202", {}, feat))
test("no featured map: never-featured exception off", not allowlist_accepts("2:201", {}, {}))
test("non-existent ayah is never accepted", not allowlist_accepts("2:999", {}, feat))


# ── 6. freshen_category_refs ────────────────────────────────────────
print("\n6. Connections: correctly cited words move to never-featured verses with the same form")
SUN = gen._same_form_verses("الشَّمْسَ")
HEARTS = gen._same_form_verses("قُلُوبُهُم")
HANDS = gen._same_form_verses("أَيْدِيهِمْ")
EYES = gen._same_form_verses("أَعْيُنِ")
test("fixture words have several same-form verses", min(map(len, (SUN, HEARTS, HANDS, EYES))) >= 4)


def body_cat():
    return {"name": "أَعْضَاء", "nameEn": "Body parts mentioned in the Quran", "items": [
        {"ar": "قُلُوبُهُم", "en": "their hearts", "ref": HEARTS[0]},
        {"ar": "أَعْيُنِ", "en": "(the) eyes", "ref": EYES[0]},
        {"ar": "أَيْدِيهِمْ", "en": "their hands", "ref": HANDS[0]},
        {"ar": "الشَّمْسَ", "en": "the sun", "ref": SUN[0]},
    ]}


def hist_with(featured, cooldown=()):
    h = empty_history()
    h["connections"]["verses"] = set(cooldown)
    h["all_verses"] = set(cooldown)
    h["featured"] = featured
    return h


target_hearts, target_sun = HEARTS[-1], SUN[-1]
h = hist_with(featured_all_but({target_hearts, target_sun}))
cat = body_cat()
moved = gen.freshen_category_refs(cat, h, [])
refs = [it["ref"] for it in cat["items"]]
test("featured hearts ref moved to the never-featured hearts verse", refs[0] == target_hearts, str(refs))
test("featured sun ref moved to the never-featured sun verse", refs[3] == target_sun, str(refs))
test("words with no fresh verse keep the model's ref", refs[1] == EYES[0] and refs[2] == HANDS[0])
test("returns the original refs of moved items", moved == {0: HEARTS[0], 3: SUN[0]}, str(moved))
e, v, _ = gen.validate_single_category(copy.deepcopy(cat), 0, h, [])
test("freshened category passes validation (no 'outside the passages' violation)",
     not e and not [x for x in v if "outside" in x or "reused" in x], str(v))
restored = gen._restore_category_refs(cat, moved)
test("_restore_category_refs puts the model's refs back",
     [it["ref"] for it in restored["items"]] == [it["ref"] for it in body_cat()["items"]])

h = hist_with(featured_all_but({target_hearts}), cooldown={target_hearts})
cat = body_cat()
test("a never-featured verse on cooldown is never chosen", gen.freshen_category_refs(cat, h, []) == {}
     and cat["items"][0]["ref"] == HEARTS[0])

h = hist_with(featured_all_but({target_hearts}))
prev = [{"nameEn": "Prev", "items": [{"ar": "x", "en": "x", "ref": target_hearts}]}]
cat = body_cat()
test("a verse already used by an earlier category today is never chosen",
     gen.freshen_category_refs(cat, h, prev) == {})

h = hist_with({})
cat = body_cat()
test("no featured map: freshen is a no-op", gen.freshen_category_refs(cat, h, []) == {}
     and [it["ref"] for it in cat["items"]] == [it["ref"] for it in body_cat()["items"]])
h = empty_history()
del h["featured"]
test("history without a 'featured' key (older callers): no-op", gen.freshen_category_refs(body_cat(), h, []) == {})

# Passage-anchor guard: 3 items in one surah, the 4th's only fresh verse in the same passage.
s = int(SUN[0].split(":")[0])
cat = {"name": "x", "nameEn": "Test", "items": [
    {"ar": "a", "en": "a", "ref": f"{s}:1"}, {"ar": "b", "en": "b", "ref": f"{s}:2"},
    {"ar": "c", "en": "c", "ref": f"{s}:3"}, {"ar": "الشَّمْسَ", "en": "the sun", "ref": "1:1"}]}
near = [r for r in SUN if int(r.split(":")[0]) == s and int(r.split(":")[1]) <= 20]
if near:
    h = hist_with(featured_all_but({near[0]}))
    gen.freshen_category_refs(cat, h, [])
    test("never moves a word to make all 4 refs one short passage", cat["items"][3]["ref"] == "1:1",
         cat["items"][3]["ref"])
else:
    test("never moves a word to make all 4 refs one short passage",
         gen._one_passage([f"{s}:1", f"{s}:2", f"{s}:3", f"{s}:9"]) and not gen._one_passage([f"{s}:1", f"{s}:2", f"{s}:3", f"{s}:90"]))

print("\n6b. repair prefers never-featured, then longest-unseen verses")
h = hist_with({r: "2026-06-01" for r in ALL_REFS if r != SUN[2]} | {SUN[1]: "2026-01-01"}, cooldown={SUN[0]})
cat = body_cat()
gen.repair_category_refs(cat, h, [])
test("cooldown sun ref repaired to the never-featured sun verse", cat["items"][3]["ref"] == SUN[2], cat["items"][3]["ref"])
h = hist_with({r: "2026-06-01" for r in ALL_REFS}, cooldown={SUN[0]})
_, _rng, _feat, _leg = gen._connections_ref_pool(h, [])
_ok = [r for r in gen._verses_for_word("الشَّمْسَ") if r != SUN[0] and allowlist_accepts(r, _rng, _feat, _leg)]
oldest = _ok[-1]  # last in ref order, so only the date can make it win
h["featured"][oldest] = "2026-01-01"
cat = body_cat()
gen.repair_category_refs(cat, h, [])
test("with no fresh verse, the longest-unseen acceptable one wins",
     len(_ok) >= 2 and cat["items"][3]["ref"] == oldest, f"{cat['items'][3]['ref']} vs {oldest} of {_ok}")


# ── 7. Connections generation loop: fallback never loses a category ──
print("\n7. Connections loop: fresh verses used when they pass, model's verses when they don't")


class Stubs:
    def __init__(self, model_fn, fetch_fn, grade_fn=None):
        self.model_fn, self.fetch_fn = model_fn, fetch_fn
        self.grade_fn = grade_fn or (lambda cat, m: ("pass", [], "", "stub"))
        self.calls = 0

    def __enter__(self):
        self._orig = (gen.call_model, gen.fetch_verse_text, gen.self_grade_category,
                      gen._SECOND_PASS_COOLDOWN_S, gen._BUG_REPORT_DIR, gen.time.sleep)

        def fake_call(prompt, model_config, system_msg=None):
            self.calls += 1
            return self.model_fn(prompt, self.calls)

        gen.call_model = fake_call
        gen.fetch_verse_text = self.fetch_fn
        gen.self_grade_category = self.grade_fn
        gen._SECOND_PASS_COOLDOWN_S = 0
        gen._BUG_REPORT_DIR = tempfile.mkdtemp()
        gen.time.sleep = lambda s: None
        gen._RUN_REJECTED_THEMES.clear()
        return self

    def __exit__(self, *exc):
        (gen.call_model, gen.fetch_verse_text, gen.self_grade_category,
         gen._SECOND_PASS_COOLDOWN_S, gen._BUG_REPORT_DIR, gen.time.sleep) = self._orig
        gen._RUN_REJECTED_THEMES.clear()
        return False


WORD_OF = {}
for it in body_cat()["items"]:
    for r in gen._same_form_verses(it["ar"]):
        WORD_OF.setdefault(r, it)


def fetch_ok(ref):
    it = WORD_OF.get(ref)
    if not it:
        return {"arabic": "xx yy", "english": "", "wbw": []}
    return {"arabic": f"xx {it['ar']} yy", "english": "t", "wbw": [{"arabic": it["ar"], "english": it["en"]}]}


def fetch_fresh_broken(fresh):
    def f(ref):
        if ref in fresh:
            return {"arabic": "xx yy", "english": "", "wbw": []}  # word not in verse
        return fetch_ok(ref)
    return f


fresh_targets = {target_hearts, target_sun}
model_refs = [it["ref"] for it in body_cat()["items"]]

with Stubs(lambda p, n: json.dumps(body_cat()), fetch_ok) as st:
    out = gen._generate_single_category(0, [], hist_with(featured_all_but(fresh_targets)), "2026-12-21")
    test("fresh verses pass every gate: category accepted with them",
         out is not None and out["items"][0]["ref"] == target_hearts and out["items"][3]["ref"] == target_sun,
         str(out and [i["ref"] for i in out["items"]]))
    test("…on the first model call", st.calls == 1, str(st.calls))

with Stubs(lambda p, n: json.dumps(body_cat()), fetch_fresh_broken(fresh_targets)) as st:
    out = gen._generate_single_category(0, [], hist_with(featured_all_but(fresh_targets)), "2026-12-21")
    test("fresh verse fails word-in-verse: falls back to the model's verses",
         out is not None and [i["ref"] for i in out["items"]] == model_refs,
         str(out and [i["ref"] for i in out["items"]]))
    test("…without another model call", st.calls == 1, str(st.calls))


def grade_rejects_fresh(cat, m):
    if any(it.get("ref") in fresh_targets for it in cat.get("items", [])):
        return "fail", [1], "off-theme in that verse", "stub"
    return "pass", [], "", "stub"


with Stubs(lambda p, n: json.dumps(body_cat()), fetch_ok, grade_rejects_fresh) as st:
    out = gen._generate_single_category(0, [], hist_with(featured_all_but(fresh_targets)), "2026-12-21")
    test("fresh verse fails the post-enrich theme check (#260/#301): falls back to the model's verses",
         out is not None and [i["ref"] for i in out["items"]] == model_refs,
         str(out and [i["ref"] for i in out["items"]]))
    test("…without another model call", st.calls == 1, str(st.calls))
    test("…and the fallback category carries the model-verse glosses from enrich",
         out is not None and out["items"][0].get("verse", "").startswith("xx"))


def grade_rejects_all(cat, m):
    return "fail", [1], "off-theme", "stub"


with Stubs(lambda p, n: json.dumps(body_cat()), fetch_ok, grade_rejects_all) as st:
    out = gen._generate_single_category(0, [], hist_with(featured_all_but(fresh_targets)), "2026-12-21")
    test("a category the grader rejects either way is still rejected (gate not weakened)", out is None)

with Stubs(lambda p, n: json.dumps(body_cat()), fetch_ok) as st:
    prompt_seen = []
    real = gen.call_model

    def capture(prompt, mc, system_msg=None):
        prompt_seen.append(prompt)
        return json.dumps(body_cat())
    gen.call_model = capture
    gen._generate_single_category(0, [], hist_with(featured_all_but(fresh_targets)), "2026-12-21")
    gen.call_model = real
    test("prompt tells the model never-featured passages come first",
         prompt_seen and "NEVER appeared in a QuranIQ puzzle" in prompt_seen[0])


# ── 8. Harf ─────────────────────────────────────────────────────────
print("\n8. Harf: verse moves to a never-featured verse with the word; falls back if rejected")


def harf_hist(featured, verse_refs=(), surahs=()):
    h = empty_history()
    h["featured"] = featured
    h["harf"]["verseRefs"] = set(verse_refs)
    h["harf"]["surahs"] = set(surahs)
    return h


p = {"word": "الشمس", "display": "الشَّمْسَ", "hint": "h", "verseRef": SUN[0]}
h = harf_hist(featured_all_but({SUN[-1]}))
orig = gen.freshen_harf_ref(p, h)
test("harf verseRef moved to the never-featured verse", p["verseRef"] == SUN[-1] and orig == SUN[0], p["verseRef"])
p = {"word": "الشمس", "display": "الشَّمْسَ", "hint": "h", "verseRef": SUN[0]}
h = harf_hist(featured_all_but({SUN[-1]}), surahs={SUN[-1].split(":")[0]})
test("respects the 30-day harf surah cooldown", gen.freshen_harf_ref(p, h) is None and p["verseRef"] == SUN[0])
p = {"word": "الشمس", "display": "الشَّمْسَ", "hint": "h", "verseRef": SUN[0]}
h = harf_hist(featured_all_but({SUN[-1]}), verse_refs={SUN[-1]})
test("respects the harf verse cooldown", gen.freshen_harf_ref(p, h) is None)
p = {"word": "الشمس", "display": "الشَّمْسَ", "hint": "h", "verseRef": SUN[-1]}
test("already-fresh verse is left alone", gen.freshen_harf_ref(p, harf_hist(featured_all_but({SUN[-1]}))) is None)

harf_json = json.dumps({"word": "الشمس", "display": "الشَّمْسَ", "hint": "A bright light by day", "verseRef": SUN[0]})


def harf_fetch(broken_fresh):
    def f(ref):
        if broken_fresh and ref == SUN[-1]:
            return {"arabic": "xx yy", "english": "t", "wbw": []}
        return {"arabic": "xx الشَّمْسَ yy", "english": "t", "wbw": []}
    return f


with Stubs(lambda pr, n: harf_json, harf_fetch(False)) as st:
    out = gen.generate_game("harf", harf_hist(featured_all_but({SUN[-1]})), "2026-12-21")
    test("generate_game harf: published with the never-featured verse",
         out is not None and out["verseRef"] == SUN[-1] and st.calls == 1, str(out and out.get("verseRef")))
with Stubs(lambda pr, n: harf_json, harf_fetch(True)) as st:
    out = gen.generate_game("harf", harf_hist(featured_all_but({SUN[-1]})), "2026-12-21")
    test("generate_game harf: fresh verse rejected by enrich → model's verse, same attempt",
         out is not None and out["verseRef"] == SUN[0] and st.calls == 1, str(out and out.get("verseRef")))
    test("…and its verse text is the model verse's, not the rejected one",
         out is not None and "الشَّمْسَ" in out.get("arabicVerse", ""))


# ── 9. Scramble ─────────────────────────────────────────────────────
print("\n9. Scramble: never-featured list in the prompt; strict for 2 attempts, then any verse")
_, texts = gen._load_verse_corpus()
h = empty_history()
h["featured"] = {r: "2026-06-01" for r in ALL_REFS[: len(ALL_REFS) // 2]}
h["scramble"]["surahs"] = {"36"}
h["all_verses"] = {ALL_REFS[-1]}
cands = gen.scramble_fresh_candidates(h, "2026-12-21")
test("candidate list is non-empty and capped", 0 < len(cands) <= gen.SCRAMBLE_FRESH_CANDIDATES, str(len(cands)))
test("every candidate is never featured", all(r not in h["featured"] for r in cands))
test("every candidate is 5-15 words (Scramble rule 1)", all(5 <= len(texts[r].split()) <= 15 for r in cands))
test("no candidate from a surah on the 30-day scramble cooldown", all(r.split(":")[0] != "36" for r in cands))
test("no candidate on cooldown", ALL_REFS[-1] not in cands)
test("at most 2 candidates per surah",
     max(sum(1 for r in cands if r.split(":")[0] == s) for s in {r.split(":")[0] for r in cands}) <= 2)
test("deterministic for a date", cands == gen.scramble_fresh_candidates(h, "2026-12-21"))
test("changes from day to day", cands != gen.scramble_fresh_candidates(h, "2026-12-22"))
test("no featured map: no list", gen.scramble_fresh_candidates(empty_history(), "2026-12-21") == [])
prompt = gen.build_scramble_prompt(h, "2026-12-21")
test("prompt lists the never-featured verses", "NEVER-FEATURED VERSES" in prompt and cands[0] in prompt)
test("prompt without a featured map is unchanged (no list)",
     "NEVER-FEATURED" not in gen.build_scramble_prompt(empty_history(), "2026-12-21"))

stale = {"verseRef": ALL_REFS[0], "reference": f"Surah Al-Fatihah ({ALL_REFS[0]})"}
test("attempt 1 with a featured verse: violation",
     gen.scramble_freshness_violation(stale, h, 1, cands) is not None)
test("attempt 2 with a featured verse: violation",
     gen.scramble_freshness_violation(stale, h, 2, cands) is not None)
test("attempt 3: any verse accepted (fallback, game is never starved)",
     gen.scramble_freshness_violation(stale, h, 3, cands) is None)
test("no candidates at all: no violation", gen.scramble_freshness_violation(stale, h, 1, []) is None)
test("fresh verse: no violation", gen.scramble_freshness_violation({"verseRef": cands[0]}, h, 1, cands) is None)


def scr_json(ref):
    return json.dumps({"verseRef": ref, "reference": f"Surah X ({ref})", "segments": ["a", "b", "c", "d"],
                       "translations": ["a", "b", "c", "d"], "hint": "theme"})


def scr_fetch(ref):
    return {"arabic": "w1 w2 w3 w4 w5 w6", "english": "t",
            "wbw": [{"arabic": f"w{i}", "english": f"e{i}"} for i in range(1, 7)]}


def scr_model(pick_ref):
    """Stub model for the whole Scramble flow; st.calls counts puzzle prompts only."""
    def reply(prompt, _n):
        if "Is the hint an accurate description" in prompt:
            st.calls -= 1
            return '{"match": true, "why": ""}'
        return scr_json(pick_ref(st.calls))
    return reply


h_scr = empty_history()
h_scr["featured"] = dict(h["featured"])
stale_ref = next(r for r in ALL_REFS[:100] if 5 <= len(texts[r].split()) <= 15)
with Stubs(scr_model(lambda n: stale_ref), scr_fetch) as st:
    out = gen.generate_game("scramble", h_scr, "2026-12-21")
    test("model keeps citing a featured verse: accepted on attempt 3 (never fails the game)",
         out is not None and out["verseRef"] == stale_ref and st.calls == 3, f"calls={st.calls}")
fresh_pick = gen.scramble_fresh_candidates(h_scr, "2026-12-21")[0]
with Stubs(scr_model(lambda n: stale_ref if n == 1 else fresh_pick), scr_fetch) as st:
    out = gen.generate_game("scramble", h_scr, "2026-12-21")
    test("model switches to a listed verse after feedback: accepted on attempt 2",
         out is not None and out["verseRef"] == fresh_pick and st.calls == 2, f"calls={st.calls}")
with Stubs(scr_model(lambda n: stale_ref), scr_fetch) as st:
    out = gen.generate_game("scramble", empty_history(), "2026-12-21")
    test("no featured map: first attempt accepted as before", out is not None and st.calls == 1, f"calls={st.calls}")


# ── 10. Deduction prompt ────────────────────────────────────────────
print("\n10. Who Am I?: soft preference only (verse must match the figure)")
test("deduction prompt asks for a less commonly quoted verse",
     "less commonly quoted" in gen.build_deduction_prompt(empty_history(), "2026-12-21"))


print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
