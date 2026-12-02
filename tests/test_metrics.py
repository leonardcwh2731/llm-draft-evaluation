from datetime import datetime, timedelta

from draft_eval.metrics import added_pct, compare, kept_pct, rewrite_class
from draft_eval.timing import compose_seconds

DRAFT = "one two three four five six seven eight nine ten"


def test_adding_a_paragraph_does_not_reduce_kept():
    sent = DRAFT + " eleven twelve thirteen fourteen fifteen"
    assert kept_pct(DRAFT, sent) == 100.0
    assert added_pct(DRAFT, sent) == round(100 * 5 / 15, 1)


def test_cutting_reduces_kept_not_added():
    sent = "one two three four five"
    assert kept_pct(DRAFT, sent) == 50.0
    assert added_pct(DRAFT, sent) == 0.0


def test_identical_and_empty_edges():
    assert (kept_pct(DRAFT, DRAFT), added_pct(DRAFT, DRAFT)) == (100.0, 0.0)
    assert kept_pct("", "anything") == 0.0
    assert added_pct(DRAFT, "") == 0.0


def test_rewrite_classes():
    assert rewrite_class(98, 2) == "sent_as_is"
    assert rewrite_class(98, 30) == "light_edit"
    assert rewrite_class(40, 60) == "heavy_edit"
    assert rewrite_class(10, 90) == "rewritten"


def test_compare_ignores_signature_quotes_and_links():
    draft = "Hi Sam,\n\nSee the reel.\n\nBest,\nAl"
    sent = ("Hi Sam,\n\nSee the reel <https://example.com/r>.\n\nBest,\nAl\n--\nAl Smith\n"
            "On Mon, Jan 5, 2026 at 1:00 PM Sam <s@example.com> wrote:\n> old")
    m = compare(draft, sent)
    assert m["kept_pct"] == 100.0 and m["added_pct"] == 0.0 and m["used"]


def test_compose_time_within_sitting_only(mk_send):
    t = datetime(2026, 11, 2, 14)
    a = mk_send(t)
    b = mk_send(t + timedelta(minutes=6))
    c = mk_send(t + timedelta(minutes=6 + 121))   # gap too long: new sitting
    d = mk_send(t + timedelta(days=1))             # next day
    gaps = compose_seconds([d, c, b, a])
    assert gaps[a.send_id] is None and gaps[b.send_id] == 360.0
    assert gaps[c.send_id] is None and gaps[d.send_id] is None
