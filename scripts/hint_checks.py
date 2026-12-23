"""Tarteeb (Scramble) hint checks: is the hint about THIS verse?

On 23 Dec 2026 the puzzle was 21:9 but the hint described 21:107. The
model writes the hint from memory while the code fetches the verse from
the Qur'an API, and nothing compared the two.

  wrong_verse_evidence()  deterministic. The model also says how it split
                          the verse; if that split does not fit the cited
                          verse, it had another verse in mind and its hint
                          cannot be trusted.
  judge_prompt() / read_verdict()    a model reads hint + real verse text.
  rewrite_prompt() / read_hint()     a new hint from the real verse text.
  neutral_hint()          states only the reference, so it is never wrong.

Pure functions: the caller supplies the corpus text and calls the model.
"""
import re

_RANGE = re.compile(r"\s*words?\s*(\d+)(?:\s*(?:-|–|to)\s*(\d+))?\s*", re.I)
_MIN_SHARED = 0.5     # share of the model's Arabic words found in the verse
MAX_HINT_CHARS = 220


def _word_keys(text):
    """Arabic words reduced to consonants, so spelling variants agree."""
    text = re.sub(r"[^\u0621-\u064A\s]", "", text or "")
    words = (re.sub(r"[اأإآءؤئويىـ]", "", w).replace("ة", "ه") for w in text.split())
    return {w for w in words if len(w) > 1}


def wrong_verse_evidence(segments, verse_text):
    """Reason to believe the model split a different verse, else None.

    Two answer styles are allowed by the prompt: Arabic segments (compare
    the words) and "words a-b" ranges (compare the last word number with
    the verse length). Anything else is no evidence either way.
    """
    segments = [str(s) for s in (segments or [])]
    if not segments or not verse_text:
        return None
    ranges = [_RANGE.fullmatch(s) for s in segments]
    if all(ranges):
        last = max(int(m.group(2) or m.group(1)) for m in ranges)
        actual = len(verse_text.split())
        if last != actual:
            return f"the model split a verse of {last} words, but this verse has {actual}"
        return None
    said = _word_keys(" ".join(segments))
    if not said:
        return None
    shared = len(said & _word_keys(verse_text)) / len(said)
    if shared < _MIN_SHARED:
        return f"only {shared:.0%} of the model's Arabic words are in this verse"
    return None


def judge_prompt(hint, ref, arabic, english):
    return (
        f"Quran {ref}\nArabic: {arabic}\nTranslation: {english or '(unavailable)'}\n\n"
        f'Hint shown to the player: "{hint}"\n\n'
        "Is the hint an accurate description of THIS verse? Judge it against the text "
        "above, not against the surah or other famous verses.\n"
        "Answer false if the hint's main point, or any promise, event, person or quality "
        "it names, belongs to a different verse, even one in the same surah.\n"
        "Answer true if the hint fairly describes the verse. Naming the speaker or the "
        "people addressed from the immediate context is fine, and so is general wording.\n"
        'Reply JSON only: {"match": true or false, "why": "<12 words max>"}'
    )


def read_verdict(parsed):
    """True / False, or None when the reply is not a clear verdict."""
    match = parsed.get("match") if isinstance(parsed, dict) else None
    return match if isinstance(match, bool) else None


def rewrite_prompt(ref, arabic, english):
    return (
        f"Quran {ref}\nArabic: {arabic}\nTranslation: {english or '(unavailable)'}\n\n"
        "Write a one-sentence English hint (20 words at most) for a game where players put "
        "the parts of this verse in order. Describe the theme of THIS verse only, using "
        "only what the text above says. Do not mention any other verse, and do not "
        "translate the verse part by part.\n"
        'Reply JSON only: {"hint": "..."}'
    )


def read_hint(parsed):
    hint = parsed.get("hint") if isinstance(parsed, dict) else None
    if not isinstance(hint, str):
        return None
    hint = " ".join(hint.split())
    # The page inserts the hint as HTML, so refuse markup.
    if not hint or len(hint) > MAX_HINT_CHARS or re.search(r"[<>]", hint):
        return None
    return hint


def neutral_hint(ref):
    surah, ayah = ref.split(":")
    return f"This is verse {ayah} of surah {surah}. Let the meaning of each part guide you."
