"""Post each send report to Slack (chat.postMessage). Console reporter is the default."""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Optional, Protocol

from ..learning import LearningReport
from ..models import Pair


def format_send_report(pair: Pair, learning: Optional[LearningReport] = None) -> str:
    """Slack mrkdwn text for one send: metrics plus any rule decisions."""
    m = pair.metrics
    lines = [f"*Outreach sent* · {pair.send.sent_at:%Y-%m-%d %H:%M} · round {pair.round_date}",
             f"Draft kept: {m['kept_pct']}% · client-added: {m['added_pct']}% · "
             f"{m['rewrite_class'].replace('_', ' ')}"]
    if pair.compose_seconds is not None:
        lines.append(f"Time since previous send: {int(pair.compose_seconds // 60)} min")
    if learning:
        for d in learning.decisions:
            lines.append(f"{'✅' if d.accepted else '✖'} {d.candidate.rule} ({d.reason})")
    return "\n".join(lines)


class Reporter(Protocol):
    def post(self, text: str) -> None: ...


class ConsoleReporter:
    """Mock: prints instead of posting."""

    def post(self, text: str) -> None:
        print(text)


class SlackReporter:  # pragma: no cover - network
    """Real Slack Web API reporter. Reads SLACK_BOT_TOKEN and SLACK_CHANNEL_ID."""

    def __init__(self) -> None:
        self.token = os.environ["SLACK_BOT_TOKEN"]
        self.channel = os.environ["SLACK_CHANNEL_ID"]

    def post(self, text: str) -> None:
        req = urllib.request.Request(
            "https://slack.com/api/chat.postMessage",
            data=json.dumps({"channel": self.channel, "text": text}).encode(),
            headers={"Authorization": f"Bearer {self.token}",
                     "Content-Type": "application/json; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=15) as r:
            body = json.loads(r.read())
        if not body.get("ok"):
            raise RuntimeError(f"Slack error: {body.get('error')}")
