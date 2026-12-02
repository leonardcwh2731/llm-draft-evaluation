from draft_eval.normalize import (
    normalize_whitespace,
    strip_link_artifacts,
    strip_quoted,
    strip_signature,
    words,
    written_copy,
)


def test_link_artifact_removed_but_anchor_text_kept():
    assert strip_link_artifacts("See our reel <https://example.com/reel>.") == "See our reel."
    assert strip_link_artifacts("Mail me <mailto:a@example.com>") == "Mail me"


def test_quoted_history_cut():
    body = "Thanks!\n\nOn Tue, Mar 3, 2025 at 9:12 AM Pat <p@example.com> wrote:\n> old"
    assert strip_quoted(body).strip() == "Thanks!"
    assert strip_quoted("Hi\n> quoted line").strip() == "Hi"


def test_signature_block_dropped_closing_and_name_kept():
    body = "Hey Sam,\n\nBody.\n\nCheers,\nRiley\nFounder, Acme Studio\n+1 555 0100"
    assert strip_signature(body).endswith("Cheers,\nRiley")
    assert strip_signature("Hey\n\nBody\n--\nRiley Moss\nFounder").strip() == "Hey\n\nBody"


def test_mid_body_thanks_is_not_a_closing():
    body = "Hey Sam,\nThanks, Megan! The shoot went great.\nMore real copy here.\n\nBest,\nAl"
    assert "More real copy here." in strip_signature(body)


def test_whitespace_collapsed():
    assert normalize_whitespace("a   b\n\n\n\nc  ") == "a b\n\nc"


def test_written_copy_full_pipeline():
    raw = ("Hey Sam,\n\nReel <https://example.com/x>\n\nCheers,\nRiley\n--\nsig\n\n"
           "On Mon, Jan 5, 2026 at 1:00 PM Sam <s@example.com> wrote:\n> hi")
    assert written_copy(raw) == "Hey Sam,\n\nReel\n\nCheers,\nRiley"
    assert words("It's a Test, 2026!") == ["it's", "a", "test", "2026"]
