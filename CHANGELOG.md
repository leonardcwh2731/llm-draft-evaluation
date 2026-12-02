# Changelog

Lessons from running this in production, anonymised.

## 2026-11-02: Pair each send with its own suggestion round
One contact was suggested in two rounds months apart. Their later send was compared against the earlier draft and read as a 72% rewrite; it was a light edit. Sends are now matched to the round they fall in, and to the newest draft written before the send.

## 2026-10-20: Any improvement counts as progressing
A tolerance band made an improving measure read "stalling" next to a green arrow. The verdict is now progressing for any move the right way, stalling otherwise.

## 2026-10-16: Break ties with the KPIs
With two measures up and two down, the overall verdict was always "stalling". A tie is now progressing when every stalling measure is still inside its KPI.

## 2026-10-14: Learn from real sends, but only after a bias check
Added rule learning from each real send. Learning from one email alone would overfit, so each candidate is checked against the sender's last 10–20 sends, the code counts the verdicts, contact-specific edits are never generalised, and at most two rules change per email. Every change is logged and revertible.

## 2026-10-14: Strip plain-text link artifacts
Plain-text email renders links as `anchor <https://...>`. The diff read those URLs as new copy and proposed a rule about raw links. They are now removed before comparing.

## 2026-09-15: Separate denominators for removed and added
Added words are measured against the send; removed words against the draft. A shared total made one of the two answer a question nobody asked.

## 2026-09-07: Kept % is a share of the draft
A symmetric similarity score counted the sender's additions against the draft: a client who kept every word and added a paragraph scored as a partial rewrite. Kept % now divides by the draft only.
