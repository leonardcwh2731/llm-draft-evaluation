# Architecture

```mermaid
flowchart TD
    subgraph Inputs
      D[Draft<br/>sender, contact, round_date, drafted_at, body]
      S[Send<br/>sender, contact, sent_at, stage, body]
    end
    D --> PR[pairing.pair_sends]
    S --> PR
    PR --> PAIR[Pair<br/>send + its round's draft]
    PAIR --> NM[normalize.written_copy]
    NM --> MT[metrics.compare]
    S --> TM[timing.compose_seconds]
    MT --> AG[aggregate.window_stats]
    TM --> AG
    AG --> MTD[aggregate.mtd_progress]
    PAIR --> LP[llm.RuleProposer]
    LP --> BC[learning.count_verdicts<br/>llm.RuleJudge per past send]
    BC --> DC[learning.decide]
    DC --> AP[learning.apply_rules]
    AP --> ST[(store.RuleStore<br/>SQLite rules + changes)]
```

## Data flow

1. **Inputs.** `Draft` rows (one or more per suggestion round) and `Send` rows (initial outreach and follow-ups). In production these come from the suggestion log and the outreach ledger; here they are JSON fixtures in `data/sample/`.
2. **Pairing** (`pairing.py`). For each (sender, contact), the sorted round dates define windows `[round_date, next_round_date)`. The earliest initial outreach in a window is the round's send. The draft is the newest one of that round with `drafted_at <= sent_at`. Follow-ups never pair: they were not written from the draft.
3. **Normalisation** (`normalize.py`). `<https://...>` artifacts, quoted history, signature block (closing and name are kept) and extra whitespace are removed from both sides.
4. **Metrics** (`metrics.py`). Word-level `difflib` matching. `kept_pct` = matched / draft words. `added_pct` = unmatched / send words. `used` = kept at or above an example threshold. A rewrite class buckets the pair.
5. **Time to send** (`timing.py`). Gap since the same sender's previous send, only inside one sitting (same day, gap up to an example 120 minutes). The first send of a sitting has no measurable time.
6. **Aggregates and verdict** (`aggregate.py`). Per window: median compose time, mean kept %, mean added %, reach rate (rounds in the window that got a send). Month to date is compared with the same days of last month, clamped to that month's length.
7. **Rule learning** (`llm.py`, `learning.py`, `store.py`). Proposer returns candidate rules with a scope. Only `generalizable` candidates are judged against the sender's last 10–20 sends. `decide` applies the gates; at most two pass per email; `apply_rules` dedupes and replaces only exact matches; the store logs what was added and replaced so `revert` undoes exactly one change.

## Interfaces

| Interface | Mock (default) | Real (optional) |
|---|---|---|
| `RuleProposer.propose(draft, sent, rules)` | `MockProposer`: detects greeting, sign-off, em dash, length and renamed-company edits | `AnthropicProposer`, needs `ANTHROPIC_API_KEY` |
| `RuleJudge.judge(rule, past_send)` | `MockJudge`: checks the rule's feature on the past send | `AnthropicJudge` |
| Storage | `RuleStore(":memory:")` | `RuleStore("rules.db")` (SQLite file) |

Prompts in `llm.py` are short examples, not the production prompts.
