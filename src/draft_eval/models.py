"""Plain data records shared by every module."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

INITIAL_OUTREACH = "initial_outreach"
FOLLOW_UP = "follow_up"


@dataclass(frozen=True)
class Draft:
    """One AI draft produced for a contact inside one suggestion round.

    A round can hold several drafts (the operator may regenerate). ``round_date`` is the
    day the contact was suggested; ``drafted_at`` is when this version was written.
    """

    sender_id: str
    contact_id: str
    round_date: date
    drafted_at: datetime
    subject: str
    body: str


@dataclass(frozen=True)
class Send:
    """One email the sender really sent to a contact."""

    send_id: str
    sender_id: str
    contact_id: str
    sent_at: datetime
    stage: str
    subject: str
    body: str


@dataclass
class Pair:
    """A real send matched to the draft from its own suggestion round."""

    send: Send
    draft: Draft
    round_date: date
    metrics: dict = field(default_factory=dict)
    compose_seconds: Optional[float] = None
