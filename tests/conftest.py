from __future__ import annotations

from datetime import date, datetime

import pytest

from draft_eval.models import INITIAL_OUTREACH, Draft, Send


@pytest.fixture
def mk_draft():
    def _mk(round_day: date, hour: int = 7, body: str = "Hi Sam,\n\nDraft text.\n\nBest,\nAl",
            contact: str = "c1", sender: str = "s1") -> Draft:
        return Draft(sender, contact, round_day,
                     datetime.combine(round_day, datetime.min.time()).replace(hour=hour),
                     "subj", body)
    return _mk


@pytest.fixture
def mk_send():
    counter = {"n": 0}

    def _mk(at: datetime, body: str = "Hi Sam,\n\nDraft text.\n\nBest,\nAl",
            stage: str = INITIAL_OUTREACH, contact: str = "c1", sender: str = "s1") -> Send:
        counter["n"] += 1
        return Send(f"s{counter['n']}", sender, contact, at, stage, "subj", body)
    return _mk
