import base64
import json

from draft_eval.adapters.gmail import FixtureSendSource, message_to_send, parse_pubsub_push
from draft_eval.adapters.slack import format_send_report
from draft_eval.llm import MockJudge, MockProposer, default_adapters
from draft_eval.metrics import compare
from draft_eval.models import Pair


def _b64(s, url=False):
    f = base64.urlsafe_b64encode if url else base64.b64encode
    return f(s.encode()).decode()


def test_pubsub_push_decoded_and_malformed_rejected():
    env = {"message": {"data": _b64(json.dumps({"emailAddress": "a@example.com",
                                                "historyId": 123}))}}
    assert parse_pubsub_push(env) == {"emailAddress": "a@example.com", "historyId": "123"}
    assert parse_pubsub_push({"message": {}}) is None


def _msg(labels):
    return {"id": "m1", "labelIds": labels, "internalDate": "1763481600000",
            "payload": {"headers": [{"name": "Subject", "value": "Hello"}],
                        "mimeType": "multipart/alternative",
                        "parts": [{"mimeType": "text/plain",
                                   "body": {"data": _b64("Hey Sam,\n\nBody", url=True)}}]}}


def test_gmail_message_parsed_and_drafts_skipped():
    s = message_to_send(_msg(["SENT"]), "s1", "c1")
    assert s.subject == "Hello" and s.body.startswith("Hey Sam") and s.sent_at.year == 2025
    assert message_to_send(_msg(["SENT", "DRAFT"]), "s1", "c1") is None
    assert FixtureSendSource([_msg(["SENT"])]).sent_since("1")[0]["id"] == "m1"


def test_slack_report_text(mk_draft, mk_send):
    from datetime import date, datetime
    d = mk_draft(date(2026, 11, 2))
    s = mk_send(datetime(2026, 11, 2, 14))
    pair = Pair(send=s, draft=d, round_date=d.round_date, metrics=compare(d.body, s.body))
    text = format_send_report(pair)
    assert "Draft kept: 100.0%" in text and "sent as is" in text


def test_mock_adapters_are_default(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    proposer, judge = default_adapters()
    assert isinstance(proposer, MockProposer) and isinstance(judge, MockJudge)
