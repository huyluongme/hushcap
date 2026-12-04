from hushcap.text import (
    Word,
    drop_repeated_word,
    fix_case,
    group_words,
    join,
    norm_key,
)


def test_group_words_merges_pieces_and_punctuation():
    words = group_words([" We", " than", "k", " God", "."], [0.0, 0.4, 0.56, 0.8, 1.0], offset=10.0)
    assert [w.text for w in words] == ["We", "thank", "God."]
    assert words[1] == Word("thank", 10.4, 10.56)


def test_group_words_handles_sentencepiece_marker():
    assert join(group_words(["▁hel", "lo", "▁world"], [0, 0.1, 0.3], 0)) == "hello world"


def test_norm_key():
    assert norm_key("Don't,") == "don't"
    assert norm_key("GOD.") == "god"


def test_fix_case():
    assert fix_case("and then", "Sometimes you") == "sometimes you"
    assert fix_case("It ended.", "Sometimes you") == "Sometimes you"
    assert fix_case("and then", "I think") == "I think"
    assert fix_case("", "Hello") == "Hello"


def test_drop_repeated_word_only_near_the_cut():
    words = [Word("So", 5.05, 5.1), Word("you", 5.3, 5.4)]
    assert [w.text for w in drop_repeated_word(words, "and so", start=5.0)] == ["you"]
    assert drop_repeated_word(words, "and so", start=4.0) == words  # far from the cut: keep
    assert drop_repeated_word(words, "and then", start=5.0) == words

