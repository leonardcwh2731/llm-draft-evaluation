"""End-to-end demo on synthetic fixtures. No API keys needed.

Run: python examples/run_demo.py
"""
from __future__ import annotations

from pathlib import Path

from draft_eval.adapters.slack import ConsoleReporter, format_send_report
from draft_eval.aggregate import months, mtd_progress, window_stats
from draft_eval.learning import learn_from_send
from draft_eval.llm import default_adapters
from draft_eval.metrics import compare
from draft_eval.normalize import written_copy
from draft_eval.pairing import pair_by_contact_only
from draft_eval.pipeline import evaluate, load_sample
from draft_eval.store import RuleStore

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"
LABEL = {"sender-a": "Sender A", "sender-b": "Sender B"}


def _pct(x):
    return "   -" if x is None else f"{x:5.1f}%"


def _secs(x):
    return "   -" if x is None else f"{int(x // 60)}m{int(x % 60):02d}s"


def header(title: str) -> None:
    print(f"\n== {title} " + "=" * max(0, 70 - len(title)))


def main() -> None:
    drafts, sends, today = load_sample(SAMPLE)
    pairs = evaluate(drafts, sends)
    initial = sum(1 for s in sends if s.stage == "initial_outreach")
    header("1. Pairing")
    print(f"{len(drafts)} drafts, {len(sends)} sends ({initial} initial outreach)")
    print(f"{len(pairs)} sends paired with the draft from their own suggestion round")

    by_id = {p.send.send_id: p for p in pairs}
    for naive in pair_by_contact_only(drafts, sends):
        right = by_id.get(naive.send.send_id)
        if right and right.round_date != naive.round_date:
            wrong = compare(naive.draft.body, naive.send.body)
            print(f"\nContact {naive.send.contact_id} was suggested on {naive.round_date} and "
                  f"again on {right.round_date}.")
            print(f"  Send on {naive.send.sent_at:%Y-%m-%d} vs FIRST draft  : kept "
                  f"{wrong['kept_pct']:.1f}%  -> reads as '{wrong['rewrite_class']}'")
            print(f"  Send on {right.send.sent_at:%Y-%m-%d} vs ITS round  : kept "
                  f"{right.metrics['kept_pct']:.1f}%  -> '{right.metrics['rewrite_class']}'")
            print(f"  (round {right.round_date} had a draft regenerated after the send; ignored)")
            break

    header("2. Normalisation: what the sender actually wrote")
    sample = next(p for p in pairs if "wrote:" in p.send.body and "--" in p.send.body)
    raw_lines = sample.send.body.count("\n") + 1
    clean = written_copy(sample.send.body)
    print(f"raw send: {raw_lines} lines (signature + quoted history) -> written copy:")
    print("  " + clean.replace("\n", "\n  "))

    header("3. Latest pairs")
    print(f"{'sent':<17}{'sender':<10}{'kept':>8}{'added':>8}  "
          f"{'used':<6}{'class':<12}{'compose':>8}")
    for p in pairs[-8:]:
        m = p.metrics
        print(f"{p.send.sent_at:%Y-%m-%d %H:%M}  {LABEL[p.send.sender_id]:<10}"
              f"{_pct(m['kept_pct']):>8}{_pct(m['added_pct']):>8}  "
              f"{'yes' if m['used'] else 'no':<6}{m['rewrite_class']:<12}"
              f"{_secs(p.compose_seconds):>8}")

    header("4. Per month")
    print(f"{'month':<9}{'pairs':>6}{'used':>8}{'added':>8}{'reach':>8}{'compose':>9}  classes")
    for w in months(pairs):
        s = window_stats(pairs, drafts, w)
        cls = ", ".join(f"{k} {v}" for k, v in sorted(s["classes"].items()))
        print(f"{w[0]:%Y-%m}  {s['pairs']:>6}{_pct(s['used']):>8}{_pct(s['added']):>8}"
              f"{_pct(s['rate']):>8}{_secs(s['time']):>9}  {cls}")

    header("5. Month to date vs the same days last month")
    mtd = mtd_progress(pairs, drafts, today)
    (cs, ce), (ps, pe) = mtd["current"], mtd["previous"]
    print(f"{cs:%b %d}-{ce:%d} vs {ps:%b %d}-{pe:%d}")
    names = {"time": "compose time", "used": "draft used", "added": "client-added",
             "rate": "reach rate"}
    for m in mtd["measures"]:
        fmt = _secs if m["key"] == "time" else _pct
        kpi = {True: "within KPI", False: "outside KPI", None: ""}[m["within_kpi"]]
        print(f"  {names[m['key']]:<13}{fmt(m['current']):>9} vs {fmt(m['previous']):>9}  "
              f"{(m['verdict'] or 'no data'):<12}{kpi}")
    print(f"  overall: {mtd['overall'].upper()}")

    header("6. Learning rules from one send, checked against history")
    proposer, judge = default_adapters()
    store = RuleStore()
    reports = {}
    for sender in ("sender-a", "sender-b"):
        latest = [p for p in pairs if p.send.sender_id == sender][-1]
        rep = learn_from_send(latest, sends, store, proposer, judge)
        reports[sender] = rep
        print(f"\n{LABEL[sender]}, send {rep.send_id}, bias sample = {rep.sample_size} past sends")
        for d in rep.decisions:
            mark = "ACCEPT" if d.accepted else "reject"
            print(f"  [{mark}] {d.candidate.rule}")
            print(f"           {d.reason}")
        print(f"  rules now: {store.rules(sender) or '(none)'}")

    header("7. Send report (posted to Slack in production; printed here)")
    latest_a = [p for p in pairs if p.send.sender_id == "sender-a"][-1]
    ConsoleReporter().post(format_send_report(latest_a, reports["sender-a"]))

    change = reports["sender-a"].change_id
    if change is not None:
        header("8. Change log and revert")
        rec = store.change(change)
        print(f"change #{rec['id']} from send {rec['send_id']} added {rec['added']}")
        print(f"revert #{change} -> rules now: {store.revert(change) or '(none)'}")


if __name__ == "__main__":
    main()
