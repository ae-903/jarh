"""Route-specific transmission levels.

A *transmission level* is the number of transmission steps between a narrator
and ʿĀʾisha **in one recorded route**: ʿĀʾisha is level 0, the person who
transmits from her in that route is level 1, and so on towards the compiler.
It is a property of an occurrence, not of a person: the same narrator stands at
level 3 in one route and level 4 in another.  It is never a shortest path over
the whole collection, and it is not a ṭabaqa (biographical generation).

Rules (all conservative; nothing is inferred that the route does not record):

* A route has levels only if it records a mention that the register resolves
  to the anchor (ʿĀʾisha); levels are counted from that mention.  Her name is
  never supplied where the route does not record it, and a route that ends at
  someone else is left without levels.
* Every named transmitter and every single unnamed transmitter is one step.
* A placeholder for omitted transmitters (unknown length), descriptive text, a
  citation link ("X cites Y") or an edge marked as broken by a supplementary
  list stops exact counting: positions on the compiler's side of it keep only a
  lower bound and are labelled with the reason.  Positions between it and
  ʿĀʾisha keep their exact levels.
* A route borrowed from another record is levelled for display but is not an
  independent observation.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .records import Route

STATUS_LABELS = {
    "anchor": "anchor (level 0)",
    "exact": "exact level in this route",
    "beyond-gap": "not exact: omitted transmitters (unknown number) lie between this position and ʿĀʾisha",
    "beyond-citation": "no level: a citation, not a transmission, links this position to the chain",
    "beyond-break": "not exact: a supplementary list marks a break between this position and ʿĀʾisha",
    "unanchored": "no level: the recorded route does not end at ʿĀʾisha",
    "source-side": "no level: this position stands beyond ʿĀʾisha in the recorded route",
    "placeholder": "placeholder (not a transmitter)",
}


@dataclass
class PositionLevel:
    level: int | None = None          # exact level (None when not exact)
    status: str = "unanchored"
    at_least: int | None = None       # lower bound when the level is not exact
    cause: str = ""                   # what stopped exact counting (text, for display)


@dataclass
class RouteLevels:
    anchored: bool
    anchor_pos: int | None
    note: str
    positions: list[PositionLevel] = field(default_factory=list)
    repeated: dict[str, list[int]] = field(default_factory=dict)     # narrator id -> positions (when > 1)


def compute_levels(route: Route, ids: list[str | None], anchor_id: str | None,
                   breaks: list[tuple[int | None, int | None, str]] | None = None,
                   anchor_name: str = "ʿĀʾisha") -> RouteLevels:
    """Levels for one route.

    ``ids[i]`` is the canonical narrator ID of mention ``i`` (None when the
    mention is unresolved or not a narrator).  ``breaks`` lists edges that a
    supplementary list marks as broken: ``(from_pos, to_pos, annotation_id)``
    where ``from_pos`` is the position on the compiler's side.
    """
    mentions = route.mentions
    n = len(mentions)
    out = [PositionLevel() for _ in range(n)]
    repeated: dict[str, list[int]] = {}
    for i, cid in enumerate(ids):
        if cid:
            repeated.setdefault(cid, []).append(i)
    repeated = {k: v for k, v in repeated.items() if len(v) > 1}

    if n == 0:
        return RouteLevels(False, None, "the record has no recorded route", out, repeated)
    last = mentions[-1]
    anchor_positions = [i for i, cid in enumerate(ids) if anchor_id and cid == anchor_id
                        and mentions[i].element.kind == "narrator"]
    if not anchor_id:
        note = "no anchor is configured"
    elif anchor_positions and anchor_positions[-1] == n - 1:
        note = ""
    elif anchor_positions:
        note = (f"{anchor_name} is recorded at position {anchor_positions[-1] + 1}, but the recorded route continues "
                f"beyond her to “{last.element.name}”; levels are counted from her")
    elif last.element.kind != "narrator":
        note = (f"the recorded route ends with {'an unnamed transmitter' if last.element.kind == 'anonymous' else 'a placeholder or descriptive text'} "
                f"(“{last.element.name}”), not with {anchor_name}; she is not supplied where the route does not record her")
    elif ids[-1] is None:
        note = (f"the recorded route ends at “{last.element.name}”, a mention the register does not resolve; "
                f"it is not assumed to be {anchor_name}")
    else:
        note = (f"the recorded route ends at “{last.element.name}”, not at {anchor_name}; "
                "she is not supplied where the route does not record her")
    if not anchor_positions:
        for i, m in enumerate(mentions):
            out[i].status = "placeholder" if m.element.kind in {"gap", "descriptor"} else "unanchored"
        return RouteLevels(False, None, note, out, repeated)

    a = anchor_positions[-1]
    out[a] = PositionLevel(0, "anchor")
    for i in range(a + 1, n):
        out[i] = PositionLevel(None, "placeholder" if mentions[i].element.kind in {"gap", "descriptor"} else "source-side")

    break_edges: dict[int, list[str]] = {}
    for from_pos, to_pos, ann_id in breaks or []:
        if to_pos is None:
            continue
        # The break lies immediately on the compiler's side of ``to_pos``.
        break_edges.setdefault(to_pos, []).append(ann_id)

    count = 0                 # transmitters counted so far between the position and the anchor
    state, cause = "exact", ""
    for i in range(a - 1, -1, -1):
        m = mentions[i]
        kind = m.element.kind
        # Something between position i and position i+1 that stops exact counting?
        if (i + 1) in break_edges and state == "exact":
            state, cause = "beyond-break", "break marked by " + ", ".join(sorted(set(break_edges[i + 1])))
        if m.element.citation and state in {"exact", "beyond-break", "beyond-gap"}:
            state = "beyond-citation"
            cause = f"“{m.element.name}” cites “{mentions[i + 1].element.name}” (no transmission is recorded)"
        if kind in {"gap", "descriptor"}:
            out[i] = PositionLevel(None, "placeholder")
            if state == "exact":
                state, cause = "beyond-gap", f"“{m.element.name}”"
            # A break annotated across this placeholder is carried to the next named position.
            if (i + 1) in break_edges:
                break_edges.setdefault(i, []).extend(break_edges[i + 1])
            continue
        count += 1
        if state == "exact":
            out[i] = PositionLevel(count, "exact")
        elif state == "beyond-citation":
            out[i] = PositionLevel(None, state, None, cause)
        else:
            out[i] = PositionLevel(None, state, count, cause)
    return RouteLevels(True, a, note, out, repeated)
