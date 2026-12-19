"""Unicode italic styling for Bird's English user-facing UI text.

Bird's interface is rendered with Mathematical Sans-Ser Italic code points
(``𝘢𝘣𝘤𝘥`` style). This is applied ONLY to static, English UI strings authored by
the developer. It must never be applied to:

* user-submitted message content,
* URLs, callback data, IDs, or any machine-readable value,
* Python identifiers, logs, or source text.

Callers should route literal UI strings through :func:`it`. Any characters that
have no italic mapping (digits, punctuation, emoji, non-Latin letters) are left
unchanged, which preserves content such as dates and emojis exactly as typed.
"""
from __future__ import annotations

# Mathematical Sans-Ser Italic blocks in Unicode:
#   A-Z -> U+1D608 .. U+1D621
#   a-z -> U+1D622 .. U+1D63B
_CAPITALS_BASE = 0x1D608
_SMALL_BASE = 0x1D622


def it(text: str) -> str:
    """Return ``text`` with ASCII letters mapped to Unicode sans-serif italic.

    Non-letter characters pass through untouched, so numbers, spaces,
    punctuation and emoji are preserved.
    """
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 0x41 <= code <= 0x5A:  # A-Z
            out.append(chr(_CAPITALS_BASE + (code - 0x41)))
        elif 0x61 <= code <= 0x7A:  # a-z
            out.append(chr(_SMALL_BASE + (code - 0x61)))
        else:
            out.append(ch)
    return "".join(out)
