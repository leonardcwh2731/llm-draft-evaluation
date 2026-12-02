"""Claude Sonnet rule proposer and judge (production adapter).

Reads ANTHROPIC_API_KEY from the environment. Never used by tests or the default demo.
"""
from __future__ import annotations

import json
import os
from typing import List

from ..llm import (
    CONTACT_SPECIFIC,
    JUDGE_PROMPT,
    PROPOSE_PROMPT,
    VERDICTS,
    CandidateRule,
    _last_json,
)
from ..normalize import written_copy

MODEL = "claude-sonnet-4-6"


class _Claude:
    def __init__(self, model: str = MODEL) -> None:
        import anthropic

        self.client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self.model = model

    def _ask(self, system: str, user: str, max_tokens: int) -> str:
        msg = self.client.messages.create(model=self.model, max_tokens=max_tokens, system=system,
                                          messages=[{"role": "user", "content": user}])
        return msg.content[0].text


class ClaudeProposer(_Claude):
    """Proposes candidate writing rules from one draft/send pair."""

    def propose(self, draft: str, sent: str, existing_rules: List[str]) -> List[CandidateRule]:
        user = (f"EXISTING RULES: {json.dumps(existing_rules)}\n\nDRAFT:\n{written_copy(draft)}"
                f"\n\nSENT:\n{written_copy(sent)}")
        data = _last_json(self._ask(PROPOSE_PROMPT, user, 1200)) or {}
        return [CandidateRule(rule=f.get("rule", ""), scope=f.get("scope", CONTACT_SPECIFIC),
                              why=f.get("why", ""), action=f.get("action", "add"),
                              replaces=f.get("replaces", ""))
                for f in data.get("fixes", []) if f.get("rule")]


class ClaudeJudge(_Claude):
    """Judges one rule against one past send. The caller counts the verdicts."""

    def judge(self, rule: CandidateRule, past_send: str) -> str:
        reply = self._ask(JUDGE_PROMPT,
                          f"RULE: {rule.rule}\n\nEMAIL:\n{written_copy(past_send)[:900]}", 50)
        v = (_last_json(reply) or {}).get("verdict")
        return v if v in VERDICTS else "na"
