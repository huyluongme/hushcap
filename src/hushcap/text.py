"""Pure text helpers: turning recognizer tokens into timed words and stitching caption pieces."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import NamedTuple

_PRONOUN_I = {"i", "i'm", "i've", "i'd", "i'll"}
_SENTENCE_END = (".", "?", "!")


class Word(NamedTuple):
    text: str
    start: float  # absolute time of the word's first token (s)
    end: float  # absolute time of the word's last token (s)


def norm_key(word: str) -> str:
    """Comparison key: lowercase, punctuation stripped."""
    return re.sub(r"[^\w']", "", word.lower())


def group_words(tokens: Sequence[str], timestamps: Sequence[float], offset: float) -> list[Word]:
    """Merge BPE tokens (' word', 'piece', ',') into words with absolute timestamps."""
    words: list[list] = []
    for tok, t in zip(tokens, timestamps):
        tok = tok.replace("▁", " ")  # sentencepiece word marker
        if tok.startswith(" ") or not words:
            words.append([tok.strip(), offset + t, offset + t])
        else:
            words[-1][0] += tok
            words[-1][2] = offset + t
    return [Word(*w) for w in words if w[0]]


def join(words: Sequence[Word]) -> str:
    return " ".join(w.text for w in words)


def fix_case(previous: str, text: str) -> str:
    """Recognizers treat every piece as a new sentence. Lowercase the first word of `text`
    unless `previous` ended a sentence (or the word is the pronoun I)."""
    if not previous or not text or previous.endswith(_SENTENCE_END):
        return text
    if norm_key(text.split()[0]) in _PRONOUN_I:
        return text
    return text[:1].lower() + text[1:]


def drop_repeated_word(words: list[Word], previous: str, start: float) -> list[Word]:
    """After a long phrase is split, the word at the cut can be transcribed a second time
    from the left-context audio. Drop it if it repeats the last committed word."""
    if previous and words and words[0].start < start + 0.3:
        last = previous.split()[-1]
        if norm_key(words[0].text) == norm_key(last):
            return words[1:]
    return words

