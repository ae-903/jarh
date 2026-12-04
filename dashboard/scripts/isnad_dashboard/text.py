"""Text and name normalisation helpers.

Two levels of Latin-script name keys are used:

* ``strict_key`` – removes only *orthographic convention* differences that never
  change which Arabic name is written: Unicode composition, letter case,
  apostrophe glyphs (ʿ ʾ ' ’ …), punctuation/spacing, the abbreviation ``b.`` for
  ``ibn`` and the final ``-ah``/``-a`` spelling of tāʾ marbūṭa.  Diacritics
  (macrons, under-dots) are **kept**, because removing them can conflate
  genuinely different names (e.g. Ḥāmid/Ḥamīd).
* ``loose_key`` – additionally strips all diacritics and apostrophes.  It is used
  only to *suggest* potential identity matches, never to confirm them.

Arabic keys behave the same way: ``arabic_key`` is used only for potential
matches because removing short vowels can conflate different names.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from functools import lru_cache

# --------------------------------------------------------------------------- #
# Character classes
# --------------------------------------------------------------------------- #

ARABIC_RE = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")
LATIN_RE = re.compile(r"[A-Za-zÀ-ɏḀ-ỿ]")
# Apostrophe-like glyphs used for ʿayn / hamza in transliteration.
APOSTROPHES = "ʿʾ'’‘`´ʻʼ′"
APOSTROPHE_RE = re.compile("[" + re.escape(APOSTROPHES) + "]")
DASHES_RE = re.compile(r"[‐‑‒–—―−]")
ARABIC_DIACRITICS_RE = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")

# Name particles that do not identify a person on their own.
PARTICLES = {
    "ibn", "bin", "bint", "b", "al", "el", "abu", "abi", "aba", "umm", "ibnat",
    "wa", "and", "ibna",
}
# Honorific / professional titles: they do not distinguish one person from another.
TITLES = {
    "hafiz", "qadi", "imam", "shaykh", "faqih", "muqri", "katib", "amir",
    "sayyid", "mawla", "hajj", "ustadh", "hakim_title",
}
# Very common given names.  A two-part name built *only* from these
# (e.g. "Muḥammad ibn ʿAmr", "Isḥāq ibn Ibrāhīm") is frequently shared by several
# narrators, so it is treated as potentially ambiguous rather than specific.
COMMON_GIVEN_NAMES = {
    "muhammad", "ahmad", "ali", "abdalla", "abdalrahman", "ibrahim", "ishaq",
    "ismail", "yahya", "umar", "uthman", "hasan", "husayn", "sulayman", "musa",
    "yusuf", "isa", "yaqub", "said", "sad", "amr", "jafar", "zayd", "khalid",
    "abdalmalik", "abdalaziz", "ubaydalla", "bakr", "abdalwahid", "abdalwahhab",
}


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "")


def contains_arabic(text: str) -> bool:
    return bool(ARABIC_RE.search(text or ""))


def contains_latin(text: str) -> bool:
    return bool(LATIN_RE.search(text or ""))


def is_mainly_arabic(text: str) -> bool:
    """True when Arabic letters outnumber Latin letters."""
    text = text or ""
    return len(ARABIC_RE.findall(text)) > len(LATIN_RE.findall(text))


def strip_markdown(text: str) -> str:
    """Remove inline Markdown emphasis/code markers and blockquote prefixes."""
    text = nfc(text)
    text = re.sub(r"^\s*>\s?", "", text)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"(?<!\w)\*(?!\s)|(?<!\s)\*(?!\w)", "", text)
    text = text.replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


# --------------------------------------------------------------------------- #
# Latin name keys
# --------------------------------------------------------------------------- #

_TA_MARBUTA_RE = re.compile(r"(?<=[^aeiouāīūâêîôû\s'\-])ah\b")


@lru_cache(maxsize=None)
def strict_key(name: str) -> str:
    """Orthographic-convention key (keeps diacritics)."""
    s = nfc(name).casefold()
    s = APOSTROPHE_RE.sub("'", s)
    s = DASHES_RE.sub("-", s)
    s = re.sub(r"[\[\]{}()\"“”«»]", " ", s)
    s = re.sub(r"\bb\.\s*", "ibn ", s)
    s = re.sub(r"[,;:.!?]+(?=\s|$)", " ", s)
    s = re.sub(r"\s*-\s*", "-", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = _TA_MARBUTA_RE.sub("a", s)
    return s


def strip_diacritics(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


@lru_cache(maxsize=None)
def loose_key(name: str) -> str:
    """Diacritic-insensitive key used only for *potential* matches."""
    s = strip_diacritics(strict_key(name))
    s = s.replace("'", "")
    s = s.replace("-", " ")
    s = re.sub(r"\b(?:abi|aba)\b", "abu", s)
    s = re.sub(r"\b(abd|ubayd)u?(?:llah|lla)\b", r"\1 alla", s)
    s = re.sub(r"\ballah\b", "alla", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"(?<=[^aeiou ])ah\b", "a", s)
    return re.sub(r"\s+", " ", s).strip()


def name_tokens(name: str) -> list[str]:
    """Loose tokens with compound theophoric names joined (ʿAbd Allāh -> abdalla)."""
    tokens = loose_key(name).split()
    out: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in {"abd", "ubayd"} and i + 1 < len(tokens):
            nxt = tokens[i + 1]
            if tok == "abd" and nxt == "al" and i + 2 < len(tokens):
                out.append(tok + "al" + tokens[i + 2])
                i += 3
                continue
            if nxt in {"alla", "allah"}:
                out.append(tok + "alla")
                i += 2
                continue
        out.append(tok)
        i += 1
    return out


def content_tokens(name: str) -> list[str]:
    """Identifying tokens (particles removed), in order."""
    return [t for t in name_tokens(name) if t not in PARTICLES]


def distinctive_tokens(name: str) -> list[str]:
    """Content tokens that are not mere titles."""
    return [t for t in content_tokens(name) if t not in TITLES]


def name_specificity(name: str) -> str:
    """Classify a name form.

    * ``specific`` – at least two identifying components and not composed only
      of very common given names (e.g. "Hishām ibn ʿUrwa").
    * ``common`` – two components that are both very common given names
      (e.g. "Muḥammad ibn ʿAmr"); potentially shared by several narrators.
    * ``short`` – a single identifying component (ism, kunya, nisba or "Ibn X"
      alone, e.g. "Maʿmar", "Abū Muʿāwiya", "al-Zuhrī", "Ibn Saʿd").
    * ``empty`` – no identifying component.
    """
    toks = distinctive_tokens(name)
    if not toks:
        return "empty"
    if len(toks) == 1:
        return "short"
    if len(toks) == 2 and all(t in COMMON_GIVEN_NAMES for t in toks):
        return "common"
    return "specific"


def tokens_contained(short: list[str], long: list[str]) -> bool:
    """True if every token of ``short`` occurs in ``long`` in the same order."""
    if not short:
        return False
    pos = 0
    for tok in short:
        try:
            pos = long.index(tok, pos) + 1
        except ValueError:
            return False
    return True


def token_overlap(a: list[str], b: list[str]) -> float:
    """Containment similarity: shared tokens / size of the smaller token set.

    When the only shared tokens are very common given names (e.g. ʿAbd Allāh,
    Muḥammad) and both names have other components, the similarity is halved so
    that "ʿAbd Allāh ibn Jaʿfar" is not taken as a match for "Abū ʿAbd Allāh al-Ḥāfiẓ".
    """
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    shared = sa & sb
    sim = len(shared) / min(len(sa), len(sb))
    if shared and shared <= COMMON_GIVEN_NAMES and min(len(sa), len(sb)) > 1:
        sim *= 0.5
    return sim


def levenshtein(a: str, b: str, limit: int = 3) -> int:
    """Bounded Levenshtein distance (returns limit+1 when exceeded)."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        best = cur[0]
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            best = min(best, cur[j])
        if best > limit:
            return limit + 1
        prev = cur
    return prev[-1]


# --------------------------------------------------------------------------- #
# Arabic keys
# --------------------------------------------------------------------------- #

def arabic_clean(text: str) -> str:
    """Arabic display form: NFC, collapsed whitespace, no Latin residue."""
    return collapse_ws(nfc(text))


def arabic_key(text: str) -> str:
    """Arabic key for potential matches: no short vowels/tatweel, unified letters."""
    s = nfc(text)
    s = ARABIC_DIACRITICS_RE.sub("", s)
    s = re.sub("[أإآٱ]", "ا", s)
    s = s.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    s = re.sub(r"[^؀-ۿ ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# --------------------------------------------------------------------------- #
# Identifiers
# --------------------------------------------------------------------------- #

def short_hash(text: str, length: int = 10) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:length]


def slugify(text: str) -> str:
    s = loose_key(text)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "x"


# --------------------------------------------------------------------------- #
# Structural name profiles (kunya / head / nasab / other)
# --------------------------------------------------------------------------- #

def name_profile(name: str) -> dict:
    """Decompose a transliterated name into structural parts.

    * ``kunya`` – the element after a leading Abū/Umm ("Abū Usāma" -> usama)
    * ``head`` – the first free-standing element (normally the ism; may be an
      article-led nisba/laqab such as al-Zuhrī when no ism is written)
    * ``head_article`` – whether the head was written with the article (al-)
    * ``nasab`` – elements introduced by ibn/bint, in order ("ibn Abī X" -> abu x)
    * ``other`` – remaining nisbas/laqabs
    """
    toks = name_tokens(name)
    prof = {"kunya": None, "head": None, "head_article": False, "nasab": [], "other": []}
    i = 0

    def take_element(j: int) -> tuple[str | None, int, bool]:
        article = False
        while j < len(toks) and toks[j] in {"al", "el"}:
            article = True
            j += 1
        if j >= len(toks):
            return None, j, article
        if toks[j] in {"abu", "umm"} and j + 1 < len(toks):
            k = j + 1
            while k < len(toks) and toks[k] in {"al", "el"}:
                k += 1
            if k < len(toks):
                return f"{toks[j]} {toks[k]}", k + 1, article
        return toks[j], j + 1, article

    # Leading honorific laqabs such as "Shams al-Dīn" / "ʿIzz al-Dīn" and titles.
    while True:
        if i < len(toks) and toks[i] in TITLES:
            i += 1
            continue
        if i + 2 < len(toks) and toks[i + 1] == "al" and toks[i + 2] in {"din", "dawla"}:
            prof["other"].append(f"{toks[i]} al {toks[i + 2]}")
            i += 3
            continue
        break
    if i < len(toks) and toks[i] in {"abu", "umm"}:
        elem, i, _ = take_element(i + 1)
        prof["kunya"] = elem
    if i < len(toks) and toks[i] not in {"ibn", "bint", "b", "ibna"}:
        elem, i, article = take_element(i)
        prof["head"], prof["head_article"] = elem, article
    while i < len(toks):
        tok = toks[i]
        if tok in {"ibn", "bint", "b", "ibna"}:
            elem, i, _ = take_element(i + 1)
            if elem:
                prof["nasab"].append(elem)
            continue
        elem, i, _ = take_element(i)
        if elem and elem not in TITLES:
            prof["other"].append(elem)
    return prof


def profile_compatible(short: str, long: str) -> bool:
    """True if every structural part written in ``short`` agrees with ``long``.

    Examples: "Abū Usāma" ~ "Abū Usāma Ḥammād ibn Usāma" (kunya agrees) but not
    "al-Ḥārith ibn Abī Usāma" (there Abū Usāma is the father's kunya);
    "Yaḥyā ibn Saʿīd" is not compatible with "Saʿīd ibn Yaḥyā …" (ism differs);
    "al-Zuhrī" ~ "Muḥammad ibn Shihāb al-Zuhrī" (article-led head matches a nisba).
    """
    a, b = name_profile(short), name_profile(long)
    if not (a["kunya"] or a["head"] or a["nasab"] or a["other"]):
        return False
    if a["kunya"] and a["kunya"] != b["kunya"]:
        return False
    b_all = {x for x in [b["head"], b["kunya"]] if x} | set(b["nasab"]) | set(b["other"])
    if a["head"]:
        if a["head"] != b["head"]:
            if not (a["head_article"] and not a["nasab"] and a["head"] in set(b["other"]) | ({b["head"]} if b["head_article"] else set())):
                return False
    if a["nasab"] and b["nasab"][: len(a["nasab"])] != a["nasab"]:
        return False
    if not set(a["other"]) <= b_all:
        return False
    return True
