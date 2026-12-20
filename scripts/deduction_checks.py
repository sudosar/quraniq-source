"""Deterministic text checks for the Deduction ("Who Am I?") game.

Two checks, both pure functions (the caller supplies the Qur'an corpus):

  answer_leaks()        issue #298: a clue that names the answer.
  surah_claim_issues()  issue #234: "named in Surah X" claims that the
                        Qur'an text does not support.

Names reach us in many spellings (Musa/Moses, Fir'awn/Pharaoh), so both
the answer and the clue are first folded to one canonical spelling.
"""
import re
import unicodedata
from difflib import get_close_matches

# canonical name -> (other English spellings, Arabic regex or None).
# Spellings are written without apostrophes; hyphens count as spaces.
# The regex matches whole words of the folded corpus text (see
# _fold_arabic); None means the Qur'an never gives this name.
_FIGURES = {
    "adam": ("", "ادم"),
    "idris": ("enoch", "ادريس"),
    "nuh": ("noah", "نوحا?"),
    "hud": ("", "هود|هودا(?! او نصار)"),  # not the "Jews" of 2:111 etc.
    # "salih" is also the everyday adjective "righteous"
    "salih": ("saleh", "ياصالح|(?:اخاهم|اخوهم|قوم|ان) صالحا?|صالحا والذين"),
    "ibrahim": ("abraham", "ابراهي?م"),
    "lut": ("Lot", "لوطا?"),
    "ismail": ("ismaeel ishmael", "اسماعيل"),
    "ishaq": ("isaac", "اسحاق"),
    "yaqub": ("yaqoub yaqoob jacob", "يعقوب"),
    "yusuf": ("yousuf joseph", "يوسف"),
    "shuaib": ("shuayb", "شعيبا?"),
    "ayyub": ("ayub ayoub Job", "ايوب"),
    "dhul kifl": ("dhu al kifl|zul kifl", "الكفل"),
    "musa": ("moses", "موسيا?"),
    "harun": ("haroon aaron", "هارون"),
    "dawud": ("dawood daud david", "داوود"),
    "sulayman": ("sulaiman sulaymaan suleiman solomon", "سليمان"),
    "ilyas": ("elijah elias", "الياس|ال ياسين"),
    "alyasa": ("al yasa|elisha", "اليسع"),
    "yunus": ("yunas jonah", "يونس|النون|صاحب الحوت"),
    "zakariyya": ("zakariya zakaria zakariyah zechariah", "زكريا"),
    "yahya": ("John", "(?<!ولا )يحييا(?! من)"),  # not the verb "he lives"
    "isa": ("eesa jesus", "عيسيا?|المسيح"),
    "muhammad": ("mohammed", "محمد|احمد"),
    "uzair": ("uzayr ezra", "عزير"),
    "maryam": ("mariam mary", "مريم"),
    "luqman": ("", "لقمان"),
    "dhul qarnayn": ("dhu al qarnayn|zul qarnain|dhul qarnain", "القرنين"),
    "talut": ("saul", "طالوت"),
    "jalut": ("goliath", "جالوت"),
    "qarun": ("korah", "قارون"),
    "haman": ("", "هامان"),
    "firawn": ("firaun firaoun pharaoh", "فرعون"),
    "samiri": ("", "سا?امري|سامري"),
    "azar": ("", "ازر"),
    "zayd": ("zaid", "زيد"),
    "abu lahab": ("", "ابي لهب"),
    "iblis": ("satan shaytan", "ابليس|شيطان"),
    "jibril": ("jibreel gabriel", "جبريل|الروح الامين|روح القدس"),
    "malik": ("", "يامالك"),
    "aad": ("Ad", "(?<!ولا )(?<!ومن )عادا?(?! كالعرجون)"),  # not the verb/adjective
    "thamud": ("thamood", "ثمودا?"),
    "saba": ("sheba", "سبا(?! نكالا)"),  # not "kasaba" in 5:38
    "madyan": ("midian", "مدين"),
    "zabaniyah": ("zabaniya", "الزبانيه"),
    "hawariyyun": ("hawwariyyun", "الحواري(?:ون|ين)"),
    "hudhud": ("hoopoe", "الهدهد"),
    "people of cave": ("", "الكهف"),
    "people of elephant": ("", "الفيل"),
    "people of ditch": ("", "الاخدود"),
    "people of sabbath": ("", "السبت"),
    "people of rass": ("people of ar rass", "الرس"),
    "people of wood": ("people of al aykah", "الايكه|ليكه"),
    # Known by these names from tradition only.
    "habil": ("abel", None),
    "qabil": ("cain", None),
    "namrud": ("nimrod namrood", None),
    "bilqis": ("bilquis balqis", None),
    "asiya": ("asiyah aasiya", None),
    "khidr": ("khadir", None),
}

_APOSTROPHES = re.compile("[\u2018\u2019\u02bb\u02bc\u02be\u02bf`\u00b4]")


def _build_spellings():
    """[(compiled pattern, canonical)] longest first."""
    pairs = []
    for canon, (others, _ar) in _FIGURES.items():
        # "|" separates multi-word spellings; otherwise split on spaces.
        words = others.split("|") if "|" in others or canon.startswith("people of") else others.split()
        pairs += [(w, canon) for w in words if w]
    pairs.sort(key=lambda p: -len(p[0]))
    # Capitalised entries are everyday English words ("job", "a lot",
    # "ad"), so those are matched case-sensitively.
    return [(re.compile(rf"\b{w}\b", 0 if w[0].isupper() else re.I), c) for w, c in pairs]


_GROUP_NOUNS = re.compile(r"\b(?:companions|owners|fellows|sleepers|folk|ashab) of\b")


def fold_english(text):
    """Fold spelling variants, case, articles and possessives."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = _APOSTROPHES.sub("'", text)
    text = re.sub(r"'s\b", "", text).replace("'", "")
    # Commas and full stops stay as separators so names never join up.
    text = re.sub(r"[-\u2010-\u2015_]", " ", text)
    text = re.sub(r"[^\w\s]", " . ", text)
    text = re.sub(r"\bthe\b", " ", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip()
    for pattern, canon in _SPELLINGS:
        text = pattern.sub(canon, text)
    text = _GROUP_NOUNS.sub("people of", text.lower())
    return re.sub(r"\btrench\b", "ditch", text)


_SPELLINGS = _build_spellings()
_TITLES = re.compile(r"^(?:(?:prophet|messenger|king|queen|angel|imam|hazrat|sayyiduna)\s+(?!(?:of|who)\b))+")
_DESCRIPTIVE = re.compile(r"\b(?:of|from|who|whom|that|with|in|and|for)\b")
_KINSHIP = re.compile(r"\b(?:ibn|bin|bint)\b")
# Groups whose own name follows "People of". For "People of Lut" the name
# is the prophet's, who may appear in a clue, so only the phrase counts.
_TRIBES = {"aad", "thamud", "saba", "madyan", "rass"}
_NOT_NAMES = {"ya sin"}  # "(Ya-Sin)" in an answer is the surah, not the figure


def _drop_prophet(text):
    """So that "wife of Prophet Lut" and "wife of Lut" compare equal."""
    return re.sub(r"\bprophet ", "", text)


def answer_names(answer):
    """Canonical names/phrases that would give the identity answer away."""
    names = []

    def add(name):
        name = _drop_prophet(name.strip())
        if len(name) > 1 and name not in names:
            names.append(name)

    raw = str(answer or "")
    segments = re.split(r"[(),;:]|\s[-\u2013\u2014]\s", raw)
    segments = [s.strip() for s in segments if s.strip()]
    for pos, segment in enumerate(segments):
        # "Pharaoh's magicians" -> "magicians of Pharaoh"
        segment = re.sub(r"^(?:[Tt]he\s+)?([\w'\u2019-]+)['\u2019]s\s+(.+)$", r"\2 of \1", segment)
        folded = fold_english(segment)
        # A side note such as "(the righteous servant)" is not a name.
        if pos and re.match(r"(?i)the\s", segment) and len(folded.split()) < 3 \
                and folded not in _FIGURES:
            continue
        # Nor is "son of Adam", or the surah a story comes from.
        if pos and (folded.startswith("son of ") or folded in _NOT_NAMES):
            continue
        name = re.sub(r"^an?\s+", "", folded)
        titled = _TITLES.match(name)
        name = _TITLES.sub("", name)
        if titled:
            # "Prophet Salih of the people of Thamud" -> "salih"
            name = _DESCRIPTIVE.split(name)[0].strip()
        if _DESCRIPTIVE.search(name):
            add(name)
            head, _, tail = name.partition(" of ")
            if tail:
                add(f"{tail} {head}")  # "wife of X" == "X's wife"
            if head == "people" and tail in _TRIBES:
                add(tail)
            continue
        parts = [p.strip() for p in _KINSHIP.split(name)]
        if len(parts) > 1:
            add(name)
            add(re.sub(r"^al ", "", parts[0]))
            continue
        name = re.sub(r"^(?:al|as|ar|an) ", "", name)
        # "Luqman the Wise": a known figure plus an epithet.
        known = [c for c in _FIGURES if name == c or name.startswith(c + " ")]
        add(known[0] if known else name)
    return names


def answer_leaks(clues, answer):
    """[(1-based clue number, leaked name)] for clues naming the answer."""
    names = answer_names(answer)
    leaks = []
    for number, clue in enumerate(clues or [], 1):
        text = _drop_prophet(fold_english(clue))
        for name in names:
            if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text):
                leaks.append((number, name))
                break
    return leaks


# ── "named in Surah X" claims ───────────────────────────────────────

def _fold_arabic(normalized):
    """Fold the two letters normalize_arabic leaves in variant forms."""
    return normalized.replace("\u0649", "\u064a").replace("\u0621", "")


def name_in_surah(canon, surah, verses):
    """True/False, or None when the Qur'an never gives this name.

    verses: {"surah:ayah": text already passed through normalize_arabic}
    """
    pattern = _FIGURES.get(canon, ("", None))[1]
    if pattern is None:
        return None
    rx = re.compile(rf"(?:^| )(?:[وفبلك]|يا|ال)*(?:{pattern})(?= |$)")
    prefix = f"{surah}:"
    return any(
        rx.search(_fold_arabic(text))
        for ref, text in verses.items() if ref.startswith(prefix)
    )


_ARTICLE = re.compile(r"^(?:al|an|as|ash|at|ath|ar|ad|adh|az)[- ]+")
_EXTRA_SURAHS = {
    "baraah": 9, "bani israil": 17, "mumin": 40, "ha mim sajdah": 41,
    "dahr": 76, "inshirah": 94, "lahab": 111, "imran": 3,
}


def _surah_key(name):
    name = _APOSTROPHES.sub("'", str(name)).lower().replace("'", "").strip()
    return re.sub(r"[\s-]+", "", _ARTICLE.sub("", name))


def resolve_surah(name, surah_names, fuzzy=True):
    """Surah number for a transliterated name or number, else None."""
    if re.fullmatch(r"\d{1,3}", name.strip()):
        number = int(name)
        return number if 1 <= number <= 114 else None
    table = {_surah_key(k): v for k, v in {**surah_names, **_EXTRA_SURAHS}.items()}
    key = _surah_key(name)
    if key in table:
        return table[key]
    close = get_close_matches(key, table, n=1, cutoff=0.8) if fuzzy else []
    return table[close[0]] if close else None


_SURAH_WORD = r"(?:[Ss]urahs?|[Ss]urat|[Ss]ura|[Cc]hapter)"
_WORD = r"(?:'?[A-Z][\w'-]*|\d{1,3}\b)"
_SURAH_LIST = rf"{_SURAH_WORD}\s+(?P<names>{_WORD}(?:\s+{_WORD}){{0,2}}(?:(?:,|,?\s+and)\s+(?:{_SURAH_WORD}\s+)?{_WORD}(?:\s+{_WORD}){{0,2}})*)"
_CLAIMS = (
    # "named in Surah X", "mentioned alongside Idris in Surah X"
    re.compile(rf"\b(?P<verb>[Nn]amed|[Mm]entioned)\b(?P<gap>[^.;!?]{{0,70}}?)\bin\s+(?:the\s+)?{_SURAH_LIST}"),
    # "My name appears in Surah X"
    re.compile(rf"\b(?:[Mm]y|[Oo]ur)\s+(?P<verb>name)\b(?P<gap>[^.;!?]{{0,70}}?)\bin\s+(?:the\s+)?{_SURAH_LIST}"),
    # "Surah X names me"
    re.compile(rf"{_SURAH_LIST}\s+(?P<verb>names|mentions)\s+(?:me|us|my name|our name)\b"),
)
_NEGATION = re.compile(r"\b(?:not|never|nowhere|without|unnamed)\b|n't\b")
# "My son is named in Surah X" is a claim about somebody else.
_OTHER_SUBJECT = re.compile(
    r"\b(?:[Mm]y|[Oo]ur)\s+(?!name\b|story\b|tale\b)\w+\s+(?:is|was|are|were)\s+(?:\w+\s+)?$")


def _surahs_claimed(names, surah_names):
    """[(written name, number or None)] for the list after "Surah"."""
    out = []
    for part in re.split(rf",?\s+and\s+|,\s*", names):
        words = re.sub(rf"^{_SURAH_WORD}\s+", "", part.strip()).split()
        found = None
        # Longest first: "Al Anbiya" before "Al". Exact before fuzzy.
        for fuzzy in (False, True):
            for size in range(len(words), 0, -1):
                candidate = " ".join(words[:size])
                number = resolve_surah(candidate, surah_names, fuzzy=fuzzy)
                if number:
                    found = (candidate, number)
                    break
            if found or out:  # later parts may be ordinary text
                break
        if found:
            out.append(found)
        elif not out:
            out.append((" ".join(words), None))
        else:
            break
    return out


def surah_claim_issues(text, answer, verses, surah_names):
    """Check every "named/mentioned in Surah X" claim the speaker makes.

    Returns (problems, unverified): problems are claims to reject,
    unverified are "mentioned" claims about a figure the Qur'an does not
    name, where no name exists to look up.
    """
    text = _APOSTROPHES.sub("'", str(text or ""))
    figures = [n for n in answer_names(answer) if n in _FIGURES]
    problems, unverified = [], []
    for rx in _CLAIMS:
        for m in rx.finditer(text):
            gap = m.groupdict().get("gap") or ""
            before = text[:m.start()]
            # "a son named Yahya in Surah Maryam" names somebody else.
            if m.group("verb").lower() == "named" and re.match(r"\s+(?!Allah\b)[A-Z\"']", gap):
                continue
            if _NEGATION.search(before[-25:] + gap) or _OTHER_SUBJECT.search(before):
                continue
            by_name = m.group("verb").lower() in ("named", "name", "names") or "by name" in gap
            for written, number in _surahs_claimed(m.group("names"), surah_names):
                if number is None:
                    problems.append(f"'Surah {written}' is not a recognised surah name")
                    continue
                results = [name_in_surah(f, number, verses) for f in figures]
                if any(results):
                    continue
                if False in results or by_name:
                    problems.append(
                        f"it claims to be named or mentioned in Surah {written} ({number}), "
                        f"but that surah does not contain the name")
                else:
                    unverified.append(f"Surah {written} ({number})")
    return problems, unverified
