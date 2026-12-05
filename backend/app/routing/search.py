"""Place search ranking. Port of src/lib/search.ts."""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.routing.models import Place

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalise(s: str) -> str:
    return _NON_ALNUM.sub(" ", s.lower()).strip()


def _score(name: str, query: str, tokens: list[str]) -> int | None:
    if name == query:
        return 0
    if name.startswith(query):
        return 1
    words = name.split(" ")
    if all(any(w.startswith(t) for w in words) for t in tokens):
        return 2
    if query in name:
        return 3
    return None


def search_places(places: Iterable[Place], query: str, limit: int = 8) -> list[Place]:
    """Exact name, then whole-name prefix, then every query word prefixing a name word, then substring.
    Ties: shorter names first, then alphabetical."""
    q = normalise(query)
    if not q:
        return []
    tokens = q.split(" ")
    scored = [(s, p) for p in places if (s := _score(normalise(p.name), q, tokens)) is not None]
    # Limitation: casefold ordering instead of JS localeCompare; only differs for accented names.
    scored.sort(key=lambda sp: (sp[0], len(sp[1].name), sp[1].name.casefold()))
    return [p for _, p in scored[:limit]]
