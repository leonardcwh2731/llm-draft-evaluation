"""Per-pair metrics: how much of the draft survived and how much the sender wrote.

The two percentages have different denominators on purpose. Words kept is a share of
the DRAFT (a sender who adds a paragraph has not removed any of ours). Words added is a
share of the SEND (new words can only exist in what was sent).
"""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import Dict, List

from .normalize import words, written_copy

# example values (invented for this repo)
USED_MIN_KEPT_PCT = 50.0
REWRITE_CLASSES = (  # (name, minimum kept %, maximum added %)
    ("sent_as_is", 95.0, 5.0),
    ("light_edit", 70.0, 40.0),
    ("heavy_edit", 30.0, 100.0),
)


def _matched(a: List[str], b: List[str]) -> int:
    return sum(n for _, _, n in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())


def kept_pct(draft: str, sent: str) -> float:
    """Share of the draft's words that survive in the send, 0..100."""
    wa, wb = words(draft), words(sent)
    if not wa:
        return 0.0
    return round(100.0 * _matched(wa, wb) / len(wa), 1)


def added_pct(draft: str, sent: str) -> float:
    """Share of the send's words that the sender wrote themselves, 0..100."""
    wa, wb = words(draft), words(sent)
    if not wb:
        return 0.0
    return round(100.0 * (len(wb) - _matched(wa, wb)) / len(wb), 1)


def rewrite_class(kept: float, added: float) -> str:
    """Bucket a pair by how far the send moved from the draft."""
    for name, min_kept, max_added in REWRITE_CLASSES:
        if kept >= min_kept and added <= max_added:
            return name
    return "rewritten"


def compare(draft_body: str, sent_body: str) -> Dict[str, object]:
    """Normalise both bodies and return the metrics for one pair."""
    d, s = written_copy(draft_body), written_copy(sent_body)
    kept, added = kept_pct(d, s), added_pct(d, s)
    return {
        "kept_pct": kept,
        "added_pct": added,
        "used": kept >= USED_MIN_KEPT_PCT,
        "rewrite_class": rewrite_class(kept, added),
        "draft_words": len(words(d)),
        "sent_words": len(words(s)),
    }
