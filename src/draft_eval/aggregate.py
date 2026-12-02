"""Period aggregates and the month-to-date verdict.

Four measures per window:
  time   median compose seconds per send          (lower is better)
  used   average words-kept % of the draft          (higher is better)
  added  average client-added words % of the send   (lower is better)
  rate   share of suggestions that got a send       (higher is better)

Month to date is compared with the SAME days of last month (Nov 1-18 vs Oct 1-18), so a
half-finished month is never judged against a whole one.
"""
from __future__ import annotations

import calendar
from collections import Counter
from datetime import date, timedelta
from statistics import mean, median
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .models import Draft, Pair

PROGRESSING = "progressing"
STALLING = "stalling"
DIRECTION = {"time": -1, "used": 1, "added": -1, "rate": 1}

# production values
KPI: Dict[str, Callable[[float], bool]] = {
    "time": lambda x: x <= 300,
    "used": lambda x: x >= 80,
    "added": lambda x: x <= 20,
    "rate": lambda x: x >= 80,
}

Window = Tuple[date, date]


def _in(day: date, window: Window) -> bool:
    return window[0] <= day <= window[1]


def window_stats(pairs: Iterable[Pair], drafts: Iterable[Draft], window: Window) -> dict:
    """Aggregate the four measures (plus counts) for pairs sent inside ``window``."""
    ps = [p for p in pairs if _in(p.send.sent_at.date(), window)]
    gaps = [p.compose_seconds for p in ps if p.compose_seconds is not None]
    rounds = {(d.sender_id, d.contact_id, d.round_date)
              for d in drafts if _in(d.round_date, window)}
    reached = {(p.send.sender_id, p.send.contact_id, p.round_date) for p in ps
               if p.send.sent_at.date() <= window[1]}
    return {
        "start": window[0], "end": window[1], "pairs": len(ps),
        "time": median(gaps) if gaps else None, "n_time": len(gaps),
        "used": round(mean(p.metrics["kept_pct"] for p in ps), 1) if ps else None,
        "added": round(mean(p.metrics["added_pct"] for p in ps), 1) if ps else None,
        "rate": round(100.0 * len(rounds & reached) / len(rounds), 1) if rounds else None,
        "n_rounds": len(rounds),
        "used_count": sum(1 for p in ps if p.metrics["used"]),
        "classes": dict(Counter(p.metrics["rewrite_class"] for p in ps)),
    }


def months(pairs: Iterable[Pair]) -> List[Window]:
    """Every calendar month that holds at least one paired send."""
    keys = sorted({(p.send.sent_at.year, p.send.sent_at.month) for p in pairs})
    return [(date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])) for y, m in keys]


def mtd_windows(today: date) -> Tuple[Window, Window]:
    """(this month to date, the same days of last month), clamped to last month's length."""
    cur = (today.replace(day=1), today)
    prev_last = today.replace(day=1) - timedelta(days=1)
    last_day = calendar.monthrange(prev_last.year, prev_last.month)[1]
    prev = (prev_last.replace(day=1), prev_last.replace(day=min(today.day, last_day)))
    return cur, prev


def verdict(key: str, current: Optional[float], previous: Optional[float]) -> Optional[str]:
    """Progressing when better than last month by any amount; level or worse is stalling."""
    if current is None or previous is None:
        return None
    return PROGRESSING if (current - previous) * DIRECTION[key] > 0 else STALLING


def within_kpi(key: str, value: Optional[float]) -> Optional[bool]:
    """True/False against the measure's KPI, None when there is no value."""
    return None if value is None else bool(KPI[key](value))


def overall(measures: List[dict]) -> Optional[str]:
    """Majority of the measure verdicts. A tie is progressing only if every stalling
    measure is still inside its KPI."""
    votes = [m["verdict"] for m in measures if m["verdict"]]
    if not votes:
        return None
    up = votes.count(PROGRESSING)
    down = len(votes) - up
    if up != down:
        return PROGRESSING if up > down else STALLING
    stalled = [m for m in measures if m["verdict"] == STALLING]
    ok = all(within_kpi(m["key"], m["current"]) for m in stalled)
    return PROGRESSING if ok else STALLING


def mtd_progress(pairs: List[Pair], drafts: List[Draft], today: date) -> dict:
    """Month-to-date vs the same days last month, per measure and overall."""
    cur_w, prev_w = mtd_windows(today)
    cur, prev = window_stats(pairs, drafts, cur_w), window_stats(pairs, drafts, prev_w)
    measures = [
        {"key": k, "current": cur[k], "previous": prev[k],
         "verdict": verdict(k, cur[k], prev[k]), "within_kpi": within_kpi(k, cur[k])}
        for k in ("time", "used", "added", "rate")
    ]
    return {"current": cur_w, "previous": prev_w, "measures": measures,
            "overall": overall(measures)}
