# Architecture

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart TD
    subgraph IN["Inputs"]
      GW["Send copied<br/>to shared<br/>inbox"] --> PS["Apps Script<br/>pings each<br/>minute"] --> WH["Read the<br/>message<br/>(Gmail)"]
      NL["Nightly<br/>catch-up<br/>sweep"] --> S
      WH --> S["The send:<br/>who, when,<br/>the text"]
      D["The draft:<br/>who, round,<br/>draft text"]
    end
    D --> PR["Match send<br/>to its round"]
    S --> PR
    PR --> PAIR["Send and<br/>its draft"]
    PAIR --> NM["Clean up<br/>both texts"]
    NM --> MT["Compare word<br/>by word"]
    S --> TM["Time spent<br/>writing"]
    MT --> AG["Totals per<br/>period"]
    TM --> AG
    AG --> MTD["Month so far<br/>vs last<br/>month"]
    MT --> SR["Post report<br/>(Slack)"]
    PAIR --> LP["Suggest new<br/>rules<br/>(Claude)"]
    LP --> BC["Judge each<br/>rule against<br/>past sends"]
    BC --> DC{"Passes the<br/>checks?"}
    DC -->|"yes"| AP["Apply up to<br/>two rules"]
    DC -->|"no"| RJ["Rejected"]
    AP --> ST[("Save rules<br/>and log<br/>(Supabase)")]
```

## Data flow

1. **Inputs.** Drafts (one or more per suggestion round) and sends (first outreach and follow-ups). In production these come from the suggestion log and the outreach ledger; here they are sample files in `data/sample/`. In production a send is spotted when the sender copies the shared inbox: a Google Apps Script there pings the system with each new message ID every minute, and a nightly sweep catches the rest. The Pub/Sub watch in this repo's Gmail adapter is built in production but not switched on.
2. **Match send to its round.** For each sender and contact, the suggestion dates split time into rounds, each running until the next suggestion. The earliest first outreach in a round is that round's send. Its draft is the newest one from that round written before the send. Follow-ups never pair: they were not written from the draft.
3. **Clean up both texts.** Link leftovers, quoted history, the signature block (the closing and name are kept) and extra spacing are removed from both sides.
4. **Compare word by word.** Words kept = matched words out of the draft's words. Words added = unmatched words out of the send's words. A draft counts as used when enough of it is kept, and each pair is sorted into a rewrite class.
5. **Time spent writing.** The gap since the same sender's previous send, only inside one sitting (same day, gap up to an example 120 minutes). The first send of a sitting has no measurable time.
6. **Totals per period, and month so far vs last month.** Per period: typical writing time, average words kept, average words added, reach rate (rounds in the period that got a send). Month to date is compared with the same days of last month, trimmed to that month's length.
7. **Suggest, judge and apply rules.** Claude suggests candidate rules, each marked as general or specific to one contact. Only general ones are judged against the sender's last 10–20 sends. The checks decide which pass; at most two pass per email. Applying them skips duplicates and replaces only exact matches, and the change log records what was added and replaced so one change can be undone exactly.

## Interfaces

| Interface | Mock (default) | Real (optional) |
|---|---|---|
| Send detection | `FixtureSendSource` | `GmailSendSource` (`users.watch`, `history.list`, nightly sweep), `GOOGLE_OAUTH_ACCESS_TOKEN`, `GMAIL_PUSH_TOPIC`. Production's live path is the shared-inbox Apps Script ping instead of the watch |
| `RuleProposer.propose(draft, sent, rules)` | `MockProposer`: detects greeting, sign-off, em dash, length and renamed-company edits | `ClaudeProposer` (Claude Sonnet), `ANTHROPIC_API_KEY` |
| `RuleJudge.judge(rule, past_send)` | `MockJudge`: checks the rule's feature on the past send | `ClaudeJudge` (Claude Sonnet) |
| Send report | `ConsoleReporter` | `SlackReporter` (`chat.postMessage`), `SLACK_BOT_TOKEN`, `SLACK_CHANNEL_ID` |
| Storage | `RuleStore(":memory:")` | SQLite file here; Supabase Postgres in production |

Prompts in `llm.py` are short examples, not the production prompts.
