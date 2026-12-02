"""Turn a raw email body into the copy the sender actually wrote.

A sent email carries things nobody typed for this contact: the quoted reply chain, a
signature block, and the ``<https://...>`` artifacts Gmail adds to plain-text links.
Leaving them in makes the comparison read transport and boilerplate as "new copy".
"""
from __future__ import annotations

import re
from typing import List

_LINK_ARTIFACT = re.compile(r"\s*<(?:https?://|mailto:)[^>\s]+>")
_QUOTE_MARKERS = (
    re.compile(r"^On .{4,120} wrote:\s*$", re.MULTILINE),
    re.compile(r"^-{2,}\s*Original Message\s*-{2,}\s*$", re.MULTILINE | re.IGNORECASE),
    re.compile(r"^From: .+$", re.MULTILINE),
    re.compile(r"^>", re.MULTILINE),
)
_SIG_DELIMITER = re.compile(r"^--\s*$", re.MULTILINE)
_WORD = re.compile(r"[a-z0-9']+")

# A bare closing line ("Cheers," / "Best"). Example list, not exhaustive.
CLOSINGS = frozenset({
    "best", "cheers", "thanks", "thank you", "talk soon", "regards", "best regards",
    "kind regards", "all the best", "warmly", "speak soon",
})


def strip_link_artifacts(text: str) -> str:
    """Remove ``<https://...>`` / ``<mailto:...>`` tails that plain-text mail adds to links."""
    return _LINK_ARTIFACT.sub("", text or "")


def strip_quoted(text: str) -> str:
    """Cut the quoted reply chain: everything from the first quote marker on."""
    text = text or ""
    cut = len(text)
    for rx in _QUOTE_MARKERS:
        m = rx.search(text)
        if m:
            cut = min(cut, m.start())
    return text[:cut]


def is_closing(line: str) -> bool:
    """True for a bare closing line, never for a sentence that starts with "Thanks"."""
    raw = line.strip()
    if not raw or len(raw) > 30:
        return False
    return raw.lower().rstrip(",.!-– ") in CLOSINGS


def strip_signature(text: str) -> str:
    """Keep the closing and the name under it; drop the signature block below.

    Cuts at a ``--`` delimiter first. Otherwise finds the first bare closing line that is
    not the opening line and keeps it plus one name line.
    """
    text = text or ""
    m = _SIG_DELIMITER.search(text)
    if m:
        text = text[: m.start()]
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if i > 0 and is_closing(line):
            return "\n".join(lines[: i + 2])
    return text


def normalize_whitespace(text: str) -> str:
    """Collapse runs of spaces and blank lines; trim the ends."""
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in (text or "").splitlines()]
    out: List[str] = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip()


def written_copy(raw: str) -> str:
    """Full pipeline: link artifacts, quoted history, signature, whitespace."""
    text = strip_link_artifacts(raw)
    text = strip_quoted(text)
    text = strip_signature(text)
    return normalize_whitespace(text)


def words(text: str) -> List[str]:
    """Lower-case word tokens. Every metric is measured in these units."""
    return _WORD.findall((text or "").lower())
