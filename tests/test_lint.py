import re

from newshacker import config, lint
from conftest import GOOD_ARTICLE


def test_good_article_passes():
    assert lint.check_article(GOOD_ARTICLE) == []


def test_banned_words_including_word_endings():
    problems = lint.check_text("The team delves into the landscape of compilers.")
    assert any('"delves"' in p for p in problems)
    assert any('"landscape"' in p for p in problems)


def test_banned_phrase_with_punctuation():
    assert lint.check_text("Overall, the release is small.")
    assert not lint.check_text("The overall size is small.")


def test_dashes():
    assert any("Em dash" in p for p in lint.check_text("It is fast—very fast."))
    assert any("Dash used" in p for p in lint.check_text("It is fast - very fast."))
    assert lint.check_text("It ran from 2010–2020 and is open-source.") == []


def test_questions_allowed_only_inside_quotes():
    assert lint.check_text('The paper asks "Can models count?" and answers no.') == []
    assert any("Question mark" in p for p in lint.check_text("Can models count? The paper says no."))


def test_long_sentence():
    long = " ".join(["word"] * (config.SENTENCE_MAX_WORDS + 5)) + "."
    assert any("Sentence of" in p for p in lint.check_text(long))


def test_abbreviations_do_not_split_sentences():
    assert len(lint.sentences("Prices rose in the U.S. by 3%. Then they fell.")) == 2


def test_headline_rules():
    bad = dict(GOOD_ARTICLE, headline="Rust 2.0: everything you need to know about the brand new compiler release today")
    problems = lint.check_article(bad)
    assert any("colon" in p for p in problems)
    assert any("Headline has" in p for p in problems)


def test_prompt_examples_follow_the_rules():
    """The style examples in the prompt must pass our own checks."""
    text = (config.PROMPTS_DIR / "article.md").read_text().split("## Examples of the style")[1]
    examples = re.findall(r"Headline: (.+?)\n(.+?)\nTerms:", text, re.S)
    assert len(examples) == 3
    for headline, body in examples:
        summary = {"headline": headline, "paragraphs": [p for p in body.split("\n\n") if p.strip()]}
        assert lint.check_article(summary) == [], headline
