"""Pair each real send with the draft from its own suggestion round.

A contact can be suggested more than once, months apart. Pairing by contact alone
compares a later send against an earlier, unrelated draft and reports a rewrite that
never happened. The round is the unit: a send belongs to the round it falls in.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from .models import INITIAL_OUTREACH, Draft, Pair, Send

Key = Tuple[str, str]


def round_dates_by_contact(drafts: Iterable[Draft]) -> Dict[Key, List[date]]:
    """Sorted, de-duplicated suggestion dates per (sender, contact)."""
    out: Dict[Key, set] = defaultdict(set)
    for d in drafts:
        out[(d.sender_id, d.contact_id)].add(d.round_date)
    return {k: sorted(v) for k, v in out.items()}


def send_for_round(sends: Iterable[Send], round_date: date,
                   round_dates: Iterable[date]) -> Optional[Send]:
    """The earliest initial outreach on/after ``round_date`` and before the next round.

    ``round_dates`` is every suggestion date for the contact. Follow-ups are ignored:
    only the first email of a round was written from the draft.
    """
    later = sorted(d for d in round_dates if d > round_date)
    next_round = later[0] if later else None
    best: Optional[Send] = None
    for s in sends:
        if s.stage != INITIAL_OUTREACH:
            continue
        day = s.sent_at.date()
        if day < round_date or (next_round is not None and day >= next_round):
            continue
        if best is None or s.sent_at < best.sent_at:
            best = s
    return best


def draft_for_send(drafts: Iterable[Draft], send: Send, round_date: date) -> Optional[Draft]:
    """The newest draft of that round written on/before the send.

    A draft regenerated after the email went out cannot be what the sender worked from.
    """
    candidates = [d for d in drafts if d.round_date == round_date and d.drafted_at <= send.sent_at]
    return max(candidates, key=lambda d: d.drafted_at) if candidates else None


def pair_sends(drafts: List[Draft], sends: List[Send]) -> List[Pair]:
    """Return one Pair per suggestion round that has a matching send and draft."""
    drafts_by: Dict[Key, List[Draft]] = defaultdict(list)
    sends_by: Dict[Key, List[Send]] = defaultdict(list)
    for d in drafts:
        drafts_by[(d.sender_id, d.contact_id)].append(d)
    for s in sends:
        sends_by[(s.sender_id, s.contact_id)].append(s)
    pairs: List[Pair] = []
    for key, rounds in round_dates_by_contact(drafts).items():
        for rd in rounds:
            send = send_for_round(sends_by.get(key, []), rd, rounds)
            if send is None:
                continue
            draft = draft_for_send(drafts_by[key], send, rd)
            if draft is not None:
                pairs.append(Pair(send=send, draft=draft, round_date=rd))
    pairs.sort(key=lambda p: p.send.sent_at)
    return pairs


def pair_by_contact_only(drafts: List[Draft], sends: List[Send]) -> List[Pair]:
    """The naive approach, kept to show the failure: every send vs the contact's first draft."""
    first: Dict[Key, Draft] = {}
    for d in sorted(drafts, key=lambda d: d.drafted_at):
        first.setdefault((d.sender_id, d.contact_id), d)
    out = []
    for s in sends:
        d = first.get((s.sender_id, s.contact_id))
        if s.stage == INITIAL_OUTREACH and d is not None:
            out.append(Pair(send=s, draft=d, round_date=d.round_date))
    return out
