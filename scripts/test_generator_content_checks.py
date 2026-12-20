#!/usr/bin/env python3
"""
Regression tests for the generator content checks.

  #298        a deduction clue must not name the answer
  #234        "named in Surah X" must be true of the Qur'an text
  #299, #260  a Connections item must fit its theme as shown to the player

Offline: no API keys, no network. Model calls are stubbed, so for #299
these tests cover what the grader is asked and what happens with its
answer, not the judgement of a live model.
"""
import contextlib
import copy
import io
import json
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import deduction_checks as dc
import generate_daily_puzzle as gen

PASS = 0
FAIL = 0
MODEL = {"id": "test", "api": "test", "label": "Test Model"}


def test(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {detail}")


def archived(day, game):
    with open(os.path.join(gen.HISTORY_DIR, f"{day}.json"), encoding="utf-8") as fh:
        return json.load(fh)[game]


def fresh_history():
    return {
        "deduction": {"titles": set(), "characters": set(), "verseRefs": set(), "surahs": set()},
        "all_verses": set(),
    }


def violations(puzzle):
    errors, rejected, _warnings = gen.validate_deduction(copy.deepcopy(puzzle), fresh_history())
    return errors + rejected


def leaks(clue, answer):
    return bool(dc.answer_leaks([clue], answer))


def claim(text, answer):
    _, verses = gen._load_verse_corpus()
    return dc.surah_claim_issues(text, answer, verses, gen._SURAH_NAMES)


HAMAN_BAD = "I am Haman, the one commanded to build a tower so Pharaoh could climb to the heavens."
HAMAN_GOOD = "Pharaoh commanded me to bake clay and build a tower so that he might look at the God of Musa."
UZAIR_BAD = "I am Uzair, named in Surah Az-Zukhruf as the one whose complaint Allah heard."

print("\n#298: clues that name the answer")
haman = archived("2026-12-20", "deduction")
haman["clues"][5] = HAMAN_BAD
found = violations(haman)
test("Haman clue 6 rejected, clues 1-5 not flagged",
     len(found) == 1 and found[0].startswith("Clue 6 names the answer"), str(found))
good_haman = copy.deepcopy(haman)
good_haman["clues"][5] = HAMAN_GOOD
test("Haman puzzle with a nameless clue 6 accepted", violations(good_haman) == [],
     str(violations(good_haman)))

for clue, answer in [
    ("We were the people of 'Ad, the builders of Iram.", "People of 'Ad"),
    ("Hud was sent to us, the tribe of \u02bfAd.", "The People of \u2019Ad"),
    ("I am Moses.", "Prophet Musa"),
    ("They called me Fir\u2019awn.", "Pharaoh"),
    ("I am Job, who was patient.", "Prophet Ayyub"),
    ("I am Zayd, the adopted son.", "Zayd ibn Harithah"),
    ("I am known as Dhul Kifl.", "Prophet Dhul-Kifl"),
    ("We are the Companions of the Trench.", "People of the Ditch"),
    ("I was Pharaoh's wife.", "The wife of Pharaoh"),
    ("I was the wife of Lut.", "Wife of Prophet Lut"),
    ("I am Bilqis.", "Bilqis \u2013 The Queen of Sheba"),
    ("I am Salih.", "Prophet Salih of the people of Thamud"),
]:
    test(f"rejected for {answer}: {clue}", leaks(clue, answer), str(dc.answer_names(answer)))

for clue, answer in [
    ("I had a lot to lose and an ad hoc plan.", "Prophet Lut"),
    ("We had a lot of wealth and placed no ad on it.", "People of 'Ad"),
    ("It was my job to be patient.", "Prophet Ayyub"),
    ("My husband Pharaoh claimed to be a god.", "The wife of Pharaoh"),
    ("Pharaoh summoned us to face Musa.", "Pharaoh's magicians"),
    ("Our prophet Lut warned us.", "People of Lut"),
    ("We slept in a cave for many years.", "People of the Cave"),
    ("My king was a righteous servant of Allah.", "Al-Khidr (the righteous servant)"),
    ("Iblis refused to bow to my father.", "Habil (Abel), son of Adam"),
]:
    test(f"accepted for {answer}: {clue}", not leaks(clue, answer), str(dc.answer_names(answer)))

# The rejection has to reach the model on the next attempt.
prompts = []
replies = [json.dumps(haman), json.dumps(good_haman)]


def fake_model(prompt, _config):
    prompts.append(prompt)
    return replies[len(prompts) - 1]


empty = {"titles": set(), "characters": set(), "verseRefs": set(), "surahs": set()}
with patch.object(gen, "call_model", side_effect=fake_model), \
        patch.object(gen, "enrich_deduction_with_verses", side_effect=lambda p: p), \
        contextlib.redirect_stdout(io.StringIO()):
    result = gen.generate_game("deduction", {"deduction": empty, "all_verses": set()}, "2026-12-21")
test("retry loop: rejected once, then the fixed puzzle is accepted",
     len(prompts) == 2 and result and result["clues"][5] == HAMAN_GOOD)
test("retry prompt carries the violation and lets the character stay",
     len(prompts) == 2 and "Clue 6 names the answer" in prompts[1]
     and "may keep the same character" in prompts[1])
test("prompt states the no-name rule", "NO clue may name the character" in prompts[0])
test("prompt states the Quran-only rule", "Use ONLY facts stated in the Quran itself" in prompts[0])

print("\n#234: false surah claims")
# The archive no longer holds the Uzair puzzle, so rebuild what matters here.
UZAIR_GOOD = ("I am named only once in the Qur'an, in Surah At-Tawbah 9:30, where Allah "
              "rejects the claim of those who called me His son.")
uzair = archived("2026-10-25", "deduction")
test("replacement archive puzzle passes both checks", violations(uzair) == [], str(violations(uzair)))
uzair["categories"]["identity"].update(
    options=["Uzair", "Prophet Idris", "Luqman", "Talut", "Haman"], answer="Uzair")
uzair["clues"][5] = UZAIR_GOOD
test("corrected Uzair clue passes both checks", violations(uzair) == [], str(violations(uzair)))
uzair["clues"][5] = UZAIR_BAD
found = violations(uzair)
test("original Uzair clue rejected for the surah claim",
     any("false Quran claim" in v and "(43)" in v for v in found), str(found))
uzair["clues"][5] = UZAIR_GOOD
uzair["intro"] = "One voice, mentioned in Surah Az-Zukhruf, rises from a troubled people."
test("the same false claim in the intro rejected",
     any(v.startswith("Intro makes a false Quran claim") for v in violations(uzair)))

for text, answer in [
    ("I am named in Surah At-Tawbah.", "Uzair"),
    ("I am mentioned in Surah Al-Anbiya with Idris.", "Prophet Dhul-Kifl"),
    ("My name appears in Surah Maryam.", "Prophet Yahya (John)"),
    ("I am the adopted son named in Surah Al-Ahzb.", "Zayd ibn Harithah"),
    ("I am named in Surah 40.", "Haman"),
    ("We are mentioned in Surahs Al-Furqan and Qaf.", "The Companions of Ar-Rass"),
    ("I am mentioned in Surah Al-An'am and Surah As-Saffat.", "Prophet Ilyas"),
    ("I am not named in Surah Al-Fil.", "Prophet Musa"),
    ("My son is named in Surah Maryam.", "Prophet Idris"),
    ("I was given a son named Yahya, as told in Surah Maryam.", "Prophet Hud"),
    ("My story is told in Surah At-Tahrim.", "The Wife of Prophet Lut"),
]:
    problems, _ = claim(text, answer)
    test(f"accepted for {answer}: {text}", problems == [], str(problems))

for text, answer in [
    ("I am named in Surah Yusuf.", "Uzair"),
    ("My name appears in Surah Al-Mulk.", "Prophet Yahya (John)"),  # only the verb
    ("I am mentioned in Surah Al-Baqarah.", "Prophet Hud"),         # only "Jews"
    ("I am mentioned in Surah At-Tahrim.", "Prophet Salih"),        # only "righteous"
    ("Surah Al-Kahf names me.", "Prophet Ayyub"),
    ("I am named in Surah Maryam and Surah Al-Fil.", "Prophet Idris"),
    ("I am named in Surah An-Naml.", "Bilqis, Queen of Sheba"),     # tradition only
    ("I am named in Surah Nonsuch.", "Prophet Musa"),
]:
    problems, _ = claim(text, answer)
    test(f"rejected for {answer}: {text}", len(problems) == 1, str(problems))

print("\n#299 and #260: items judged as the player sees them")


def check(cat, reply=None):
    """Run the final check; returns (ok, violations, grader prompts)."""
    sent = []

    def fake(prompt, _config, system_msg=None):
        sent.append(prompt)
        return json.dumps(reply)

    with patch.object(gen, "call_model", side_effect=fake):
        ok, found_ = gen.post_enrich_theme_check(cat, MODEL)
    return ok, found_, sent


metals = next(c for c in archived("2026-12-20", "connections")["categories"]
              if c["nameEn"].startswith("Metals"))
# Pin the published fault, so correcting the archive cannot break the test.
metals["items"][2].update(
    ar="نُحَاسٌ", en="and smoke", ref="55:35",
    verseEn="There will be sent upon you a flame of fire and smoke, and you will not defend yourselves.")
ok, found, sent = check(metals, {"bad": [3], "why": "smoke is not a metal"})
test("smoke in the metals category rejected, naming the item",
     not ok and "Item 3" in found[0] and "smoke" in found[0], str(found))
test("grader sees the gloss and the verse of every item",
     len(sent) == 1 and all(i["en"] in sent[0] and i["verseEn"] in sent[0] for i in metals["items"]))
test("grader is told to judge the meaning shown, and to ignore particles",
     "Judge each item by those" in sent[0] and "Ignore extra words" in sent[0])

copper = copy.deepcopy(metals)
copper["items"][2].update(ar="قِطْرًا", en="molten copper", ref="18:96",
                          verse=metals["items"][1]["verse"], verseEn=metals["items"][1]["verseEn"])
ok, found, sent = check(copper, {"bad": [], "why": ""})
test("copper glossed as copper accepted", ok and len(sent) == 1, str(found))

body = next(c for c in archived("2026-11-01", "connections")["categories"]
            if c["nameEn"].startswith("Body parts"))
body["items"][3].update(
    ar="أَيْدِينَا", en="(our hands)", ref="19:64",
    verse="لَهُۥ مَا بَيْنَ أَيْدِينَا وَمَا خَلْفَنَا وَمَا بَيْنَ ذَٰلِكَ")
ok, found, sent = check(body, {"bad": [], "why": ""})
test("19:64 'bayna aydina' rejected as a body part without a model call",
     not ok and "19:64" in found[0] and not sent, str(found))

verses = {}
with open(gen.QURAN_TEXT_PATH, encoding="utf-8") as fh:
    for line in fh:
        surah, ayah, text = line.rstrip("\n").split("|", 2)
        verses[f"{surah}:{ayah}"] = text


def idiom(word, ref, theme="Body parts mentioned in the Qur'an"):
    item = {"ar": word, "en": "x", "ref": ref, "verse": verses[ref]}
    return bool(gen.body_idiom_violations({"nameEn": theme, "items": [item]}))


test("idiom: 2:255 'bayna aydihim'", idiom("أَيْدِيهِمْ", "2:255"))
test("idiom: 2:97 'bayna yadayhi'", idiom("يَدَيْهِ", "2:97"))
test("idiom: 4:3 'malakat aymanukum'", idiom("أَيْمَانُكُمْ", "4:3"))
test("idiom: 7:149 'suqita fi aydihim'", idiom("أَيْدِيهِمْ", "7:149"))
test("literal: 5:6 washing the hands", not idiom("وَأَيْدِيَكُمْ", "5:6"))
test("literal: 36:65 hands will speak", not idiom("أَيْدِيهِمْ", "36:65"))
test("literal: 60:12 hands and feet", not idiom("أَيْدِيهِنَّ", "60:12"))
test("other words in an idiom verse are untouched", not idiom("ٱلسَّمَـٰوَٰتِ", "2:255"))
test("a theme about idioms is allowed",
     not idiom("أَيْدِيهِمْ", "2:255", "Body-part idioms in the Qur'an"))
test("a theme unrelated to the body is untouched",
     not idiom("أَيْدِيهِمْ", "2:255", "Words for what lies ahead"))

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
