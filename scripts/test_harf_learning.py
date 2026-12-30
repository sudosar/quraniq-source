#!/usr/bin/env python3
"""
Tests for the Harf learning card fields (harf_learning.py): transliteration,
meaning, root and the word's place in its verse.

They are extras, so the main promise is that nothing the model or the Quran API
does can lose the puzzle. Offline: no API keys, no network.
"""
import contextlib
import glob
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import generate_daily_puzzle as gen
import harf_learning as hl

PASS = FAIL = 0
with open(gen.ROOT_LEXICON_PATH, encoding="utf-8") as f:
    LEX = json.load(f)


def test(name, got, want=True):
    global PASS, FAIL
    if got == want:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name}: got {got!r}, want {want!r}")


print("\n1. Transliteration of vowelled words")
for ar, want in {
    "بَصِير": "baṣīr", "رَحْمَة": "raḥmah", "قَوْم": "qawm", "سَمَاء": "samāʾ", "إِيمَان": "īmān", "آيَة": "āyah",
    "تَقْوَى": "taqwā", "رَأْفَة": "raʾfah", "سُنَّة": "sunnah", "وَلِيًّا": "waliyyan", "رَحْمَٰن": "raḥmān",
    "مَّجِيدٌ": "majīdun", "الْحَقّ": "al-ḥaqq", "الصَّمَدُ": "al-ṣamadu", "اللَّيْلِ": "al-layli", "جُندٌ": "jundun",
    "كَفَرُوا": "kafarū", "عَفْو": "ʿafw", "يُكَوِّرُ": "yukawwiru", "أَعْطَىٰ": "aʿṭā",
    "بصير": None, "رحمة": None, "": None, "mercy": None,
}.items():
    test(f"{ar or '(empty)'} -> {want}", hl.transliterate(ar), want)

print("\n2. Place in the verse")
def place(word, verse): return hl.find_word_position(word, verse.split(), gen.normalize_arabic)
test("last word of 31:28", place("بصير", "إِنَّ ٱللَّهَ سَمِيعٌۢ بَصِيرٌ"), 4)
test("Uthmani spelling and article", place("سماوات", "خَلَقَ ٱلسَّمَـٰوَٰتِ وَٱلْأَرْضَ"), 2)
test("attached pronoun", place("وضع", "وَٱلْأَرْضَ وَضَعَهَا لِلْأَنَامِ"), 2)
test("an exact word beats an earlier lookalike", place("رحمة", "وَرَحْمَتِى هُدًى رَحْمَةٌ"), 3)
test("an unrelated verse gives none", place("بصير", "قُلْ هُوَ ٱللَّهُ أَحَدٌ"), None)

print("\n3. Root")
def root(word, display, claimed=None): return hl.pick_root(word, display, claimed, LEX)
test("from the lexicon", root("بصير", "بَصِير"), "بصر")
test("the lexicon beats a wrong claim", root("بصير", "بَصِير", "صبر"), "بصر")
test("الْحَقّ is not the verb أَلْحَقَ", root("الحق", "الْحَقّ", "حقق"), "حقق")
test("a claimed root fills a gap", root("بينات", "بَيِّنَاتٍ", "ب ي ن"), "بين")
test("a claimed root that is not in the word is refused", root("بينات", "بَيِّنَاتٍ", "كتب"), None)
test("a claimed non-root is refused", root("بينات", "بَيِّنَاتٍ", "بببب"), None)

print("\n4. Meaning")
test("plain text passes", hl.clean_meaning(" mercy. "), "mercy")
test("blank, overlong, Arabic, markup and non-text are refused",
     [hl.clean_meaning(v) for v in ("", "x" * 90, "رحمة mercy", "<b>mercy</b>", None, 7, ["a"])], [None] * 7)
WBW = [{"arabic": "سَمِيعٌۢ", "english": "(is) All-Hearer"}, {"arabic": "بَصِيرٌ", "english": "All-Seer"}]
BASE = {"word": "بصير", "display": "بَصِير", "hint": "h", "verseRef": "31:28"}
def fields(extra=None, wbw=WBW): return hl.learning_fields({**BASE, **(extra or {})}, wbw, LEX, gen.normalize_arabic)
test("the model's meaning is used", fields({"meaning": "all-seeing"})["meaning"], "all-seeing")
test("else the verse's gloss", fields()["meaning"], "All-Seer")
test("else the lexicon's", fields(wbw=None)["meaning"], "all-seer")
test("a bracketed gloss loses its helper words", hl._gloss_meaning("(is) All-Hearer"), "All-Hearer")
test("no usable vowels: the model's transliteration if its consonants fit",
     [fields({"display": "بصير", "translit": t}).get("translit") for t in ("baṣīr", "samīʿ", "", None)],
     ["baṣīr", None, None, None])
test("everything together", fields({"meaning": "all-seeing"}),
     {"translit": "baṣīr", "meaning": "all-seeing", "root": "بصر", "wordPosition": 2})

print("\n5. The puzzle always survives")
VERSE = {"arabic": "إِنَّ ٱللَّهَ سَمِيعٌۢ بَصِيرٌ", "english": "Allah is Hearing and Seeing.", "wbw": WBW}


def enrich(puzzle, verse=VERSE, lexicon=None):
    fetch, path = gen.fetch_verse_text, gen.ROOT_LEXICON_PATH
    gen.fetch_verse_text = lambda ref: verse
    gen.ROOT_LEXICON_PATH = lexicon or path
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return gen.enrich_harf_with_verses(dict(puzzle))
    finally:
        gen.fetch_verse_text, gen.ROOT_LEXICON_PATH = fetch, path


JUNK = {"meaning": ["x"], "translit": 5, "root": {"a": 1}, "wordPosition": "9"}
test("junk from the model is replaced", {k: enrich({**BASE, **JUNK}).get(k) for k in JUNK},
     {"meaning": "All-Seer", "translit": "baṣīr", "root": "بصر", "wordPosition": 2})
test("a model that sends no extras still publishes", enrich(BASE)["verse"], "31:28 - Allah is Hearing and Seeing.")
test("Quran API down: puzzle kept, no position", (enrich(BASE, None)["word"], "wordPosition" in enrich(BASE, None)), ("بصير", False))
broken = enrich({**BASE, **JUNK}, lexicon="/nonexistent.json")
test("lexicon missing: puzzle kept, unchecked fields dropped", (broken["word"], [k for k in JUNK if k in broken]), ("بصير", []))
test("extras never fail validation",
     gen.validate_harf({**BASE, **JUNK}, {"harf": {k: set() for k in ("words", "hints", "verseRefs", "surahs")}, "all_verses": set()})[0], [])

print("\n6. Every published word")
n, count = 0, {"translit": 0, "root": 0, "wordPosition": 0}
for path in sorted(glob.glob(os.path.join(gen.DATA_DIR, "history", "2026-*.json"))):
    with open(path, encoding="utf-8") as f:
        old = json.load(f).get("harf") or {}
    if not old.get("arabicVerse"):
        continue
    n += 1
    words = [{"arabic": w, "english": ""} for w in old["arabicVerse"].split() if gen.normalize_arabic(w)]
    got = hl.learning_fields(old, words, LEX, gen.normalize_arabic)
    for k in count:
        count[k] += k in got
print(f"  {n} words: {count}")
test("at least 95% get a transliteration, 90% a place in the verse, 80% a root with no model help",
     count["translit"] >= .95 * n and count["wordPosition"] >= .9 * n and count["root"] >= .8 * n)

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
