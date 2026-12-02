"""SQLite store for each sender's writing rules and an append-only change log.

Every accepted change is recorded with the rules it added and the rules it replaced,
so ``revert`` can undo exactly that change without touching later ones.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import List, Optional

_SCHEMA = """
CREATE TABLE IF NOT EXISTS rules (sender_id TEXT PRIMARY KEY, rules_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS changes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sender_id TEXT NOT NULL, send_id TEXT NOT NULL,
  added_json TEXT NOT NULL, replaced_json TEXT NOT NULL, reasons_json TEXT NOT NULL,
  created_at TEXT NOT NULL, reverted_at TEXT
);
"""


class RuleStore:
    """Rules per sender plus the change log. Use ':memory:' for tests and the demo."""

    def __init__(self, path: str = ":memory:") -> None:
        self.db = sqlite3.connect(path)
        self.db.executescript(_SCHEMA)

    def rules(self, sender_id: str) -> List[str]:
        row = self.db.execute("SELECT rules_json FROM rules WHERE sender_id=?",
                              (sender_id,)).fetchone()
        return json.loads(row[0]) if row else []

    def set_rules(self, sender_id: str, rules: List[str]) -> None:
        self.db.execute("INSERT OR REPLACE INTO rules VALUES (?, ?)",
                        (sender_id, json.dumps(rules)))
        self.db.commit()

    def log_change(self, sender_id: str, send_id: str, added: List[str],
                   replaced: List[dict], reasons: List[dict]) -> int:
        """Record one accepted change and return its id."""
        cur = self.db.execute(
            "INSERT INTO changes (sender_id, send_id, added_json, replaced_json, reasons_json,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (sender_id, send_id, json.dumps(added), json.dumps(replaced), json.dumps(reasons),
             datetime.now(timezone.utc).isoformat()))
        self.db.commit()
        return int(cur.lastrowid)

    def change(self, change_id: int) -> Optional[dict]:
        row = self.db.execute("SELECT * FROM changes WHERE id=?", (change_id,)).fetchone()
        if not row:
            return None
        cols = [c[0] for c in self.db.execute("SELECT * FROM changes LIMIT 0").description]
        rec = dict(zip(cols, row))
        for k in ("added_json", "replaced_json", "reasons_json"):
            rec[k[:-5]] = json.loads(rec.pop(k))
        return rec

    def history(self, sender_id: str) -> List[dict]:
        ids = self.db.execute("SELECT id FROM changes WHERE sender_id=? ORDER BY id",
                              (sender_id,)).fetchall()
        return [self.change(i) for (i,) in ids]

    def revert(self, change_id: int) -> List[str]:
        """Undo one change: drop the rules it added, restore the rules it replaced."""
        rec = self.change(change_id)
        if rec is None:
            raise KeyError(f"no change {change_id}")
        if rec["reverted_at"]:
            return self.rules(rec["sender_id"])
        rules = [r for r in self.rules(rec["sender_id"]) if r not in rec["added"]]
        for rep in rec["replaced"]:
            rules = [rep["old"] if r == rep["new"] else r for r in rules]
        self.set_rules(rec["sender_id"], rules)
        self.db.execute("UPDATE changes SET reverted_at=? WHERE id=?",
                        (datetime.now(timezone.utc).isoformat(), change_id))
        self.db.commit()
        return rules
