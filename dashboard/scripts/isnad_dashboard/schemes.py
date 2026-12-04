"""Ṭabaqa schemes and sourced classification assertions (``dashboard/config/tabaqat.toml``).

A *ṭabaqa* is a biographical generation.  The dashboard never computes one: a
narrator has a ṭabaqa only where the configuration records an **assertion**
taken from a named scheme, with the entry, page and wording of the source.

* ``[[scheme]]`` – a named scheme (initially Ibn Ḥajar's twelve ṭabaqāt in
  *Taqrīb al-Tahdhīb*) with the source's own definition of every generation.
  The same work also defines twelve *marātib* (ranks of evaluation); those are
  a different list and are never used here.
* ``[[assertion]]`` – "narrator N is in ṭabaqa T of scheme S", with status
  ``accepted`` (wording checked against the source and the identification is
  unambiguous), ``proposed`` (awaiting confirmation), ``disputed`` or
  ``rejected``.  An accepted assertion without a quotation and a locator is
  refused; two accepted assertions that disagree block publication.
* ``[[lookup]]`` – "narrator N was looked up in scheme S" with a result other
  than a classification: ``no-entry`` (the source has no entry for him),
  ``no-statement`` (the entry was found but states no generation) or
  ``ambiguous`` (several entries could be meant; none was chosen).  This is
  research that has been done, as opposed to research still to do.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .register import CanonicalRegister
from .text import collapse_ws

STATUSES = ("accepted", "proposed", "disputed", "rejected")
BASES = ("stated", "definition")
LOOKUP_RESULTS = ("no-entry", "no-statement", "ambiguous")
# Wording by which the source calls someone a Companion (used with basis "definition").
COMPANION_MARKERS = ("صحاب", "صحبة", "أم المؤمنين", "رؤية")
_AR_DIACRITICS_RE = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
# Longest first: «الثانية عشرة» contains «الثانية».
AR_ORDINALS = [
    (12, ("الثانية عشرة", "الثانية عشر")), (11, ("الحادية عشرة", "الحادية عشر")),
    (10, ("العاشرة",)), (9, ("التاسعة",)), (8, ("الثامنة",)), (7, ("السابعة",)), (6, ("السادسة",)),
    (5, ("الخامسة",)), (4, ("الرابعة",)), (3, ("الثالثة",)), (2, ("الثانية",)), (1, ("الأولى", "الاولى", "الأولي")),
]
# A qualifier counts only where it stands directly before the generation («من كبار التاسعة»,
# «رأس الطبقة العاشرة»), not anywhere in the wording («من كبار العلماء من الصحابة»).
SUB_RANKS = (("كبار", "senior (kibār)"), ("صغار", "junior (ṣighār)"), ("أوساط", "middle (awsāṭ)"),
             ("قدماء", "early (qudamāʾ)"), ("رؤوس", "among its leading figures (ruʾūs)"),
             ("رأس", "head of the generation (raʾs)"))
# How an entry of the source was matched to the narrator (the 'identification' of an assertion).
IDENTIFICATION_LABELS = {
    "name-match": "the entry matches the narrator's recorded name",
    "documented": "namesakes exist; the repository's own research settles which is meant",
    "context": "namesakes exist; chosen by context in this corpus (teachers, students, city, dates)",
}
ASSERTION_STATUS_LABELS = {
    "accepted": "accepted: the quotation was checked against the source and the entry is this narrator's",
    "proposed": "proposed: the quotation was checked, but the choice of entry awaits confirmation",
    "disputed": "disputed: the source gives more than one reading, or sources disagree",
    "rejected": "rejected: kept for the record, not used",
}
ASSERTION_BASIS_LABELS = {
    "stated": "the entry states the generation",
    "definition": "by the scheme's definition: the entry calls the narrator a Companion and prints no numbered generation",
}
LOOKUP_RESULT_LABELS = {
    "no-entry": "no entry found in the scheme's source",
    "no-statement": "an entry was found, but it states no generation",
    "ambiguous": "several entries could be meant; none was chosen",
}


def ar_plain(text: str) -> str:
    text = _AR_DIACRITICS_RE.sub("", text or "")
    text = re.sub("[أإآٱ]", "ا", text).replace("ى", "ي")
    return collapse_ws(text)


def _ta(text: str) -> str:
    """Word-final hāʾ printed for tāʾ marbūṭa («الثالثه») is read as tāʾ marbūṭa."""
    return re.sub(r"ه(?=\s|$)", "ة", text)


def ordinal_in(phrase: str) -> int | None:
    """The generation number an Arabic phrase such as «من كبار التاسعة» names.

    Whole words only: «الأولين» is not «الأولى».
    """
    plain = _ta(collapse_ws(re.sub(r"[\[\]()«»،,.:؛;]", " ", ar_plain(phrase))))
    for n, words in AR_ORDINALS:
        if any(re.search(rf"(?<!\S){re.escape(_ta(ar_plain(w)))}(?!\S)", plain) for w in words):
            return n
    return None


def is_companion_wording(phrase: str) -> bool:
    plain = ar_plain(phrase)
    return any(ar_plain(w) in plain for w in COMPANION_MARKERS)


_ORDINAL_RE = "|".join(sorted({re.escape(_ta(ar_plain(w))) for _, words in AR_ORDINALS for w in words},
                             key=len, reverse=True))


def sub_rank(phrase: str) -> str | None:
    """The source's qualifier of a generation statement («من كبار التاسعة» → senior), if it has one."""
    plain = _ta(ar_plain(phrase))
    for word, label in SUB_RANKS:
        if re.search(rf"(?<!\S){re.escape(ar_plain(word))}\s+(?:الطبقة\s+)?(?:{_ORDINAL_RE})(?!\S)", plain):
            return label
    if "مخضرم" in plain:
        return "mukhaḍram"
    return None


def bracket_ordinals(quote: str, phrase: str = "") -> list[int]:
    """Generation numbers that a quotation prints in square brackets as another reading.

    Counted: a bracket inside the generation wording or directly after it
    («من الرابعة [الثالثة]»), and a bracket that is itself a generation statement
    («[من الرابعة]»).  Other brackets («[قبل المائة]», «[ومائة]») are not readings
    of the generation.
    """
    found: list[int] = []
    segments = re.findall(r"\[([^\]]*)\]", phrase or "")
    if phrase and phrase in (quote or ""):
        after = (quote or "").split(phrase, 1)[1]
        m = re.match(r"\s*\[([^\]]*)\]", after)
        if m:
            segments.append(m.group(1))
    for seg in segments:
        n = ordinal_in(seg)
        if n is not None:
            found.append(n)
    for seg in re.findall(r"\[([^\]]*)\]", quote or ""):
        if re.match(r"\s*(?:من|الطبقة)\s", ar_plain(seg) + " ") and ordinal_in(seg) is not None:
            found.append(ordinal_in(seg))
    return sorted(set(found))


@dataclass
class Scheme:
    id: str
    title: str
    data: dict                              # everything from the configuration, for display
    tabaqat: dict[int, dict] = field(default_factory=dict)
    companions: int | None = None           # generation that the scheme defines as the Companions


@dataclass
class Assertion:
    index: int
    narrator: str
    scheme: str
    tabaqa: int
    status: str
    basis: str
    entry: str
    page: str
    quote: str
    phrase: str
    url: str
    identification: str
    verified: str
    note: str
    complete: bool = True                   # False when the quoted entry is cut off in the source snippet
    variants: list[int] = field(default_factory=list)   # other generations the quotation prints in brackets

    def to_dict(self) -> dict:
        return {"scheme": self.scheme, "tabaqa": self.tabaqa, "status": self.status, "basis": self.basis,
                "entry": self.entry, "page": self.page, "quote": self.quote, "phrase": self.phrase,
                "sub_rank": sub_rank(self.phrase) if self.basis == "stated" else None, "url": self.url,
                "identification": self.identification, "verified": self.verified, "note": self.note,
                "complete": self.complete, "variants": self.variants}


@dataclass
class Lookup:
    narrator: str
    scheme: str
    result: str                             # no-entry | no-statement | ambiguous
    searched: str
    queries: list[str]
    note: str
    entry: str = ""                         # for "no-statement": the entry that was found
    page: str = ""
    quote: str = ""
    url: str = ""
    candidates: list[dict] = field(default_factory=list)    # for "ambiguous": entry / page / quote / url

    def to_dict(self) -> dict:
        return {"scheme": self.scheme, "result": self.result, "searched": self.searched,
                "queries": self.queries, "note": self.note, "entry": self.entry, "page": self.page,
                "quote": self.quote, "url": self.url, "candidates": self.candidates}


@dataclass
class TabaqatConfig:
    schemes: dict[str, Scheme] = field(default_factory=dict)
    default_scheme: str | None = None
    anchor: str | None = None
    assertions: dict[str, list[Assertion]] = field(default_factory=dict)     # narrator id -> assertions
    lookups: dict[str, list[Lookup]] = field(default_factory=dict)
    issues: list[dict] = field(default_factory=list)

    def state(self, narrator: str, scheme: str | None = None) -> tuple[str, Assertion | None]:
        """Classification state of a narrator in a scheme.

        ``assigned``      one accepted assertion, nothing disputing it;
        ``disputed``      a disputed assertion, or accepted assertions that disagree;
        ``proposed``      only proposed assertions;
        ``ambiguous``     looked up: several entries could be meant, none chosen;
        ``no-statement``  looked up: the entry states no generation;
        ``no-entry``      looked up: the scheme's source has no entry;
        ``awaiting``      nothing recorded yet.
        """
        scheme = scheme or self.default_scheme
        items = [a for a in self.assertions.get(narrator, []) if a.scheme == scheme and a.status != "rejected"]
        accepted = [a for a in items if a.status == "accepted"]
        if any(a.status == "disputed" for a in items) or len({a.tabaqa for a in accepted}) > 1:
            return "disputed", (accepted[0] if accepted else next((a for a in items), None))
        if accepted:
            return "assigned", accepted[0]
        proposed = [a for a in items if a.status == "proposed"]
        if proposed:
            return "proposed", proposed[0]
        results = [l.result for l in self.lookups.get(narrator, []) if l.scheme == scheme]
        for result in ("ambiguous", "no-statement", "no-entry"):
            if result in results:
                return result, None
        return "awaiting", None


def _issue(code: str, severity: str, message: str, **extra) -> dict:
    return {"code": code, "severity": severity, "path": "dashboard/config/tabaqat.toml", "message": message, **extra}


def load_tabaqat_config(data: dict | None, reg: CanonicalRegister) -> TabaqatConfig:
    cfg = TabaqatConfig()
    data = data or {}
    # ------------------------------------------------------------------ schemes
    for idx, raw in enumerate(data.get("scheme") or []):
        if not isinstance(raw, dict):
            continue
        sid = str(raw.get("id") or "").strip()
        if not sid:
            cfg.issues.append(_issue("scheme-malformed", "error", f"Scheme #{idx + 1} has no 'id'."))
            continue
        if sid in cfg.schemes:
            cfg.issues.append(_issue("scheme-duplicate", "error", f"Scheme '{sid}' is defined twice."))
            continue
        scheme = Scheme(id=sid, title=str(raw.get("title") or sid).strip(),
                        data={k: v for k, v in raw.items() if k != "tabaqa"})
        for t in raw.get("tabaqa") or []:
            if not isinstance(t, dict) or not isinstance(t.get("n"), int) or isinstance(t.get("n"), bool):
                cfg.issues.append(_issue("scheme-malformed", "error",
                                         f"Scheme '{sid}': every [[scheme.tabaqa]] needs an integer 'n'."))
                continue
            if t["n"] in scheme.tabaqat:
                cfg.issues.append(_issue("scheme-malformed", "error",
                                         f"Scheme '{sid}' defines ṭabaqa {t['n']} twice."))
                continue
            scheme.tabaqat[t["n"]] = dict(t)
        comp = raw.get("companions")
        scheme.companions = comp if isinstance(comp, int) and not isinstance(comp, bool) else None
        if not scheme.tabaqat:
            cfg.issues.append(_issue("scheme-malformed", "error", f"Scheme '{sid}' defines no ṭabaqāt."))
        cfg.schemes[sid] = scheme
        if cfg.default_scheme is None or raw.get("default") is True:
            cfg.default_scheme = sid

    anchor = str(((data.get("levels") or {}).get("anchor")) or "").strip() or None
    if anchor:
        current = reg.resolve_id(anchor)
        if current is None:
            cfg.issues.append(_issue("anchor-dangling-id", "error",
                                     f"[levels] anchor = {anchor}: this narrator ID is not in the register.", ids=[anchor]))
        else:
            cfg.anchor = current

    # ------------------------------------------------------------------ assertions
    for idx, raw in enumerate(data.get("assertion") or []):
        if not isinstance(raw, dict):
            continue
        label = f"Assertion #{idx + 1}"
        nid_raw = str(raw.get("narrator") or "").strip()
        sid = str(raw.get("scheme") or cfg.default_scheme or "").strip()
        status = str(raw.get("status") or "proposed").strip().lower()
        basis = str(raw.get("basis") or "stated").strip().lower()
        tabaqa = raw.get("tabaqa")
        if not nid_raw:
            cfg.issues.append(_issue("assertion-malformed", "error", f"{label} has no 'narrator'."))
            continue
        nid = reg.resolve_id(nid_raw)
        label = f"{label} ({nid_raw})"
        if nid is None:
            cfg.issues.append(_issue("assertion-dangling-id", "error",
                                     f"{label}: narrator ID {nid_raw} is not in the register.", ids=[nid_raw]))
            continue
        scheme = cfg.schemes.get(sid)
        if scheme is None:
            cfg.issues.append(_issue("assertion-unknown-scheme", "error",
                                     f"{label} refers to scheme '{sid}', which is not defined.", ids=[nid]))
            continue
        if status not in STATUSES or basis not in BASES:
            cfg.issues.append(_issue("assertion-malformed", "error",
                                     f"{label}: unknown status '{status}' or basis '{basis}'.", ids=[nid]))
            continue
        if not isinstance(tabaqa, int) or isinstance(tabaqa, bool) or tabaqa not in scheme.tabaqat:
            cfg.issues.append(_issue("assertion-bad-tabaqa", "error",
                                     f"{label}: ṭabaqa {tabaqa!r} is not a generation of scheme '{sid}'.", ids=[nid]))
            continue
        a = Assertion(index=idx, narrator=nid, scheme=sid, tabaqa=tabaqa, status=status, basis=basis,
                      entry=str(raw.get("entry") or "").strip(), page=str(raw.get("page") or "").strip(),
                      quote=str(raw.get("quote") or "").strip(), phrase=str(raw.get("phrase") or "").strip(),
                      url=str(raw.get("url") or "").strip(),
                      identification=str(raw.get("identification") or "").strip(),
                      verified=str(raw.get("verified") or "").strip(), note=str(raw.get("note") or "").strip(),
                      complete=raw.get("complete", True) is not False)
        problems = []
        if not a.quote:
            problems.append("no quotation from the source")
        if not (a.entry or a.page):
            problems.append("no entry number or page")
        if a.phrase and ar_plain(a.phrase) not in ar_plain(a.quote):
            problems.append("the generation wording ('phrase') does not occur in the quotation")
        if not a.phrase:
            problems.append("no generation wording ('phrase')")
        elif basis == "stated" and ordinal_in(a.phrase) != tabaqa:
            problems.append(f"the wording «{a.phrase}» does not name ṭabaqa {tabaqa}")
        elif basis == "definition" and scheme.companions != tabaqa:
            problems.append(f"basis 'definition' is only valid for the generation the scheme defines as the "
                            f"Companions (ṭabaqa {scheme.companions})")
        elif basis == "definition" and not is_companion_wording(a.phrase):
            problems.append(f"the wording «{a.phrase}» does not call the narrator a Companion")
        if problems:
            severity = "error" if status == "accepted" else "warning"
            cfg.issues.append(_issue("assertion-unsourced", severity,
                                     f"{label}: " + "; ".join(problems) + (
                                         ". An accepted classification must quote its source."
                                         if status == "accepted" else "."), ids=[nid]))
            if status == "accepted":
                continue
        if reg.identities[nid].status != "accepted":
            cfg.issues.append(_issue("assertion-identity-not-accepted", "warning",
                                     f"{label}: the identity {nid} is '{reg.identities[nid].status}' in the register.",
                                     ids=[nid]))
        cfg.assertions.setdefault(nid, []).append(a)

    for nid, items in sorted(cfg.assertions.items()):
        by_scheme: dict[str, set[int]] = {}
        for a in items:
            if a.status == "accepted":
                by_scheme.setdefault(a.scheme, set()).add(a.tabaqa)
        for sid, tabs in sorted(by_scheme.items()):
            if len(tabs) > 1:
                cfg.issues.append(_issue(
                    "assertion-conflict", "error",
                    f"{nid} ('{reg.identities[nid].name}') has accepted assertions for different ṭabaqāt of scheme "
                    f"'{sid}' ({', '.join(str(t) for t in sorted(tabs))}). Mark one as disputed or rejected.",
                    ids=[nid]))

    # A quotation that prints a second generation in brackets is a variant reading: it must be
    # recorded (as a second assertion), never passed over in favour of the first.
    for nid, items in sorted(cfg.assertions.items()):
        for a in items:
            if a.status == "rejected" or a.basis != "stated":
                continue
            a.variants = [n for n in bracket_ordinals(a.quote, a.phrase) if n != a.tabaqa]
            recorded = {b.tabaqa for b in items if b is not a and b.scheme == a.scheme}
            missing = [n for n in a.variants if n not in recorded]
            if missing:
                cfg.issues.append(_issue(
                    "assertion-variant-reading", "warning",
                    f"{nid} ('{reg.identities[nid].name}'): the quoted entry also prints ṭabaqa "
                    f"{', '.join(str(n) for n in missing)} in square brackets next to «{a.phrase}». Record that "
                    f"reading as a second [[assertion]] and mark both 'disputed' until a printed edition is checked.",
                    ids=[nid]))

    # ------------------------------------------------------------------ lookups without an entry
    for idx, raw in enumerate(data.get("lookup") or []):
        if not isinstance(raw, dict):
            continue
        nid_raw = str(raw.get("narrator") or "").strip()
        nid = reg.resolve_id(nid_raw)
        sid = str(raw.get("scheme") or cfg.default_scheme or "").strip()
        if nid is None:
            cfg.issues.append(_issue("lookup-dangling-id", "error",
                                     f"Lookup #{idx + 1}: narrator ID {nid_raw or '(none)'} is not in the register.",
                                     ids=[nid_raw]))
            continue
        if sid not in cfg.schemes:
            cfg.issues.append(_issue("assertion-unknown-scheme", "error",
                                     f"Lookup #{idx + 1} ({nid_raw}) refers to scheme '{sid}', which is not defined."))
            continue
        queries = raw.get("queries") if isinstance(raw.get("queries"), list) else []
        result = str(raw.get("result") or "no-entry").strip().lower()
        if result not in LOOKUP_RESULTS:
            cfg.issues.append(_issue("lookup-malformed", "error",
                                     f"Lookup #{idx + 1} ({nid_raw}): unknown result '{result}' "
                                     f"(expected one of {', '.join(LOOKUP_RESULTS)}).", ids=[nid]))
            continue
        candidates = [{k: str(c.get(k) or "").strip() for k in ("entry", "page", "quote", "url")}
                      for c in (raw.get("candidate") or []) if isinstance(c, dict)]
        cfg.lookups.setdefault(nid, []).append(Lookup(
            narrator=nid, scheme=sid, result=result,
            searched=str(raw.get("searched") or "").strip(), queries=[str(q) for q in queries],
            note=str(raw.get("note") or "").strip(), entry=str(raw.get("entry") or "").strip(),
            page=str(raw.get("page") or "").strip(), quote=str(raw.get("quote") or "").strip(),
            url=str(raw.get("url") or "").strip(), candidates=candidates))
    for nid in sorted(set(cfg.assertions) & set(cfg.lookups)):
        live = [a for a in cfg.assertions[nid] if a.status != "rejected"]
        for lk in cfg.lookups[nid]:
            if any(a.scheme == lk.scheme for a in live):
                cfg.issues.append(_issue(
                    "lookup-and-assertion", "warning",
                    f"{nid} ('{reg.identities[nid].name}') has both a classification and a '{lk.result}' lookup in "
                    f"scheme '{lk.scheme}'. Remove whichever is out of date.", ids=[nid]))
    return cfg
