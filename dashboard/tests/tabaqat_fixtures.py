"""Fixtures for the Ṭabaqāt tests: a small register, a twelve-generation scheme and collections.

The narrators are invented or simplified; nothing here is research data.  Every test builds its
own temporary repository and never touches the real one.
"""

from __future__ import annotations

from helpers import Collection, chain, record_text

AISHA = "ʿĀʾisha bint Abī Bakr"
URWA = "ʿUrwa ibn al-Zubayr"
HISHAM = "Hishām ibn ʿUrwa"
ZUHRI = "Ibn Shihāb al-Zuhrī"
AMASH = "Sulaymān al-Aʿmash"
IBRAHIM = "Ibrāhīm al-Nakhaʿī"
ASWAD = "al-Aswad ibn Yazīd"
MUAWIYA = "Abū Muʿāwiya al-Ḍarīr"
YAHYA = "Yaḥyā ibn Yaḥyā al-Naysābūrī"
MUSLIM = "Muslim ibn al-Ḥajjāj"
ALI = "ʿAlī ibn Mushir"

IDS = {AISHA: "N100001", URWA: "N000002", HISHAM: "N000001", ZUHRI: "N000003", AMASH: "N000004",
       IBRAHIM: "N000006", ASWAD: "N100003", MUAWIYA: "N000005", YAHYA: "N100262", MUSLIM: "N100013",
       ALI: "N100050"}


def toml_str(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def toml_list(values) -> str:
    return "[" + ", ".join(toml_str(v) for v in values) + "]"


def identity(ident: str, name: str, aliases=(), status: str = "accepted", basis: str = "record",
             evidence: str | None = "Test fixture: the records give this name.", scoped=(), extra: str = "") -> str:
    """One ``[[identity]]`` stanza; ``scoped`` is a list of (forms, records[, status[, evidence]])."""
    lines = ["[[identity]]", f"id = {toml_str(ident)}", f"name = {toml_str(name)}", f"status = {toml_str(status)}",
             f"basis = {toml_str(basis)}"]
    if aliases:
        lines.append(f"aliases = {toml_list(aliases)}")
    if evidence is not None:
        lines.append(f"evidence = {toml_str(evidence)}")
    if extra:
        lines.append(extra)
    for block in scoped:
        forms, records, *rest = block
        s_status = rest[0] if rest else "accepted"
        s_evidence = rest[1] if len(rest) > 1 else "Test fixture: the record shows who is meant."
        lines += ["  [[identity.scoped]]", f"  forms = {toml_list(forms)}", f"  records = {toml_list(records)}",
                  f"  status = {toml_str(s_status)}"]
        if s_evidence is not None:
            lines.append(f"  evidence = {toml_str(s_evidence)}")
    return "\n".join(lines) + "\n\n"


def base_register(extra: str = "", without=()) -> str:
    """The fixture narrators, each under one permanent ID."""
    aliases = {AISHA: ["ʿĀʾisha"], HISHAM: ["Hishām ibn ʿUrwa ibn al-Zubayr", "Hisham ibn Urwa"],
               ZUHRI: ["al-Zuhrī"], MUAWIYA: ["Abū Muʿāwiya Muḥammad ibn Khāzim"]}
    out = "".join(identity(i, name, aliases.get(name, ())) for name, i in IDS.items() if name not in without)
    return out + extra


SCHEME = """
[levels]
anchor = "N100001"

[[scheme]]
id = "taqrib"
default = true
companions = 1
title = "Test scheme of twelve generations"
""" + "".join(f"""
[[scheme.tabaqa]]
n = {n}
label = "Generation {n}"
group = "Group {(n + 1) // 2}"
arabic = "تعريف"
gloss = "Definition {n}."
""" for n in range(1, 13))


def assertion(narrator: str, tabaqa: int, phrase: str, status: str = "accepted", basis: str = "stated",
              quote: str | None = None, entry: str = "100", page: str = "10", extra: str = "") -> str:
    quote = f"فلان ثقة {phrase} مات سنة كذا" if quote is None else quote
    return "\n".join(["[[assertion]]", f"narrator = {toml_str(narrator)}", 'scheme = "taqrib"', f"tabaqa = {tabaqa}",
                      f"status = {toml_str(status)}", f"basis = {toml_str(basis)}", f"entry = {toml_str(entry)}",
                      f"page = {toml_str(page)}", f"quote = {toml_str(quote)}", f"phrase = {toml_str(phrase)}",
                      'identification = "name-match"', 'url = "https://example.org/entry"', extra]) + "\n\n"


def lookup(narrator: str, result: str, extra: str = "") -> str:
    return "\n".join(["[[lookup]]", f"narrator = {toml_str(narrator)}", 'scheme = "taqrib"',
                      f"result = {toml_str(result)}", 'searched = "Test source"', 'queries = ["اسم"]', extra]) + "\n\n"


COLLECTIONS = """
[[collection]]
id = "narrations"
path = "narrations"
adapter = "narrations"

[[collection]]
id = "narrators"
path = "narrators"
adapter = "profiles"

[[collection]]
id = "munqati"
path = "munqati_reports"
adapter = "annotation-table"
annotation_type = "munqati"

[[collection]]
id = "mursal"
path = "mursal_reports"
adapter = "annotation-table"
annotation_type = "mursal"

[annotation_type.munqati]
label = "Munqaṭiʿ"
effect = "break"
locator = "edge"
description = "A link is missing inside the chain."

[annotation_type.mursal]
label = "Mursal"
effect = "label"
locator = "terminal"
description = "The chain stops before the Companion."
"""


def collection(register_extra: str = "", assertions: str = "", without=()) -> Collection:
    """A temporary repository with the fixture register, scheme and collections."""
    col = Collection()
    col.register(base_register(register_extra, without))
    col.tabaqat(SCHEME + assertions)
    col.collections(COLLECTIONS)
    return col


def tab(datasets: dict) -> dict:
    return datasets["tabaqat.json"]


def narrator(datasets: dict, ident: str) -> dict:
    return next(n for n in tab(datasets)["narrators"] if n["id"] == ident)


def route(datasets: dict, occurrence: str) -> dict:
    return next(r for r in tab(datasets)["routes"] if r["id"] == occurrence)


def levels(datasets: dict, occurrence: str) -> list:
    """(recorded name, level text) for every position of a route, compiler first."""
    out = []
    for m in route(datasets, occurrence)["m"]:
        text = "0" if m["ls"] == "anchor" else str(m["lv"]) if m["ls"] == "exact" else (
            f">={m['min']}" if m.get("min") is not None else "-")
        out.append((m["n"], text))
    return out


def review_items(datasets: dict, queue: str) -> list[dict]:
    return [i for i in datasets["tabaqat_review.json"]["items"] if i["queue"] == queue]


__all__ = ["AISHA", "URWA", "HISHAM", "ZUHRI", "AMASH", "IBRAHIM", "ASWAD", "MUAWIYA", "YAHYA", "MUSLIM", "ALI", "IDS",
           "identity", "base_register", "SCHEME", "assertion", "lookup", "COLLECTIONS", "collection", "tab", "narrator",
           "route", "levels", "review_items", "chain", "record_text", "toml_str", "toml_list"]
