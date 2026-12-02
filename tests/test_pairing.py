from datetime import date, datetime

from draft_eval.models import FOLLOW_UP
from draft_eval.pairing import draft_for_send, pair_by_contact_only, pair_sends, send_for_round


def test_send_belongs_to_the_round_it_falls_in(mk_draft, mk_send):
    jul, octo = date(2026, 7, 14), date(2026, 10, 7)
    drafts = [mk_draft(jul, body="Hi Sam,\n\nJuly topic about a film.\n\nBest,\nAl"),
              mk_draft(octo, body="Hi Sam,\n\nOctober topic about news.\n\nBest,\nAl")]
    s_jul = mk_send(datetime(2026, 7, 15, 9))
    s_oct = mk_send(datetime(2026, 10, 7, 13), body=drafts[1].body)
    pairs = pair_sends(drafts, [s_jul, s_oct])
    assert [(p.send.send_id, p.round_date) for p in pairs] == [(s_jul.send_id, jul),
                                                                 (s_oct.send_id, octo)]


def test_earliest_initial_send_in_round_wins_and_followups_ignored(mk_send):
    rd = date(2026, 10, 1)
    early = mk_send(datetime(2026, 10, 2, 9))
    later = mk_send(datetime(2026, 10, 3, 9))
    fu = mk_send(datetime(2026, 10, 1, 8), stage=FOLLOW_UP)
    assert send_for_round([later, fu, early], rd, [rd]) is early


def test_send_on_next_round_day_belongs_to_next_round(mk_send):
    r1, r2 = date(2026, 10, 1), date(2026, 10, 20)
    s = mk_send(datetime(2026, 10, 20, 9))
    assert send_for_round([s], r1, [r1, r2]) is None
    assert send_for_round([s], r2, [r1, r2]) is s


def test_send_before_round_is_not_paired(mk_send):
    s = mk_send(datetime(2026, 9, 30, 23))
    assert send_for_round([s], date(2026, 10, 1), [date(2026, 10, 1)]) is None


def test_newest_draft_on_or_before_send(mk_draft, mk_send):
    rd = date(2026, 10, 1)
    v1, v2, late = mk_draft(rd, 7), mk_draft(rd, 9), mk_draft(rd, 23)
    send = mk_send(datetime(2026, 10, 1, 12))
    assert draft_for_send([v1, late, v2], send, rd) is v2


def test_naive_contact_pairing_picks_the_wrong_draft(mk_draft, mk_send):
    jul, octo = date(2026, 7, 14), date(2026, 10, 7)
    drafts = [mk_draft(jul), mk_draft(octo)]
    s = mk_send(datetime(2026, 10, 7, 13))
    assert pair_by_contact_only(drafts, [s])[0].round_date == jul
    assert pair_sends(drafts, [s])[0].round_date == octo
