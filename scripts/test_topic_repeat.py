#!/usr/bin/env python3
"""Connections must not repeat a recent topic under a reworded title.

24 Dec 2026 ran "Terms for the Hellfire in the Qur'an" one day after "Names
and descriptions of Hellfire in the Qur'an", sharing three of four words.
Titles are inlined so the test does not depend on the live archive.
"""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_daily_puzzle as gen


def cat(name_en, *items):
    return {"name": "x", "nameEn": name_en,
            "items": [{"ar": a, "en": e, "ref": r} for a, e, r in items]}


DEC23 = cat("Names and descriptions of Hellfire in the Qur'an",
            ("جَهَنَّمَ", "(in) Hell", "4:115"), ("سَقَرَ", "(into) Hell", "74:26"),
            ("ٱلسَّعِيرِ", "the Blazing Fire", "42:7"), ("ٱلنَّارِ", "(of) the Fire", "3:116"))
DEC24 = cat("Terms for the Hellfire in the Qur'an",
            ("ٱلنَّارِ", "the Fire", "3:24"), ("جَهَنَّمُ", "(is) Hell", "4:121"),
            ("ٱلْجَحِيمِ", "(in) the Hellfire", "37:163"), ("سَقَرَ", "(of) Hell", "54:48"))
BIRDS = cat("Birds mentioned in the Qur'an",
            ("ٱلْهُدْهُدَ", "the hoopoe", "27:20"), ("غُرَابًا", "a crow", "5:31"),
            ("أَبَابِيلَ", "in flocks", "105:3"), ("ٱلسَّلْوَىٰ", "the quails", "2:57"))


def load(days):
    """load_history() over a temporary archive of {days_ago: [category]}."""
    with tempfile.TemporaryDirectory() as d:
        for ago, cats in days.items():
            day = (datetime.utcnow() - timedelta(days=ago)).strftime("%Y-%m-%d")
            with open(os.path.join(d, f"{day}.json"), "w") as f:
                json.dump({"connections": {"categories": cats}}, f)
        with mock.patch.object(gen, "HISTORY_DIR", d):
            return gen.load_history()


def reuse(c, history, **kw):
    _, violations, _ = gen.validate_single_category(dict(c), 0, history, [], **kw)
    return [v for v in violations if "reused (cooldown: same topic" in v]


class TopicRepeat(unittest.TestCase):
    def test_reported_hellfire_repeat_is_rejected(self):
        found = reuse(DEC24, load({1: [DEC23]}))
        self.assertEqual(len(found), 1)
        # The retry loop carries the rejected theme forward from this text.
        self.assertEqual(gen._extract_reused_theme(found[0]),
                         "terms for the hellfire in the qur'an")

    def test_same_topic_with_no_shared_words(self):
        other = cat("Hellfire names", ("لَظَىٰ", "Blaze", "70:15"), ("ٱلْحُطَمَةُ", "Crusher", "104:5"),
                    ("هَاوِيَةٌ", "Pit", "101:9"), ("ٱلْحَرِيقِ", "Burning", "8:50"))
        prior = dict(DEC24)
        self.assertTrue(reuse(other, load({3: [prior]})))

    def test_one_shared_word_is_allowed(self):
        c = cat("The four elements", ("نَارًا", "fire", "4:56"), ("مَآءً", "water", "2:22"),
                ("تُرَابٍ", "dust", "3:59"), ("رِيحٍ", "wind", "3:117"))
        self.assertFalse(reuse(c, load({1: [DEC23]})))

    def test_unrelated_topic_is_allowed(self):
        self.assertFalse(reuse(BIRDS, load({1: [DEC23, DEC24]})))

    def test_window(self):
        self.assertTrue(reuse(DEC24, load({28: [DEC23]})))
        self.assertFalse(reuse(DEC24, load({32: [DEC23]})))

    def test_relaxed_window_still_blocks_the_reported_repeat(self):
        week = gen.RELAXED_TOPIC_COOLING_DAYS
        self.assertTrue(reuse(DEC24, load({1: [DEC23]}), topic_days=week))
        self.assertFalse(reuse(DEC24, load({12: [DEC23]}), topic_days=week))

    def test_arabic_forms_compare_equal(self):
        for form in ("نَارٌ", "نَارًا", "ٱلنَّارِ", "النَّارُ", "بِٱلنَّارِ", "لِلنَّارِ"):
            self.assertEqual(gen._topic_word(form), "نار", form)
        self.assertEqual(gen._topic_word("مُوسَىٰ"), gen._topic_word("موسى"))

    def test_filler_only_title_never_matches(self):
        self.assertFalse(gen._topic_key("Words mentioned in the Qur'an"))

    def test_prompt_lists_yesterdays_theme_despite_the_cap(self):
        old = [cat(f"Aardvark topic {n}") for n in range(40)]
        h = load({1: [DEC23], 10: old})
        prompt = gen.build_single_category_prompt(h, "2026-12-24", 0, [])
        self.assertIn(DEC23["nameEn"].lower(), prompt)


if __name__ == "__main__":
    unittest.main()
