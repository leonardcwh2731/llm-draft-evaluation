"""Time to send: minutes between consecutive sends in one sitting.

A sitting is a run of sends on one day with no gap longer than ``SESSION_MAX_GAP``.
The first send of a sitting has no measurable compose time (we cannot see when the
sender opened the draft), so it gets ``None`` rather than a guess.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Dict, Iterable, Optional

from .models import Send

SESSION_MAX_GAP = timedelta(minutes=120)  # production value


def compose_seconds(sends: Iterable[Send]) -> Dict[str, Optional[float]]:
    """Map send_id -> seconds since the same sender's previous send in the sitting."""
    out: Dict[str, Optional[float]] = {}
    by_sender: Dict[str, list] = {}
    for s in sends:
        by_sender.setdefault(s.sender_id, []).append(s)
    for rows in by_sender.values():
        rows.sort(key=lambda s: s.sent_at)
        prev = None
        for s in rows:
            gap = None
            if prev is not None and prev.sent_at.date() == s.sent_at.date():
                delta = s.sent_at - prev.sent_at
                if delta <= SESSION_MAX_GAP:
                    gap = delta.total_seconds()
            out[s.send_id] = gap
            prev = s
    return out
