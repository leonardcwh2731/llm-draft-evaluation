# Design decisions

## 1. Pair by suggestion round

**Decision.** A send is matched to the round it falls in (on or after the suggestion, before the next suggestion), then to the newest draft of that round written before the send.

**Why.** Contacts come back into the pool after a cooldown, so the same person can be suggested months apart. Pairing by contact compared a later send with an earlier draft about something else and reported a heavy rewrite.

**Trade-off.** Needs every suggestion date per contact, not just the latest. A send that falls outside any round is left unpaired rather than guessed.

## 2. Kept and added use different denominators

**Decision.** Kept % divides by the draft's words. Added % divides by the send's words.

**Why.** "How much of our draft survived?" can only be answered against the draft: a sender who keeps every word and adds a paragraph kept 100%. A symmetric similarity score would mark that as a partial rewrite. Added words can only exist in the send, so the send is their base.

**Trade-off.** The two numbers do not sum to 100, which needs one line of explanation on any dashboard.

## 3. Progressing if better by any amount

**Decision.** Month to date vs the same days last month. Better by any amount is progressing; level or worse is stalling. Overall is the majority; a tie is progressing only if every stalling measure is still inside its KPI.

**Why.** A tolerance band (for example ±5 points) produced verdicts that disagreed with the visible arrow: a measure that improved read "stalling". Two words and no band are easy to trust.

**Trade-off.** Small samples can flip a verdict. The counts are shown next to the verdict so the reader can judge.

## 4. Bias check before any rule change

**Decision.** A candidate rule changes the sender's rules only if: it is generalisable; the sender has at least 10 recent sends on record (up to 20 are checked); at least max(5, 30% of the sample) support it; at least 80% of the sends it applies to agree; and no more than two rules change from one email. The model gives a verdict per email; the code counts.

**Why.** One email is an anecdote. A sender may shorten one note because of context the model cannot see. Checking against their own history separates a habit from a one-off.

**Trade-off.** Learning is slow for new senders and may miss a real style change for a few weeks. Thresholds here are example values.

## 5. Every change is logged and revertible

**Decision.** The store logs the rules each change added and replaced. `revert(change_id)` removes those additions and restores the replaced rules, without touching later changes.

**Why.** Rules drive every future draft. A wrong rule must be cheap to undo and easy to audit.

**Trade-off.** Revert is per change, not a snapshot restore, so two changes that touch the same rule must be reverted newest first.

## 6. Mock adapters by default

**Decision.** The LLM sits behind two small protocols. The mock is deterministic and runs the full flow with no keys.

**Why.** Tests and the demo should never depend on network or model drift. The gate logic, which is what matters, is tested on fixed inputs.

**Trade-off.** The mock proposer only knows a few edit types; the real proposer is needed for open-ended differences.
