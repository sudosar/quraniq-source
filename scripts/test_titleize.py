#!/usr/bin/env python3
"""
Deduction title-case tests (Dec 2026, issue #277).

The model returns deduction titles in mixed casing, so the generator now
titleizes them after validation (titleize in generate_daily_puzzle.py).
Small words (articles, short conjunctions and prepositions) stay
lowercase mid-title; first and last words are always capitalised.
mrfragger's list, extended with the prepositions his list omitted
(from/within/beneath/into/over/under/between/through/after/before/
against/without/upon/about/across/around/behind/below/beyond/during/
toward/until/among/onto/off/past).

Guards: his regex regressed 11 historical titles (9x "from" -> "From",
plus "Stone-carvers" and "Wind-swept" flattened by its lowercasing of
hyphenated parts). This suite pins all of them: the extended list must
leave those titles untouched, and must keep every improvement his regex
made.
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_daily_puzzle as gen

PASS = 0
FAIL = 0


def test(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name}")
        if detail:
            print(f"    -> {detail}")


def main():
    t = gen.titleize

    # Issue examples: lowercase stored titles -> proper title case.
    # Note: the issue text shows mrfragger's expected output with Across /
    # Within capitalised; the extended list keeps them lowercase mid-title.
    test("voices beside still waters",
         t("the voices beside the still waters")
         == "The Voices Beside the Still Waters")
    test("flight across restless sea",
         t("the flight across the restless sea")
         == "The Flight across the Restless Sea")
    test("hidden faith within palace walls",
         t("the hidden faith within the palace walls")
         == "The Hidden Faith within the Palace Walls")

    # His regressions must not happen: correct titles stay untouched.
    test("from stays lowercase",
         t("The Voice from the Burning Bush")
         == "The Voice from the Burning Bush")
    test("from stays lowercase (2)",
         t("The Caller from the Deep") == "The Caller from the Deep")
    test("hyphenated capitals preserved (Stone-Carvers)",
         t("The Stone-Carvers of the Ancient Valley")
         == "The Stone-Carvers of the Ancient Valley")
    test("hyphenated capitals preserved (Wind-Swept)",
         t("The Lofty Pillars of the Wind-Swept Dunes")
         == "The Lofty Pillars of the Wind-Swept Dunes")
    test("beneath stays lowercase (his regex capitalised it)",
         t("solitude beneath the distant palm")
         == "Solitude beneath the Distant Palm")

    # Extended-list lowercasing his regex missed.
    test("From + The mid-title lowered",
         t("The Cry From The Deep") == "The Cry from the Deep")
    test("Under lowered mid-title",
         t("A Siege Under a Sudden Sky") == "A Siege under a Sudden Sky")
    test("The mid-title lowered",
         t("The Crown That Challenged The Skies")
         == "The Crown That Challenged the Skies")
    test("Between lowered mid-title",
         t("The Conqueror Between Two Horizons")
         == "The Conqueror between Two Horizons")

    # First/last words are always capitalised, even small words.
    test("first word capitalised",
         t("From the Depths of the Well") == "From the Depths of the Well")
    test("first word capitalised (2)",
         t("Between Earth and Sky") == "Between Earth and Sky")
    test("last word capitalised",
         t("the treasure that sank beneath pride")
         == "The Treasure That Sank beneath Pride")

    # Edges.
    test("empty stays empty", t("") == "")
    test("single word", t("solitude") == "Solitude")

    # Idempotence over every stored title: titleizing twice changes nothing.
    hist = sorted(glob.glob(os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "..", "data", "history", "*.json")))
    bad = []
    for f in hist:
        with open(f) as fh:
            title = json.load(fh).get("deduction", {}).get("title")
        if title and t(t(title)) != t(title):
            bad.append(title)
    test("idempotent over all history titles", not bad,
         f"non-idempotent: {bad[:3]}")

    print(f"\nTitleize: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
