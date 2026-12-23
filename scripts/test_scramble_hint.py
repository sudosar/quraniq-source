#!/usr/bin/env python3
"""
Tests for the Tarteeb hint guard (23 Dec 2026).

The puzzle was 21:9 but its hint described 21:107. The archive holds more
such pairs; the cases below are real published records. The guard:
  * deterministic: the model's own split must fit the cited verse;
  * a model judges hint against verse text, and no verdict means no;
  * a rejected hint is rewritten from the text, else replaced by a
    neutral one. The puzzle itself is never lost.

Offline: no API keys, no network. call_model is stubbed.
"""
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_daily_puzzle as gen
import hint_checks as hc

PASS = FAIL = 0
_, TEXTS = gen._load_verse_corpus()


def test(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def evidence(ref, segments):
    return hc.wrong_verse_evidence(segments, TEXTS[ref])


BAD_HINT = "A famous verse describing the Prophet Muhammad (peace be upon him) as a mercy to all creation"
GOOD_HINT = "Allah keeps His promise and destroys the transgressors"
RANGES_21_9 = ["words 1-1", "words 2-2", "words 3-3", "words 4-5"]

print("\n1. The model's split against the cited verse")
test("23 Dec 2026: 21:9 split as a 5-word verse is caught", evidence("21:9", RANGES_21_9))
test("the same split fits 21:107, the verse the hint described", evidence("21:107", RANGES_21_9) is None)
test("a correct 21:9 split passes", evidence("21:9", ["words 1-2", "words 3-4", "words 5-6", "words 7-8"]) is None)
test("'word 1' and 'words 2 to 8' are read as ranges", evidence("21:9", ["word 1", "words 2 to 8"]) is None)
test("21 Dec 2026 style: one word short is caught", evidence("42:41", ["words 1-4", "words 5-8"]))
test("Arabic of 49:10 cited as 24:62 is caught",
     evidence("24:62", ["إِنَّمَا الْمُؤْمِنُونَ", "إِخْوَةٌ", "فَأَصْلِحُوا بَيْنَ أَخَوَيْكُمْ", "وَاتَّقُوا اللَّهَ"]))
test("Arabic of 54:17 cited as 15:97 is caught",
     evidence("15:97", ["وَلَقَدْ يَسَّرْنَا", "الْقُرْآنَ", "لِلذِّكْرِ", "فَهَلْ مِن مُّدَّكِرٍ"]))
test("standard-script Arabic of the right verse passes despite Uthmani spelling",
     evidence("21:107", ["وَمَا أَرْسَلْنَاكَ", "إِلَّا", "رَحْمَةً", "لِّلْعَالَمِينَ"]) is None)
test("English segments are no evidence", evidence("21:9", ["Then We fulfilled", "the promise"]) is None)
test("missing segments or text are no evidence",
     hc.wrong_verse_evidence([], "x") is None and hc.wrong_verse_evidence(["words 1-2"], "") is None)

print("\n2. Replies are read strictly")
test("only a real boolean is a verdict",
     [hc.read_verdict(v) for v in ({"match": True}, {"match": False}, {"match": "true"}, {}, [])]
     == [True, False, None, None, None])
test("hints with markup, blank or overlong are refused",
     [hc.read_hint({"hint": h}) for h in ("<b>x</b>", "  ", "a" * 500, 7)] == [None] * 4)
test("neutral hint names only the reference", "verse 9 of surah 21" in hc.neutral_hint("21:9"))

print("\n3. ensure_scramble_hint")
MODEL = gen.MODEL_CHAIN[0]


def run(hint, segments, judge, rewrite=None):
    """judge(hint) -> bool or raw reply; rewrite -> hint text or raw reply."""
    puzzle = {"verseRef": "21:9", "segments": segments, "hint": hint, "arabic": TEXTS["21:9"],
              "verseEn": "Then We fulfilled for them the promise", "words": ["a", "b", "c", "d"]}
    before = dict(puzzle)
    prompts = []

    def fake(prompt, model_config, system_msg=None):
        prompts.append(prompt)
        if "Write a one-sentence" in prompt:
            return json.dumps({"hint": rewrite}) if rewrite else None
        verdict = judge(prompt)
        return json.dumps({"match": verdict}) if isinstance(verdict, bool) else verdict

    real, gen.call_model = gen.call_model, fake
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            out = gen.ensure_scramble_hint(puzzle, MODEL)
    finally:
        gen.call_model = real
    same = {k: v for k, v in out.items() if k != "hint"} == {k: v for k, v in before.items() if k != "hint"}
    return out["hint"], prompts, same


OK_RANGES = ["words 1-4", "words 5-8"]
honest = lambda prompt: "mercy to all creation" not in prompt
neutral = hc.neutral_hint("21:9")

hint, prompts, same = run(GOOD_HINT, OK_RANGES, honest)
test("a good hint is kept, one call", hint == GOOD_HINT and len(prompts) == 1)
test("the judge sees the real verse text", TEXTS["21:9"] in prompts[0] and "fulfilled for them" in prompts[0])
hint, _, same = run(BAD_HINT, OK_RANGES, honest, GOOD_HINT)
test("a wrong-verse hint is rewritten; nothing else changes", hint == GOOD_HINT and same)
hint, _, _ = run(BAD_HINT, RANGES_21_9, lambda p: True, GOOD_HINT)
test("split evidence overrides a judge that says yes", hint == GOOD_HINT)
test("a rewrite the judge refuses becomes neutral", run(BAD_HINT, OK_RANGES, lambda p: False, "Also wrong")[0] == neutral)
for name, reply in (("no reply", None), ("rate limit", "RATE_LIMITED"), ("garbage", "not json"),
                    ("no boolean", '{"match": "yes"}')):
    test(f"fails closed on {name}", run(GOOD_HINT, OK_RANGES, lambda p: reply, GOOD_HINT)[0] == neutral)

print("\n4. Wiring")
history = gen.load_history(exclude_date="2026-12-23")
prompt = gen.build_scramble_prompt(history, "2026-12-23")
fresh = gen.scramble_fresh_candidates(history, "2026-12-23")
test("prompt ties the hint to the exact verse", 'EXACT verse in "verseRef"' in prompt)
test("every offered verse comes with its text", fresh and all(f"- {r}: {TEXTS[r]}" in prompt for r in fresh))
errors, _, _ = gen.validate_scramble({"verseRef": "21:9", "reference": "Surah Al-Anbiya (21:107)", "hint": "x"}, history)
test("a label naming another verse is rejected", any("21:107" in e for e in errors), str(errors))

reply = {"verseRef": "21:9", "reference": "Surah Al-Anbiya (21:9)", "segments": RANGES_21_9,
         "translations": ["a", "b", "c", "d"], "hint": BAD_HINT}
words = TEXTS["21:9"].split()


def model(prompt, model_config, system_msg=None):
    if "Write a one-sentence" in prompt:
        return json.dumps({"hint": GOOD_HINT})
    if "Is the hint an accurate" in prompt:
        return json.dumps({"match": honest(prompt)})
    return json.dumps(reply)


real_call, real_fetch, real_check = gen.call_model, gen.fetch_verse_text, gen.scramble_freshness_violation
gen.call_model = model
gen.fetch_verse_text = lambda ref: {"arabic": TEXTS[ref], "english": "Then We fulfilled for them the promise",
                                    "wbw": [{"arabic": w, "english": "x"} for w in words]}
gen.scramble_freshness_violation = lambda *a: None
history["all_verses"] = set()
history["scramble"] = {"references": set(), "surahs": set(), "verses": set()}
try:
    with contextlib.redirect_stdout(io.StringIO()):
        out = gen.generate_game("scramble", history, "2026-12-23")
finally:
    gen.call_model, gen.fetch_verse_text, gen.scramble_freshness_violation = real_call, real_fetch, real_check
test("replaying the 23 Dec reply publishes 21:9 with a hint about 21:9",
     out and out["verseRef"] == "21:9" and out["hint"] == GOOD_HINT, str(out))

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
