"""LLM interfaces for rule learning, with a deterministic mock and an optional real adapter.

Two jobs, two interfaces:
  RuleProposer  reads one (draft, send) pair and proposes candidate writing rules.
  RuleJudge     reads ONE rule against ONE past send: support / contradict / na.
The judge returns per-email verdicts; the code does the counting, never the model.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import List, Optional, Protocol, Tuple

from .normalize import words, written_copy

GENERALIZABLE = "generalizable"
CONDITIONAL = "conditional"
CONTACT_SPECIFIC = "contact_specific"
VERDICTS = ("support", "contradict", "na")


@dataclass(frozen=True)
class CandidateRule:
    """A proposed writing rule. ``feature`` lets the mock judge check it mechanically."""

    rule: str
    scope: str
    why: str = ""
    action: str = "add"
    replaces: str = ""
    feature: Tuple[str, ...] = ()


class RuleProposer(Protocol):
    def propose(self, draft: str, sent: str, existing_rules: List[str]) -> List[CandidateRule]:
        """Candidate rules that would have made the draft closer to the send."""


class RuleJudge(Protocol):
    def judge(self, rule: CandidateRule, past_send: str) -> str:
        """'support' | 'contradict' | 'na' for one rule against one past send."""


# example prompt, simplified
PROPOSE_PROMPT = """Compare an outreach DRAFT with the email the sender actually SENT.
Return JSON: {"fixes": [{"rule": "...", "scope": "generalizable|conditional|contact_specific",
"action": "add|replace", "replaces": "", "why": "..."}]}
Max 3 fixes. A fix about one person or project (a name, a fact) is contact_specific.
Only a habit that would hold for every next contact is generalizable."""

# example prompt, simplified
JUDGE_PROMPT = """Does this past email follow the rule? Answer JSON {"verdict":
"support|contradict|na"}. Use na when the rule does not apply to this email."""

_GREETINGS = ("hi", "hey", "hello", "dear")


def _first_word(text: str) -> str:
    w = words(written_copy(text))
    return w[0] if w else ""


def _closing(text: str) -> str:
    from .normalize import is_closing
    for line in written_copy(text).splitlines():
        if is_closing(line):
            return line.strip().lower().rstrip(",.!")
    return ""


class MockProposer:
    """Deterministic stand-in for the LLM: detects a few mechanical edits."""

    def propose(self, draft: str, sent: str, existing_rules: List[str]) -> List[CandidateRule]:
        out: List[CandidateRule] = []
        g_d, g_s = _first_word(draft), _first_word(sent)
        if g_s in _GREETINGS and g_s != g_d:
            out.append(CandidateRule(f"Open with '{g_s.title()} <first name>,'", GENERALIZABLE,
                                     f"greeting changed from {g_d!r}", feature=("greeting", g_s)))
        c_d, c_s = _closing(draft), _closing(sent)
        if c_s and c_s != c_d:
            out.append(CandidateRule(f"Sign off with '{c_s.title()},'", GENERALIZABLE,
                                     f"sign-off changed from {c_d!r}", feature=("signoff", c_s)))
        if "—" in draft and "—" not in sent:
            out.append(CandidateRule("Do not use em dashes", GENERALIZABLE,
                                     "every em dash was removed", feature=("no_em_dash",)))
        n_d, n_s = len(words(written_copy(draft))), len(words(written_copy(sent)))
        if n_d and n_s < 0.8 * n_d:
            cap = max(10, int(round(n_s, -1)))
            out.append(CandidateRule(f"Keep the body under {cap} words", GENERALIZABLE,
                                     f"cut from {n_d} to {n_s} words",
                                     feature=("max_words", str(cap))))
        renamed = _renamed_proper_noun(draft, sent)
        if renamed:
            out.append(CandidateRule(f"Refer to the company as {renamed[1]}", CONTACT_SPECIFIC,
                                     f"{renamed[0]} corrected to {renamed[1]}"))
        return out


def _renamed_proper_noun(draft: str, sent: str) -> Optional[Tuple[str, str]]:
    caps = re.compile(r"\b[A-Z][a-z]+ (?:Studio|Labs|Group|Co)\b")
    a, b = set(caps.findall(written_copy(draft))), set(caps.findall(written_copy(sent)))
    if len(a - b) == 1 and len(b - a) == 1:
        return (next(iter(a - b)), next(iter(b - a)))
    return None


class MockJudge:
    """Checks a rule's ``feature`` against a past send. No feature means 'na'."""

    def judge(self, rule: CandidateRule, past_send: str) -> str:
        if not rule.feature:
            return "na"
        kind = rule.feature[0]
        if kind == "greeting":
            first = _first_word(past_send)
            if first not in _GREETINGS:
                return "na"
            return "support" if first == rule.feature[1] else "contradict"
        if kind == "signoff":
            close = _closing(past_send)
            if not close:
                return "na"
            return "support" if close == rule.feature[1] else "contradict"
        if kind == "no_em_dash":
            return "contradict" if "—" in written_copy(past_send) else "support"
        if kind == "max_words":
            n = len(words(written_copy(past_send)))
            return "support" if n <= int(rule.feature[1]) else "contradict"
        return "na"


class AnthropicProposer:  # pragma: no cover - needs a network key
    """Real proposer. Used only when ANTHROPIC_API_KEY is set."""

    def __init__(self, model: str = "claude-sonnet-4-6") -> None:
        import anthropic

        self.client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self.model = model

    def propose(self, draft: str, sent: str, existing_rules: List[str]) -> List[CandidateRule]:
        user = (f"EXISTING RULES: {json.dumps(existing_rules)}\n\nDRAFT:\n{written_copy(draft)}"
                f"\n\nSENT:\n{written_copy(sent)}")
        msg = self.client.messages.create(model=self.model, max_tokens=1200,
                                          system=PROPOSE_PROMPT,
                                          messages=[{"role": "user", "content": user}])
        data = _last_json(msg.content[0].text) or {}
        return [CandidateRule(rule=f.get("rule", ""), scope=f.get("scope", CONTACT_SPECIFIC),
                              why=f.get("why", ""), action=f.get("action", "add"),
                              replaces=f.get("replaces", ""))
                for f in data.get("fixes", []) if f.get("rule")]


class AnthropicJudge:  # pragma: no cover - needs a network key
    """Real judge. Used only when ANTHROPIC_API_KEY is set."""

    def __init__(self, model: str = "claude-sonnet-4-6") -> None:
        import anthropic

        self.client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self.model = model

    def judge(self, rule: CandidateRule, past_send: str) -> str:
        msg = self.client.messages.create(
            model=self.model, max_tokens=50, system=JUDGE_PROMPT,
            messages=[{"role": "user", "content": f"RULE: {rule.rule}\n\nEMAIL:\n"
                                                  f"{written_copy(past_send)[:900]}"}])
        v = (_last_json(msg.content[0].text) or {}).get("verdict")
        return v if v in VERDICTS else "na"


def _last_json(text: str) -> Optional[dict]:
    """Decode the LAST complete JSON object in a reply (a model may revise itself)."""
    dec, found, i = json.JSONDecoder(), None, 0
    while True:
        i = text.find("{", i)
        if i == -1:
            return found
        try:
            obj, end = dec.raw_decode(text, i)
        except ValueError:
            i += 1
            continue
        if isinstance(obj, dict):
            found = obj
        i = end


def default_adapters() -> Tuple[RuleProposer, RuleJudge]:
    """Mock adapters unless ANTHROPIC_API_KEY is set and the SDK is installed."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return AnthropicProposer(), AnthropicJudge()
        except ImportError:
            pass
    return MockProposer(), MockJudge()
