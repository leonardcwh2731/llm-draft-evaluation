"""Generate synthetic drafts and sends into data/sample/. Nothing here is real.

Run: python scripts/make_sample_data.py
Fixed seeds, so the output is identical on every run.
"""
from __future__ import annotations

import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from faker import Faker

SEED = 7
OUT = Path(__file__).resolve().parents[1] / "data" / "sample"
AS_OF = date(2026, 11, 18)

fake = Faker("en_US")
Faker.seed(SEED)
rng = random.Random(SEED)

SENDERS = {
    "sender-a": {"name": "Riley Moss", "agency": "Northwind Studio", "style": "casual"},
    "sender-b": {"name": "Jordan Hale", "agency": "Lumen Works", "style": "keeps_draft"},
}
PROJECTS = ["spring launch film", "product demo series", "brand refresh", "holiday spot",
            "social cutdowns", "launch event recap", "explainer video", "podcast trailer"]
ANCHORS = [
    "It has been a while since the {project} back in {year} — hope the team is doing well.",
    "I was thinking about the {project} we did together in {year} — still one of my favourites.",
    "Saw the news about {company} — congrats on the momentum this year.",
]
ASKS = [
    "We have been doing a lot of short-form work lately and I would love to show you a few "
    "pieces if you are planning anything for next quarter.",
    "Would you be open to a quick call in the next couple of weeks to catch up?",
    "If anything video-shaped is on your list for the new year, I would love to help.",
]
EXTRA = ("We just wrapped a campaign for a consumer brand that went really well, and the team "
         "is looking for the next project that gets us excited. Here's our latest reel "
         "<https://example.com/reel>.")

contacts: dict = {}
drafts: list = []
sends: list = []
_send_no = [0]


def contact(sender_id: str) -> str:
    cid = f"c-{len(contacts) + 1:03d}"
    first, last = fake.first_name(), fake.last_name()
    contacts[cid] = {"first": first, "last": last,
                     "email": f"{first}.{last}@example.com".lower(),
                     "company": f"{fake.last_name()} {rng.choice(['Studio', 'Labs', 'Group'])}",
                     "sender": sender_id}
    return cid


def draft_body(cid: str, sender_id: str, *, anchor: int = -1, ask: int = -1) -> str:
    c = contacts[cid]
    a = ANCHORS[anchor if anchor >= 0 else rng.randrange(len(ANCHORS))]
    a = a.format(project=rng.choice(PROJECTS), year=rng.choice([2021, 2022, 2023]),
                 company=c["company"])
    q = ASKS[ask if ask >= 0 else rng.randrange(len(ASKS))]
    name = SENDERS[sender_id]["name"].split()[0]
    return f"Hi {c['first']},\n\n{a}\n\n{q}\n\nBest,\n{name}"


def edit(body: str, sender_id: str, kind: str) -> str:
    """Make the body the sender actually sent from the draft."""
    lines = body.split("\n")
    greet, anchor, ask = lines[0], lines[2], lines[4]
    name = lines[-1]
    closing = "Best,"
    if SENDERS[sender_id]["style"] == "casual":
        greet = greet.replace("Hi ", "Hey ")
        closing = "Cheers,"
        anchor = anchor.replace(" — ", ". ")
        anchor = anchor[0] + anchor[1:].replace(". h", ". H").replace(". s", ". S")
    if kind == "trim":
        ask = ask.split(" and ")[0].rstrip(".") + "."
        anchor = anchor.split(".")[0] + "."
    elif kind == "add":
        ask = ask + "\n\n" + EXTRA
    elif kind == "rewrite":
        anchor = "Quick one: are you still running content at your end?"
        ask = "We should grab a coffee when you are next in town. My treat."
    return f"{greet}\n\n{anchor}\n\n{ask}\n\n{closing}\n{name}"


def wrap(body: str, cid: str, sender_id: str, *, quoted: bool, signature: bool) -> str:
    s = SENDERS[sender_id]
    if signature:
        body += f"\n--\n{s['name']}\nFounder, {s['agency']}\n+1 555 0100"
    if quoted:
        c = contacts[cid]
        body += (f"\n\nOn Tue, Mar 3, 2025 at 9:12 AM {c['first']} {c['last']} <{c['email']}> "
                 f"wrote:\n> Thanks again for everything on the shoot.\n> Talk soon")
    return body


def add_round(cid: str, sender_id: str, round_day: date, *, versions: int = 1,
              late_version: bool = False, anchor: int = -1, ask: int = -1) -> list:
    made = []
    for v in range(versions):
        made.append({"sender_id": sender_id, "contact_id": cid,
                     "round_date": round_day.isoformat(),
                     "drafted_at": datetime.combine(round_day, datetime.min.time())
                     .replace(hour=7 + 2 * v).isoformat(),
                     "subject": f"Catching up, {contacts[cid]['first']}",
                     "body": draft_body(cid, sender_id, anchor=anchor, ask=ask)})
    drafts.extend(made)
    if late_version:  # regenerated after the email went out: must never be paired
        drafts.append(dict(made[-1], drafted_at=datetime.combine(
            round_day, datetime.min.time()).replace(hour=23).isoformat(),
            body=draft_body(cid, sender_id)))
    return made


def add_send(cid: str, sender_id: str, at: datetime, body: str, stage: str) -> None:
    _send_no[0] += 1
    sends.append({"send_id": f"s-{_send_no[0]:04d}", "sender_id": sender_id, "contact_id": cid,
                  "sent_at": at.isoformat(), "stage": stage,
                  "subject": f"Catching up, {contacts[cid]['first']}", "body": body})


def weekdays(start: date, end: date) -> list:
    d, out = start, []
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def month_block(sender_id: str, days: list, kinds: list, gap_min: tuple, reach: float) -> None:
    """One suggestion round per day x 2 contacts; most get sent the same afternoon."""
    for day in days:
        t = datetime.combine(day, datetime.min.time()).replace(hour=14, minute=rng.randrange(30))
        for _ in range(2):
            cid = contact(sender_id)
            made = add_round(cid, sender_id, day, versions=rng.choice([1, 1, 2]))
            if rng.random() > reach:
                continue
            body = edit(made[-1]["body"], sender_id, rng.choice(kinds))
            body = wrap(body, cid, sender_id, quoted=rng.random() < 0.25,
                        signature=rng.random() < 0.6)
            add_send(cid, sender_id, t, body, "initial_outreach")
            if rng.random() < 0.2:
                add_send(cid, sender_id, t + timedelta(days=14), "Hey, bumping this up.",
                         "follow_up")
            t += timedelta(minutes=rng.randint(*gap_min))


def main() -> None:
    a, b = "sender-a", "sender-b"
    # Sender A: a long history (August-September) then the two compared months.
    month_block(a, weekdays(date(2026, 8, 17), date(2026, 9, 4)),
                ["light", "light", "add", "trim"], (5, 12), 0.9)
    month_block(a, weekdays(date(2026, 10, 1), date(2026, 10, 16)),
                ["light", "add", "trim", "rewrite"], (3, 9), 0.75)
    month_block(a, weekdays(date(2026, 11, 2), date(2026, 11, 17)),
                ["light", "light", "light", "add"], (4, 11), 0.85)
    # Sender B: a thin history that keeps drafts almost as written.
    month_block(b, weekdays(date(2026, 10, 19), date(2026, 10, 23)), ["light", "add"], (4, 8), 0.8)
    month_block(b, [date(2026, 11, 10), date(2026, 11, 12)], ["light", "light"], (4, 8), 1.0)

    # One contact suggested twice, months apart. Pairing by contact compares the
    # October send against the July draft.
    cid = contact(a)
    jul = add_round(cid, a, date(2026, 7, 14), anchor=0, ask=0)
    add_send(cid, a, datetime(2026, 7, 14, 15, 2), edit(jul[-1]["body"], a, "light"),
             "initial_outreach")
    octr = add_round(cid, a, date(2026, 10, 7), versions=2, late_version=True, anchor=2, ask=1)
    add_send(cid, a, datetime(2026, 10, 7, 13, 5),
             wrap(edit(octr[-1]["body"], a, "light"), cid, a, quoted=False, signature=True),
             "initial_outreach")

    # The send the learning demo reads: greeting, sign-off, em dash, length and a
    # corrected company name all change at once.
    cid = contact(a)
    contacts[cid]["company"] = "Harbor Labs"
    last = add_round(cid, a, date(2026, 11, 18), anchor=2, ask=0)
    body = edit(last[-1]["body"], a, "trim").replace("Harbor Labs", "Harbor Group")
    add_send(cid, a, datetime(2026, 11, 18, 15, 40), wrap(body, cid, a, quoted=False,
                                                         signature=True), "initial_outreach")
    cid = contact(b)
    last_b = add_round(cid, b, date(2026, 11, 18), anchor=1, ask=2)
    add_send(cid, b, datetime(2026, 11, 18, 10, 3),
             edit(last_b[-1]["body"], b, "light").replace("Hi ", "Hey "), "initial_outreach")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "drafts.json").write_text(json.dumps(drafts, indent=1) + "\n")
    (OUT / "sends.json").write_text(json.dumps(sorted(sends, key=lambda s: s["sent_at"]),
                                               indent=1) + "\n")
    (OUT / "contacts.json").write_text(json.dumps(contacts, indent=1) + "\n")
    (OUT / "meta.json").write_text(json.dumps(
        {"as_of": AS_OF.isoformat(), "seed": SEED,
         "senders": {k: v["name"] for k, v in SENDERS.items()}}, indent=1) + "\n")
    print(f"wrote {len(drafts)} drafts, {len(sends)} sends, {len(contacts)} contacts to {OUT}")


if __name__ == "__main__":
    main()
