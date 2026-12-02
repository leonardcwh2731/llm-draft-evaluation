# Architecture

```mermaid
flowchart TD
    subgraph Inputs
      GW["Gmail API<br/>users.watch SENT"] --> PS["Google Cloud Pub/Sub<br/>push"] --> WH[Webhook<br/>adapters/gmail.py]
      NL["Nightly Outreach<br/>Ledger sweep<br/>Gmail API"] --> S
      WH --> S["Send<br/>sender, contact,<br/>sent_at, stage, body"]
      D["Draft<br/>sender, contact,<br/>round_date,<br/>drafted_at, body"]
    end
    D --> PR[pairing.pair_sends]
    S --> PR
    PR --> PAIR["Pair<br/>send + its round's<br/>draft"]
    PAIR --> NM["normalize.written_copy"]
    NM --> MT[metrics.compare]
    S --> TM["timing.compose_seconds"]
    MT --> AG["aggregate.window_stats"]
    TM --> AG
    AG --> MTD["aggregate.mtd_progress"]
    MT --> SR[Slack send report<br/>adapters/slack.py]
    PAIR --> LP["Claude Sonnet<br/>RuleProposer<br/>adapters/anthropic_claude.py"]
    LP --> BC["learning.count_verdicts<br/>llm.RuleJudge per<br/>past send"]
    BC --> DC[learning.decide]
    DC --> AP[learning.apply_rules]
    AP --> ST[("store.RuleStore<br/>Supabase Postgres in<br/>prod, SQLite here")]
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
| Send detection | `FixtureSendSource` | `GmailSendSource` (`users.watch`, `history.list`, nightly sweep), `GOOGLE_OAUTH_ACCESS_TOKEN`, `GMAIL_PUSH_TOPIC` |
| `RuleProposer.propose(draft, sent, rules)` | `MockProposer`: detects greeting, sign-off, em dash, length and renamed-company edits | `ClaudeProposer` (Claude Sonnet), `ANTHROPIC_API_KEY` |
| `RuleJudge.judge(rule, past_send)` | `MockJudge`: checks the rule's feature on the past send | `ClaudeJudge` (Claude Sonnet) |
| Send report | `ConsoleReporter` | `SlackReporter` (`chat.postMessage`), `SLACK_BOT_TOKEN`, `SLACK_CHANNEL_ID` |
| Storage | `RuleStore(":memory:")` | SQLite file here; Supabase Postgres in production |

Prompts in `llm.py` are short examples, not the production prompts.
