"""
Harf by Harf — the learning fields shown on the result card.

    translit      "baṣīr"        built from the vowelled word; the model's only if that fails
    meaning       "All-Seeing"   the model's; else the verse's word gloss; else the lexicon's
    root          "بصر"          checked against the corpus lexicon
    wordPosition  11             the word's place in its verse (1 = first), for its recitation

They are extras: a field that cannot be trusted is left out, and the site shows
the ones it has. Nothing here may reject a puzzle.
"""
import re

from root_hive import TRANSLIT, hive_normalize

MARKS = "\u064B\u064C\u064D\u064E\u064F\u0650\u0651\u0652\u0670"
VOWEL = {"\u064E": "a", "\u064F": "u", "\u0650": "i"}
TANWIN = {"\u064B": "an", "\u064C": "un", "\u064D": "in"}
SHADDA, SUKUN, DAGGER = "\u0651", "\u0652", "\u0670"
LONG = {"a": "ā", "i": "ī", "u": "ū"}
HAMZA = "ءأإؤئ"
LATIN = re.compile(r"[A-Za-zāīūĀĪŪḥṣḍṭẓḤṢḌṬẒʾʿ'’‘ -]+")
MAX_MEANING = 60
ARTICLE = re.compile(rf"^[اٱ]\u064E?ل\u0652?(?=[ء-ي][{MARKS}]*[ء-ي])")


def _without_article(display):
    """الْحَقّ -> حَقّ. A hamza (أَلْحَقَ) means the letters are the word's own."""
    return ARTICLE.sub("", display or "", count=1)


def transliterate(display):
    """Vowelled Arabic -> Latin, or None if a vowel is missing (never guess one)."""
    # Quranic small marks add nothing here; ٱ is written as a plain alif
    text = re.sub(r"[\u06D6-\u06ED\u0640]", "", (display or "").strip()).replace("\u0671", "ا")
    if ARTICLE.match(text):
        rest = transliterate(_without_article(text))
        return rest and f"al-{rest}"
    # مَّجِيد: a shadda on the first letter only joins it to the word before
    text = re.sub(rf"^([ء-ي][{MARKS}]*?)\u0651", r"\1", text)
    letters = [(m.group(1), m.group(2)) for m in re.finditer(rf"([ء-ي])([{MARKS}]*)", text)]
    if not letters or "".join(a + b for a, b in letters) != text:
        return None
    out = []
    for i, (ch, marks) in enumerate(letters):
        last = i == len(letters) - 1
        following = "" if last else letters[i + 1][0]
        vowel = next((VOWEL[m] for m in marks if m in VOWEL), "")
        tanwin = next((TANWIN[m] for m in marks if m in TANWIN), "")
        before = out[-1][-1] if out else ""

        if ch == "آ":
            out.append("ʾā" if out else "ā")
            continue
        if ch in "اى" and not vowel:
            if tanwin:  # رَحْمًا written with the tanwin on the alif
                out.append(tanwin)
            elif before == "a":
                out[-1] = out[-1][:-1] + "ā"
            elif not before.endswith(("ā", "ū", "n")):  # already long, ـُوا, or after ـًا
                return None
            continue
        if ch in "وي" and not vowel and not tanwin and SHADDA not in marks:
            if before == {"و": "u", "ي": "i"}[ch]:
                out[-1] = out[-1][:-1] + LONG[before]
                continue
            if before != "a" and not last:
                return None
        if ch == "ة":
            if before not in ("a", "ā"):
                return None
            out.append("h")
            continue

        sound = "" if ch in HAMZA + "ا" and not out else "ʾ" if ch in HAMZA + "ا" else TRANSLIT[ch]
        if SHADDA in marks:
            sound *= 2
        if DAGGER in marks:
            vowel = "ā"
        elif not vowel and not tanwin and SUKUN not in marks and not last:
            if following in "اىة":
                vowel = "a"  # these letters only follow a fatha
            else:
                # Sukun left unwritten: يَوم, and Uthmani جُند
                if ch != "ن" and not (ch in "وي" and before == "a"):
                    return None
        out.append(sound + (vowel or tanwin))
    return "".join(out)


def _alifless(s):
    return s.replace("ا", "")


def find_word_position(word, verse_words, normalize):
    """1-based place of `word` in the verse, or None.

    Strict passes first over the whole verse, so an early lookalike never beats
    the real word. js/utils.js findVerseWord() is the looser runtime fallback.
    """
    target = normalize(word)
    if not target:
        return None
    forms = [normalize(w) for w in verse_words]
    bare = _alifless(target)
    long_enough = len(bare) >= 3
    particles = re.compile(r"^(?:يا|[وف]?(?:[بك]?ال|لل|[بكلس])|[وف])")
    passes = [
        lambda f: f == target,
        lambda f: _alifless(f) == bare and len(bare) >= 2,
        lambda f: particles.sub("", f, count=1) == target,
        lambda f: _alifless(particles.sub("", f, count=1)) == bare and len(bare) >= 2,
        lambda f: long_enough and _alifless(f).startswith(bare),
        lambda f: long_enough and _alifless(particles.sub("", f, count=1)).startswith(bare),
    ]
    for hit in passes:
        for i, form in enumerate(forms):
            if form and hit(form):
                return i + 1
    return None


def clean_meaning(value):
    """A short plain-English gloss, or None."""
    if not isinstance(value, str):
        return None
    text = re.sub(r"\s+", " ", value).strip(" .;,\"'")
    if not text or len(text) > MAX_MEANING or re.search(r"[\u0600-\u06FF<>{}]", text) or not re.search("[A-Za-z]", text):
        return None
    return text


def _gloss_meaning(gloss):
    """quran.com glosses carry helper words in brackets: "(is) All-Seer"."""
    return clean_meaning(re.sub(r"\([^)]*\)|\[[^\]]*\]", "", gloss)) if isinstance(gloss, str) else None


def _clean_translit(value, word):
    """The model's transliteration, if its consonants are those of the word."""
    if not isinstance(value, str) or not LATIN.fullmatch(value.strip()) or len(value) > 30:
        return None
    text = value.strip()
    rest = text.lower()
    for ch in hive_normalize(word):
        if ch in "اويءه":  # vowels, hamza and ة are written too many ways to check
            continue
        at = rest.find(TRANSLIT.get(ch, "\0"))
        if at < 0:
            return None
        rest = rest[at + len(TRANSLIT[ch]):]
    return text


def pick_root(word, display, model_root, lexicon):
    """The corpus root of the word; the model only settles a tie or fills a gap."""
    display = _without_article(display)
    key = hive_normalize(display or word)
    claimed = hive_normalize(re.sub(r"[\s\-,،]", "", model_root)) if isinstance(model_root, str) else ""
    entries = [l for l in lexicon["lemmas"] if l["norm"] == key and l.get("root")]
    exact = [l for l in entries if l["lemma"] == display]
    roots = list(dict.fromkeys(l["root"] for l in exact or entries))
    if len(roots) == 1:
        return roots[0]
    pool = roots or lexicon["roots"]
    for root in pool:
        if claimed and hive_normalize(root) == claimed:
            strong = [c for c in claimed if c not in "اويء"]
            letters = iter(key)
            if roots or all(c in letters for c in strong):
                return root
    return None


def learning_fields(puzzle, wbw, lexicon, normalize):
    """{translit, meaning, root, wordPosition} for a puzzle, without the ones that failed."""
    word, display = puzzle.get("word", ""), puzzle.get("display", "")
    position = find_word_position(word, [w.get("arabic", "") for w in wbw], normalize) if wbw else None
    gloss = wbw[position - 1].get("english") if position else None
    entry = next((l for l in lexicon["lemmas"] if l["norm"] == hive_normalize(_without_article(display) or word)), {})
    fields = {
        "translit": transliterate(display) or _clean_translit(puzzle.get("translit"), word),
        "meaning": clean_meaning(puzzle.get("meaning")) or _gloss_meaning(gloss) or clean_meaning(entry.get("gloss")),
        "root": pick_root(word, display, puzzle.get("root"), lexicon),
        "wordPosition": position,
    }
    return {k: v for k, v in fields.items() if v}
