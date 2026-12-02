from datetime import date

from draft_eval.aggregate import PROGRESSING, STALLING, mtd_windows, overall, verdict


def test_mtd_compares_same_days_and_clamps_short_month():
    cur, prev = mtd_windows(date(2026, 11, 18))
    assert cur == (date(2026, 11, 1), date(2026, 11, 18))
    assert prev == (date(2026, 10, 1), date(2026, 10, 18))
    _, prev = mtd_windows(date(2026, 3, 31))
    assert prev == (date(2026, 2, 1), date(2026, 2, 28))


def test_verdict_any_improvement_progresses_level_stalls():
    assert verdict("used", 80.1, 80.0) == PROGRESSING
    assert verdict("used", 80.0, 80.0) == STALLING
    assert verdict("added", 19.0, 25.0) == PROGRESSING   # lower is better
    assert verdict("time", 330, 300) == STALLING
    assert verdict("rate", None, 50) is None


def _m(key, v, cur):
    return {"key": key, "verdict": v, "current": cur}


def test_overall_majority():
    ms = [_m("used", PROGRESSING, 90), _m("added", PROGRESSING, 10), _m("time", STALLING, 400)]
    assert overall(ms) == PROGRESSING
    assert overall([_m("used", None, None)]) is None


def test_tie_progresses_only_if_stalling_measures_are_within_kpi():
    within = [_m("used", PROGRESSING, 85), _m("time", STALLING, 280)]
    outside = [_m("used", PROGRESSING, 85), _m("time", STALLING, 420)]
    assert overall(within) == PROGRESSING
    assert overall(outside) == STALLING
