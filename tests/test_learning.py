from datetime import date, datetime, timedelta

from draft_eval.learning import (
    MAX_CHANGES_PER_EMAIL,
    apply_rules,
    decide,
    learn_from_send,
    past_sample,
)
from draft_eval.llm import (
    CONDITIONAL,
    CONTACT_SPECIFIC,
    GENERALIZABLE,
    CandidateRule,
    MockJudge,
    MockProposer,
    _last_json,
)
from draft_eval.models import Pair
from draft_eval.store import RuleStore

GEN = CandidateRule("Sign off with 'Cheers,'", GENERALIZABLE)


def test_contact_specific_and_conditional_never_generalised():
    full = {"support": 20, "contradict": 0}
    assert not decide(CandidateRule("Call them Pat", CONTACT_SPECIFIC), full, 20)[0]
    assert not decide(CandidateRule("Ask about kids", CONDITIONAL), full, 20)[0]


def test_needs_ten_past_sends():
    ok, reason = decide(GEN, {"support": 9, "contradict": 0}, 9)
    assert not ok and "need 10" in reason


def test_support_floor_is_max_of_five_and_thirty_percent():
    assert not decide(GEN, {"support": 5, "contradict": 0}, 20)[0]   # needs 6 at n=20
    assert decide(GEN, {"support": 6, "contradict": 0}, 20)[0]
    assert not decide(GEN, {"support": 4, "contradict": 0}, 10)[0]   # needs 5 at n=10
    assert decide(GEN, {"support": 5, "contradict": 0}, 10)[0]


def test_mixed_history_rejected():
    ok, reason = decide(GEN, {"support": 15, "contradict": 5}, 20)   # 75% < 80%
    assert not ok and "mixed" in reason
    assert decide(GEN, {"support": 16, "contradict": 4}, 20)[0]


def test_apply_skips_duplicates_and_replaces_exact_match():
    rules = ["Sign off with 'Best,'", "Keep it short"]
    new, added, replaced = apply_rules(rules, [
        CandidateRule("keep it SHORT", GENERALIZABLE),
        CandidateRule("Sign off with 'Cheers,'", GENERALIZABLE, action="replace",
                      replaces="Sign off with 'Best,'"),
        CandidateRule("No em dashes", GENERALIZABLE, action="replace", replaces="missing rule"),
    ])
    assert new == ["Sign off with 'Cheers,'", "Keep it short", "No em dashes"]
    assert added == ["No em dashes"]
    assert replaced == [{"old": "Sign off with 'Best,'", "new": "Sign off with 'Cheers,'"}]


def test_past_sample_is_earlier_sends_newest_first_capped(mk_send):
    t0 = datetime(2026, 9, 1, 9)
    hist = [mk_send(t0 + timedelta(days=i)) for i in range(25)]
    cur = hist[22]
    other = mk_send(t0, sender="s2")
    sample = past_sample(hist + [other], cur)
    assert len(sample) == 20 and sample[0] is hist[21]
    assert all(s.sent_at < cur.sent_at and s.sender_id == "s1" for s in sample)


def _history(mk_send, n):
    t0 = datetime(2026, 9, 1, 9)
    return [mk_send(t0 + timedelta(days=i),
                    body=f"Hey Sam,\n\nNote number {i} here.\n\nCheers,\nRiley") for i in range(n)]


def _pair(mk_draft, mk_send, at):
    draft = mk_draft(date(2026, 11, 18),
                     body="Hi Sam,\n\nGreat to see Harbor Labs grow — congrats.\n\nBest,\nRiley")
    send = mk_send(at, body="Hey Sam,\n\nGreat to see Harbor Group grow. Congrats.\n\n"
                            "Cheers,\nRiley")
    return Pair(send=send, draft=draft, round_date=draft.round_date), send


def test_learning_caps_changes_and_logs_revertible_change(mk_draft, mk_send):
    hist = _history(mk_send, 15)
    pair, send = _pair(mk_draft, mk_send, datetime(2026, 11, 18, 15))
    store = RuleStore()
    rep = learn_from_send(pair, hist + [send], store, MockProposer(), MockJudge())
    accepted = [d for d in rep.decisions if d.accepted]
    assert len(accepted) == MAX_CHANGES_PER_EMAIL
    assert any("cap" in d.reason for d in rep.decisions if not d.accepted)
    rename = [d for d in rep.decisions if d.candidate.scope == CONTACT_SPECIFIC]
    assert rename and not rename[0].accepted
    assert len(store.rules(send.sender_id)) == 2 and rep.change_id is not None
    assert store.revert(rep.change_id) == []
    assert store.change(rep.change_id)["reverted_at"] is not None


def test_thin_history_changes_nothing(mk_draft, mk_send):
    hist = _history(mk_send, 6)
    pair, send = _pair(mk_draft, mk_send, datetime(2026, 11, 18, 15))
    store = RuleStore()
    rep = learn_from_send(pair, hist + [send], store, MockProposer(), MockJudge())
    assert rep.change_id is None and store.rules(send.sender_id) == []
    assert all("need 10" in d.reason or "contact" in d.reason for d in rep.decisions)


def test_revert_restores_replaced_rule():
    store = RuleStore()
    store.set_rules("s1", ["Sign off with 'Cheers,'", "Keep it short"])
    cid = store.log_change("s1", "x", [], [{"old": "Sign off with 'Best,'",
                                            "new": "Sign off with 'Cheers,'"}], [])
    assert store.revert(cid) == ["Sign off with 'Best,'", "Keep it short"]


def test_last_json_takes_the_final_object():
    reply = 'First {"verdict": "support"} wait, actually {"verdict": "na"} done'
    assert _last_json(reply) == {"verdict": "na"}
    assert _last_json("no json") is None
