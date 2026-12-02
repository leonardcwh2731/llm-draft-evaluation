# LLM Draft Evaluation: know how much of each AI-written email was really used

> Part of Relationship Digest, a system I built and run in production for B2B creative agencies. See the [hub repo](https://github.com/leonardcwh2731/relationship-digest).

![ci](https://github.com/leonardcwh2731/llm-draft-evaluation/actions/workflows/ci.yml/badge.svg)

## The problem

You can't improve AI-written outreach you don't measure. "The client sent it" does not say how much they rewrote first. A send can be compared against the wrong draft, which makes the numbers lie. And turning one client edit into a permanent writing rule overfits to a single email.

## What this does

- **Pairs** every real send with the draft from its own suggestion round, so a contact suggested twice is never scored against the old draft.
- **Strips** what the sender did not write for this contact: quoted history, signature blocks, `<https://...>` link artifacts, extra whitespace.
- **Measures** each pair: words kept (% of the draft), client-added words (% of the send), used or not, rewrite class, and time to send.
- **Compares** month to date with the same days last month and gives a plain verdict per metric: progressing or stalling.
- **Learns** writing rules from a send only after checking them against the sender's last 10–20 sends, and logs every change so it can be reverted.

## How it works

```mermaid
flowchart LR
    G[Gmail API<br/>users.watch on SENT] --> PS[Google Cloud Pub/Sub] --> W[Webhook]
    NL["Nightly Outreach<br/>Ledger<br/>Gmail API sweep"] --> S
    W --> S[Real sends]
    D[AI drafts<br/>per suggestion round] --> P[Round pairing]
    S --> P
    P --> N[Normalise text]
    N --> M["Per-pair metrics<br/>kept % / added % /<br/>class"]
    S --> T[Time to send<br/>gap within a sitting]
    M --> A[Period aggregates]
    T --> A
    A --> V["Month-to-date<br/>verdict<br/>progressing /<br/>stalling"]
    M --> SL[Send report<br/>to Slack]
    M --> L["Claude Sonnet<br/>proposes<br/>candidate rules"]
    L --> B{Bias check<br/>last 10-20 sends}
    B -- passes --> R[("Rule store + change<br/>log<br/>Supabase Postgres in<br/>prod, SQLite here")]
    B -- fails --> X["Rejected, with<br/>reason"]
    R -. revert .-> R
```

0. **Detect sends.** Gmail `users.watch` on the SENT label publishes to Google Cloud Pub/Sub, which pushes to a webhook; the webhook reads the new messages through the Gmail API. A nightly Outreach Ledger sweep over the Gmail API catches anything the push missed.
1. **Pair.** A send belongs to the round it falls in: the earliest initial outreach on or after the suggestion date and before the contact's next suggestion. Inside that round, the draft is the newest one written on or before the send.
2. **Normalise and measure.** Both sides are cleaned the same way, then compared word by word. Kept % uses the draft as the denominator (adding a paragraph does not count against the draft). Added % uses the send.
3. **Aggregate.** Four measures per window: compose time, draft used, client-added words, reach rate. A measure is *progressing* if it is better than last month by any amount, *stalling* otherwise. The overall verdict is the majority; a tie is broken by whether the stalling measures are still inside their KPI.
4. **Report.** Each send's metrics and rule decisions are posted to Slack.
5. **Learn carefully.** Claude Sonnet proposes up to a few rules from one pair. Each rule is judged, email by email, against the sender's recent sends; the code counts the verdicts. Contact-specific edits are never generalised. At most two rules change per email.

More in [docs/architecture.md](docs/architecture.md).

## Results in production

- 290+ real sends compared against their AI drafts.
- One contact was suggested in two rounds months apart. The later send was compared against the earlier draft and read as a 72% rewrite. It was a light edit. Round pairing fixed it, and the same check now runs on every pair.

## Run it in 2 minutes

```bash
pip install -e .
python examples/run_demo.py
```

No API keys needed: Gmail, Claude and Slack all have mock adapters that are the default. Real adapters live in `src/draft_eval/adapters/` (`gmail.py`, `anthropic_claude.py`, `slack.py`) and read keys from env (see `.env.example`); tests never call them. Sample output (synthetic data, trimmed):

```text
== 1. Pairing ============================================================
124 drafts, 87 sends (75 initial outreach)
75 sends paired with the draft from their own suggestion round

Contact c-093 was suggested on 2026-07-14 and again on 2026-10-07.
  Send on 2026-10-07 vs FIRST draft  : kept 11.8%  -> reads as 'rewritten'
  Send on 2026-10-07 vs ITS round  : kept 93.9%  -> 'light_edit'
  (round 2026-10-07 had a draft regenerated after the send; ignored)

== 5. Month to date vs the same days last month ==========================
Nov 01-18 vs Oct 01-18
  compose time     7m00s vs     5m00s  stalling    outside KPI
  draft used       93.8% vs     78.6%  progressing within KPI
  client-added     10.4% vs     37.1%  progressing within KPI
  reach rate       83.3% vs     68.0%  progressing within KPI
  overall: PROGRESSING

== 6. Learning rules from one send, checked against history ==============

Sender A, send s-0086, bias sample = 20 past sends
  [ACCEPT] Open with 'Hey <first name>,'
           20 of 20 past sends support it, 0 contradict
  [reject] Sign off with 'Cheers,'
           19 of 20 past sends support it, 0 contradict; over the 2-changes-per-email cap
  [ACCEPT] Do not use em dashes
           20 of 20 past sends support it, 0 contradict
  [reject] Keep the body under 20 words
           1 of 20 past sends support it, 19 contradict: not a habit yet (needs 6)
  [reject] Refer to the company as Harbor Group
           specific to this contact: a data fix, never a writing rule

Sender B, send s-0087, bias sample = 11 past sends
  [reject] Open with 'Hey <first name>,'
           1 of 11 past sends support it, 10 contradict: not a habit yet (needs 5)

== 8. Change log and revert ==============================================
change #1 from send s-0086 added ["Open with 'Hey <first name>,'", 'Do not use em dashes']
revert #1 -> rules now: (none)
```

Regenerate the fixtures with `python scripts/make_sample_data.py` (Faker, fixed seed). Run the tests with `pytest -q`.

## Design decisions

- **Pair by suggestion round, not by contact.** Costs a little bookkeeping per round; without it a re-suggested contact silently reports a rewrite that never happened. [Details](docs/decisions.md#1-pair-by-suggestion-round)
- **Two denominators: kept % of the draft, added % of the send.** They do not sum to 100, which surprises people, but each answers exactly one question. [Details](docs/decisions.md#2-kept-and-added-use-different-denominators)
- **The model judges, the code counts.** A rule needs a real habit in the sender's history before it changes anything, so learning is slow on purpose. [Details](docs/decisions.md#4-bias-check-before-any-rule-change)

## What I'd do next

- Weight the bias sample by recency, so a sender who changed style last month is not held to last year's habits.
- Add a "removed %" view per paragraph to show which part of the draft (opening, hook, ask) gets cut most.
- Track rules after acceptance: did drafts written under a new rule get kept more?

## Stack

- **Gmail API** (`users.watch`, history, messages) + **Google Cloud Pub/Sub** push for real-time send detection; nightly Outreach Ledger sweep over the Gmail API
- **Claude Sonnet** (Anthropic API) to propose and judge writing rules
- **Slack** Web API for per-send reports
- **Supabase Postgres** in production; SQLite in this repo
- Python 3.9+ (`difflib`, `sqlite3`), pytest, ruff, Faker, GitHub Actions, gitleaks
