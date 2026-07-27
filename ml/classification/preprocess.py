"""Text preprocessing for document classification.

Kept lightweight and offline: lowercasing, stripping of digits/punctuation noise,
and whitespace normalisation. The TF-IDF vectoriser handles tokenisation, English
stop-word removal and n-grams. (spaCy is reserved for named-entity extraction in the
document-scanner phase; it is deliberately not required here so training runs without
downloading a language model.)
"""
from __future__ import annotations

import re

_WS = re.compile(r"\s+")
_NON_WORD = re.compile(r"[^a-z0-9\s]")
_LONG_NUM = re.compile(r"\b\d{4,}\b")  # collapse long numeric identifiers


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = _LONG_NUM.sub(" num ", text)  # generalise account/TIN numbers to a token
    text = _NON_WORD.sub(" ", text)
    text = _WS.sub(" ", text).strip()
    return text
