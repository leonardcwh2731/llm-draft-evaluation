"""Gmail API: detect sends in real time and in a nightly Outreach Ledger sweep.

Real time: ``users.watch`` on the SENT label publishes to a Google Cloud Pub/Sub topic,
which pushes to our webhook. The push carries only ``{emailAddress, historyId}``, so the
webhook lists history since the last stored id and fetches each new message.
Nightly: the Outreach Ledger sweep lists SENT messages for a date window, catching any
push that was missed.

Reads GOOGLE_OAUTH_ACCESS_TOKEN and GMAIL_PUSH_TOPIC from the environment.

In production the watch path is built but not switched on; real-time detection comes from a
Google Apps Script in the shared inbox that pings each new message ID every minute.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Iterable, List, Optional, Protocol

from ..models import INITIAL_OUTREACH, Send

API = "https://gmail.googleapis.com/gmail/v1/users/me"


def parse_pubsub_push(envelope: dict) -> Optional[dict]:
    """Decode a Pub/Sub push body into ``{"emailAddress", "historyId"}`` (None if malformed)."""
    try:
        data = json.loads(base64.b64decode(envelope["message"]["data"]).decode())
        return {"emailAddress": data["emailAddress"], "historyId": str(data["historyId"])}
    except (KeyError, ValueError, TypeError):
        return None


def _header(msg: dict, name: str) -> str:
    for h in msg.get("payload", {}).get("headers", []):
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def _plain_text(part: dict) -> str:
    if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(part["body"]["data"] + "==").decode("utf-8", "replace")
    for sub in part.get("parts", []) or []:
        text = _plain_text(sub)
        if text:
            return text
    return ""


def message_to_send(msg: dict, sender_id: str, contact_id: str,
                    stage: str = INITIAL_OUTREACH) -> Optional[Send]:
    """Turn a Gmail ``messages.get(format=full)`` resource into a Send. Drafts are skipped."""
    if "DRAFT" in msg.get("labelIds", []) or "SENT" not in msg.get("labelIds", []):
        return None
    sent_at = datetime.fromtimestamp(int(msg["internalDate"]) / 1000, tz=timezone.utc)
    return Send(msg["id"], sender_id, contact_id, sent_at.replace(tzinfo=None), stage,
                _header(msg, "Subject"), _plain_text(msg.get("payload", {})))


class SendSource(Protocol):
    def sent_since(self, history_id: str) -> List[dict]:
        """Full Gmail message resources sent after ``history_id``."""


class FixtureSendSource:
    """Mock: returns canned Gmail message resources."""

    def __init__(self, messages: Iterable[dict]) -> None:
        self.messages = list(messages)

    def sent_since(self, history_id: str) -> List[dict]:
        return list(self.messages)


class GmailSendSource:  # pragma: no cover - network
    """Real Gmail API client (read-only scope is enough)."""

    def __init__(self, token: Optional[str] = None) -> None:
        self.token = token or os.environ["GOOGLE_OAUTH_ACCESS_TOKEN"]

    def _call(self, path: str, body: Optional[dict] = None) -> dict:
        req = urllib.request.Request(
            f"{API}/{path}", data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.token}",
                     "Content-Type": "application/json"},
            method="POST" if body is not None else "GET")
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    def watch(self, topic: Optional[str] = None) -> dict:
        """Start (or renew) push notifications. Watches expire after 7 days."""
        return self._call("watch", {"topicName": topic or os.environ["GMAIL_PUSH_TOPIC"],
                                    "labelIds": ["SENT"], "labelFilterBehavior": "INCLUDE"})

    def sent_since(self, history_id: str) -> List[dict]:
        q = urllib.parse.urlencode({"startHistoryId": history_id, "labelId": "SENT",
                                    "historyTypes": "messageAdded"})
        hist = self._call(f"history?{q}")
        ids = {m["message"]["id"] for h in hist.get("history", [])
               for m in h.get("messagesAdded", [])}
        return [self._call(f"messages/{i}?format=full") for i in sorted(ids)]

    def sweep(self, after: str, before: str) -> List[dict]:
        """Nightly Outreach Ledger sweep: SENT messages between two dates (YYYY/MM/DD)."""
        q = urllib.parse.urlencode({"q": f"in:sent after:{after} before:{before}"})
        ids = [m["id"] for m in self._call(f"messages?{q}").get("messages", [])]
        return [self._call(f"messages/{i}?format=full") for i in ids]
