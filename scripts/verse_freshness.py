"""
Never-featured verse preference (Dec 2026 new-verse drought).

Player levels credit a verse only once a daily puzzle has featured it, so
the share of the Qur'an that has EVER been featured caps every player's
coverage. Until 12 Dec 2026 the cross-game cooldown set (`all_verses`)
happened to hold every Connections ref ever used, so it doubled as a
"never repeat a featured verse" rule. #294 correctly scoped that set to the
60-day Connections cooldown, and from that day almost every Connections
ref was a repeat. New verses per day fell from ~18 to ~2.

This module keeps the two ideas apart:

  * cooldown (load_history's sets): a HARD rule about recent repeats.
    Unchanged here.
  * freshness (this module): a SOFT preference for verses no puzzle has
    ever featured, then for the ones featured longest ago. It never
    rejects a puzzle by itself; when a game's constraints leave no fresh
    verse, generation falls back to featured verses exactly as before.

`featured` is a dict {ref: last_featured_date "YYYY-MM-DD"}. It is built
from every history file (all dates, regardless of cooldown windows) plus
an archive of days whose history files were deleted by the 365-day
cleanup, so "ever featured" survives that cleanup.
"""
import json
import os
import re

# Lives inside the history dir, so a test that points HISTORY_DIR at a temp
# dir also gets a temp archive. load_history skips it: its name is not a
# date.
FEATURED_ARCHIVE_NAME = "featured-archive.json"

_REF_RE = re.compile(r"(\d{1,3}):(\d{1,3})")


def _norm_ref(text):
    m = _REF_RE.search(str(text or ""))
    if not m:
        return None
    s, a = int(m.group(1)), int(m.group(2))
    if not 1 <= s <= 114 or a < 1:
        return None
    return f"{s}:{a}"


def featured_refs_in_day(data):
    """Verse refs a history day featured, the way players are credited.

    Counts the four verse games: every Connections item, and the verse of
    Harf, Who Am I? and Scramble. Root Hive (fixed lexicon example verses,
    credited only on audio play) and Juz Journey (Ramadan only) are left
    out, matching how the 4,213-verse coverage figure was measured.
    """
    refs = set()
    if not isinstance(data, dict):
        return refs
    conn = data.get("connections") or {}
    for cat in conn.get("categories", []) if isinstance(conn, dict) else []:
        for item in cat.get("items", []) if isinstance(cat, dict) else []:
            r = _norm_ref(item.get("ref")) if isinstance(item, dict) else None
            if r:
                refs.add(r)
    harf = data.get("harf") or data.get("wordle") or {}
    ded = data.get("deduction") or {}
    scr = data.get("scramble") or {}
    for game, fallback in ((harf, "verse"), (ded, "verse"), (scr, "reference")):
        if isinstance(game, dict):
            r = _norm_ref(game.get("verseRef")) or _norm_ref(game.get(fallback))
            if r:
                refs.add(r)
    return refs


def note_featured(featured, refs, date_str):
    """Record refs as featured on date_str, keeping the latest date."""
    for r in refs:
        if featured.get(r, "") < date_str:
            featured[r] = date_str


def load_archive(history_dir):
    path = os.path.join(history_dir, FEATURED_ARCHIVE_NAME)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    verses = data.get("verses") if isinstance(data, dict) else None
    if not isinstance(verses, dict):
        return {}
    return {r: d for r, d in verses.items() if _norm_ref(r) == r and isinstance(d, str)}


def archive_day(history_dir, date_str, data):
    """Fold a day's featured refs into the archive before its file is deleted."""
    refs = featured_refs_in_day(data)
    if not refs:
        return
    archive = load_archive(history_dir)
    note_featured(archive, refs, date_str)
    path = os.path.join(history_dir, FEATURED_ARCHIVE_NAME)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"verses": dict(sorted(archive.items(), key=lambda kv: _ref_key(kv[0])))},
                  f, indent=0)
    os.replace(tmp, path)


def _ref_key(ref):
    s, a = ref.split(":")
    return int(s), int(a)


def is_fresh(ref, featured):
    """True if no puzzle has ever featured ref. False when featured is unknown."""
    return bool(featured) and ref not in featured


def freshness_key(ref, featured):
    """Sort key: never-featured first, then longest-unseen, then the rest."""
    if not featured or ref not in featured:
        return (0, "")
    return (1, featured[ref])
