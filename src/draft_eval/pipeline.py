"""Load fixtures and run the evaluation end to end."""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import List, Tuple

from .metrics import compare
from .models import Draft, Pair, Send
from .pairing import pair_sends
from .timing import compose_seconds


def load_sample(folder: Path) -> Tuple[List[Draft], List[Send], date]:
    """Read drafts.json, sends.json and meta.json from ``folder``."""
    drafts = [Draft(r["sender_id"], r["contact_id"], date.fromisoformat(r["round_date"]),
                    datetime.fromisoformat(r["drafted_at"]), r["subject"], r["body"])
              for r in json.loads((folder / "drafts.json").read_text())]
    sends = [Send(r["send_id"], r["sender_id"], r["contact_id"],
                  datetime.fromisoformat(r["sent_at"]), r["stage"], r["subject"], r["body"])
             for r in json.loads((folder / "sends.json").read_text())]
    meta = json.loads((folder / "meta.json").read_text())
    return drafts, sends, date.fromisoformat(meta["as_of"])


def evaluate(drafts: List[Draft], sends: List[Send]) -> List[Pair]:
    """Pair every send with its round's draft and attach metrics + compose time."""
    pairs = pair_sends(drafts, sends)
    gaps = compose_seconds(sends)
    for p in pairs:
        p.metrics = compare(p.draft.body, p.send.body)
        p.compose_seconds = gaps.get(p.send.send_id)
    return pairs
