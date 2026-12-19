"""Tests for the Unicode italic UI style."""
from __future__ import annotations

from app.bot.text_style import it


def test_letters_are_mapped_to_sans_serif_italic():
    # a -> 𝘢 (U+1D622), A -> 𝘗-style capitals per spec examples.
    assert it("abc") == "𝘢𝘣𝘤"
    assert it("Back") == "𝘉𝘢𝘤𝘬"
    assert it("Cancel") == "𝘊𝘢𝘯𝘤𝘦𝘭"
    assert it("Pending Messages") == "𝘗𝘦𝘯𝘥𝘪𝘯𝘨 𝘔𝘦𝘴𝘴𝘢𝘨𝘦𝘴"
    assert it("Confirm Delete") == "𝘊𝘰𝘯𝘧𝘪𝘳𝘮 𝘋𝘦𝘭𝘦𝘵𝘦"


def test_non_letters_preserved():
    # Digits, spaces, punctuation and emoji must be untouched.
    assert it("18:00 Tehran") == "18:00 𝘛𝘦𝘩𝘳𝘢𝘯"
    assert it("page 1/3") == "𝘱𝘢𝘨𝘦 1/3"
    assert it("❤️") == "❤️"


def test_capital_and_small_are_distinct_and_consistent():
    lower = it("a")
    upper = it("A")
    assert lower != upper
    assert ord(lower) == 0x1D622
    assert ord(upper) == 0x1D608


def test_empty_and_plain_ascii_symbols():
    assert it("") == ""
    # underscores in identifiers would be untouched, but we only pass UI strings.
    assert it("_") == "_"
