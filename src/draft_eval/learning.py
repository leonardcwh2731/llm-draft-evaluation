"""Turn one send's differences into rules, but only when the sender's history agrees.

One email is an anecdote. A rule is accepted only after it is checked, email by email,
against the sender's last 10-20 real sends:

  * sample of at least 10 past sends
  * support from at least max(5, 30% of the sample)
  * at least 80% agreement among the sends the rule applies to
  * at most 2 rule changes from any one email
  * a contact-specific or conditional edit is never generalised into a rule
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .llm import CONDITIONAL, GENERALIZABLE, CandidateRule, RuleJudge, RuleProposer
from .models import Pair, Send
from .store import RuleStore

# production values
SAMPLE_MIN = 10
SAMPLE_MAX = 20
MIN_SUPPORT_COUNT = 5
MIN_SUPPORT_SHARE = 0.3
MIN_AGREEMENT = 0.8
MAX_CHANGES_PER_EMAIL = 2


@dataclass
class Decision:
    """The outcome for one candidate rule, with the reason shown to the operator."""

    candidate: CandidateRule
    accepted: bool
    reason: str
    counts: Dict[str, int] = field(default_factory=dict)


@dataclass
class LearningReport:
    send_id: str
    sample_size: int
    decisions: List[Decision]
    added: List[str]
    replaced: List[dict]
    change_id: Optional[int]


def past_sample(sends: List[Send], current: Send) -> List[Send]:
    """The sender's most recent sends before ``current``, newest first, capped at SAMPLE_MAX."""
    earlier = [s for s in sends if s.sender_id == current.sender_id
               and s.sent_at < current.sent_at and s.send_id != current.send_id]
    earlier.sort(key=lambda s: s.sent_at, reverse=True)
    return earlier[:SAMPLE_MAX]


def count_verdicts(rule: CandidateRule, sample: List[Send], judge: RuleJudge) -> Dict[str, int]:
    """Ask the judge once per email and count the answers here."""
    counts = {"support": 0, "contradict": 0, "na": 0}
    for s in sample:
        v = judge.judge(rule, s.body)
        counts[v if v in counts else "na"] += 1
    return counts


def decide(candidate: CandidateRule, counts: Dict[str, int], sample_size: int) -> Tuple[bool, str]:
    """Pure gate: accept this rule? Returns (accepted, reason)."""
    if candidate.scope == CONDITIONAL:
        return False, "only right in some contexts, not a rule for every email"
    if candidate.scope != GENERALIZABLE:
        return False, "specific to this contact: a data fix, never a writing rule"
    if sample_size < SAMPLE_MIN:
        return False, f"only {sample_size} past sends on record, need {SAMPLE_MIN}"
    s, c = counts.get("support", 0), counts.get("contradict", 0)
    need = max(MIN_SUPPORT_COUNT, int(round(MIN_SUPPORT_SHARE * sample_size)))
    tally = f"{s} of {sample_size} past sends support it, {c} contradict"
    if s < need:
        return False, f"{tally}: not a habit yet (needs {need})"
    if (s + c) and s / (s + c) < MIN_AGREEMENT:
        return False, f"{tally}: history is mixed"
    return True, tally


def _norm(rule: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", rule.lower())


def apply_rules(rules: List[str], accepted: List[CandidateRule]) -> Tuple[List[str], List[str],
                                                                          List[dict]]:
    """Pure: (new_rules, added, replaced). Duplicates are skipped; a replace needs an exact
    match of an existing rule, otherwise it becomes an add."""
    final = list(rules)
    added: List[str] = []
    replaced: List[dict] = []
    for cand in accepted:
        new = cand.rule.strip()
        if _norm(new) in {_norm(r) for r in final}:
            continue
        old = cand.replaces.strip()
        if cand.action == "replace" and old in final:
            final[final.index(old)] = new
            replaced.append({"old": old, "new": new})
        else:
            final.append(new)
            added.append(new)
    return final, added, replaced


def learn_from_send(pair: Pair, all_sends: List[Send], store: RuleStore,
                    proposer: RuleProposer, judge: RuleJudge) -> LearningReport:
    """Propose rules from one pair, bias-check them, apply at most two, log the change."""
    sender = pair.send.sender_id
    existing = store.rules(sender)
    candidates = proposer.propose(pair.draft.body, pair.send.body, existing)
    sample = past_sample(all_sends, pair.send)
    decisions: List[Decision] = []
    for cand in candidates:
        counts = (count_verdicts(cand, sample, judge)
                  if cand.scope == GENERALIZABLE and len(sample) >= SAMPLE_MIN else {})
        ok, reason = decide(cand, counts, len(sample))
        decisions.append(Decision(cand, ok, reason, counts))

    passed = sorted((d for d in decisions if d.accepted),
                    key=lambda d: d.counts.get("support", 0), reverse=True)
    for d in passed[MAX_CHANGES_PER_EMAIL:]:
        d.accepted = False
        d.reason += f"; over the {MAX_CHANGES_PER_EMAIL}-changes-per-email cap"
    accepted = [d.candidate for d in passed[:MAX_CHANGES_PER_EMAIL]]

    final, added, replaced = apply_rules(existing, accepted)
    change_id = None
    if added or replaced:
        store.set_rules(sender, final)
        change_id = store.log_change(
            sender, pair.send.send_id, added, replaced,
            [{"rule": d.candidate.rule, "accepted": d.accepted, "reason": d.reason}
             for d in decisions])
    return LearningReport(pair.send.send_id, len(sample), decisions, added, replaced, change_id)
