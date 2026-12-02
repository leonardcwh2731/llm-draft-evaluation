from pathlib import Path

from draft_eval.aggregate import mtd_progress
from draft_eval.pipeline import evaluate, load_sample

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample"


def test_demo_fixtures_pair_and_aggregate():
    drafts, sends, today = load_sample(SAMPLE)
    pairs = evaluate(drafts, sends)
    assert pairs and all(0 <= p.metrics["kept_pct"] <= 100 for p in pairs)
    assert mtd_progress(pairs, drafts, today)["overall"] in ("progressing", "stalling")


def test_fixtures_hold_only_example_addresses():
    text = "".join(p.read_text() for p in SAMPLE.glob("*.json"))
    import re
    domains = set(re.findall(r"@([a-z0-9.-]+\.[a-z]+)", text))
    assert domains <= {"example.com"}
