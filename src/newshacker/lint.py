"""Style checks run on every summary before it's published.

Each check returns plain-English problems. The summarizer sends them back to the
model for one rewrite. Anything still wrong after that gets an "unchecked" flag.
"""

from __future__ import annotations

import re
from functools import lru_cache

from . import config

QUOTED = re.compile(r'"[^"]*"|“[^”]*”|«[^»]*»')
SENTENCE_END = re.compile(r'(?<=[.!?])["”»)]?\s+(?=["“«(]?[A-ZÀ-ÖØ-Þ0-9])')
# Common abbreviations that end with a period but don't end a sentence.
ABBREVIATIONS = re.compile(r"\b(e\.g|i\.e|etc|vs|Mr|Ms|Dr|Inc|Ltd|Corp|U\.S|U\.K|No|approx|M|p\. ex|av|J\.-C)\.$")
BANNED_FILES = {"en": "banned.txt", "fr": "banned_fr.txt"}


@lru_cache(maxsize=None)
def banned_patterns(lang: str = "en") -> list[tuple[str, re.Pattern]]:
    patterns = []
    for line in (config.PROMPTS_DIR / BANNED_FILES[lang]).read_text().splitlines():
        phrase = line.strip()
        if not phrase or phrase.startswith("#"):
            continue
        body = re.escape(phrase).replace(r"\*", r"\w*")
        start = r"\b" if phrase[0].isalnum() else ""
        end = r"\b" if phrase[-1].isalnum() or phrase.endswith("*") else ""
        patterns.append((phrase.rstrip("*"), re.compile(start + body + end, re.I)))
    return patterns


def words(text: str) -> list[str]:
    return re.findall(r"[\w'’-]+", text)


def sentences(text: str) -> list[str]:
    result: list[str] = []
    for line in text.splitlines():  # a line break always ends a sentence (headlines have no period)
        merged: list[str] = []
        for piece in SENTENCE_END.split(line.strip()):
            if merged and ABBREVIATIONS.search(merged[-1]):
                merged[-1] += " " + piece
            else:
                merged.append(piece)
        result += [s for s in merged if s]
    return result


def check_text(text: str, lang: str = "en") -> list[str]:
    """Checks that apply to any prose we publish."""
    problems = []
    limit = config.LIMITS[lang]["sentence"]
    for phrase, pattern in banned_patterns(lang):
        match = pattern.search(text)
        if match:
            problems.append(f'Banned phrase "{match.group(0)}". Rewrite the sentence in plain words.')
    if "—" in text:
        problems.append("Em dash used. Use a comma, a period or parentheses.")
    if re.search(r"\s–\s|\s-\s", text):
        problems.append("Dash used as punctuation. Use a comma, a period or parentheses.")
    unquoted = QUOTED.sub("", text)
    if "!" in unquoted:
        problems.append("Exclamation mark. Remove it.")
    if "?" in unquoted:
        problems.append("Question mark outside a quote. State facts, don't ask questions.")
    for sentence in sentences(text):
        count = len(words(sentence))
        if count > limit:
            problems.append(f"Sentence of {count} words (max {limit}): "
                            f'"{sentence[:80]}...". Split it.')
    return problems


def check_article(summary: dict, min_words: int | None = None, lang: str = "en") -> list[str]:
    problems = []
    limits = config.LIMITS[lang]
    low, high = limits["summary"]
    min_words = low if min_words is None else min_words
    headline = summary.get("headline", "")
    headline_words = len(words(headline))
    if headline_words > limits["headline"]:
        problems.append(f"Headline has {headline_words} words (max {limits['headline']}).")
    if ":" in headline:
        problems.append("Headline uses a colon. Write one plain statement.")
    if "?" in headline:
        problems.append("Headline is a question. Write a statement.")

    body = "\n\n".join(summary.get("paragraphs", []))
    total = len(words(body))
    if total > high:
        problems.append(f"Summary has {total} words (max {high}). Cut background first.")
    if total < min_words:
        problems.append(f"Summary has {total} words (min {min_words}).")
    problems += check_text(headline + "\n\n" + body, lang)
    return _dedupe(problems)


def check_discussion(summary: dict, lang: str = "en") -> list[str]:
    parts = [summary.get("main_view", ""), summary.get("disagreement", "")]
    parts += summary.get("additions", [])
    parts += [link.get("label", "") for link in summary.get("links", [])]
    parts += summary.get("link_labels", [])
    return _dedupe(check_text("\n\n".join(p for p in parts if p), lang))


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def check_trending(summary: dict, lang: str = "en") -> list[str]:
    problems = []
    limits = config.LIMITS[lang]
    low, high = limits["wiki"]
    headline = summary.get("headline", "")
    if len(words(headline)) > limits["headline"]:
        problems.append(f"Headline has {len(words(headline))} words (max {limits['headline']}).")
    if ":" in headline or "?" in headline:
        problems.append("Headline uses a colon or a question. Write one plain statement.")
    body = summary.get("why", "") + "\n\n" + summary.get("about", "")
    total = len(words(body))
    if total > high:
        problems.append(f"why and about have {total} words together (max {high}).")
    if total < low:
        problems.append(f"why and about have {total} words together (min {low}).")
    problems += check_text(headline + "\n\n" + body, lang)
    return _dedupe(problems)


def check_today_notes(result: dict, sections: list[str], lang: str = "en") -> list[str]:
    """Notes for the Today page: one per section asked for, short, plain."""
    problems = []
    limits = config.LIMITS[lang]
    notes = {note.get("section"): note for note in result.get("notes", [])}
    for name in sections:
        note = notes.get(name)
        if note is None:
            problems.append(f"No note for the {name} section.")
            continue
        if name == "history" and not note.get("found"):
            continue
        headline, text = note.get("headline", ""), note.get("text", "")
        if len(words(headline)) > limits["headline"]:
            problems.append(f"{name}: headline has {len(words(headline))} words (max {limits['headline']}).")
        if ":" in headline or "?" in headline:
            problems.append(f"{name}: headline uses a colon or a question. Write one plain statement.")
        low, high = config.TODAY_NOTE_WORDS["history" if name == "history" else "other"]
        count = len(words(text))
        if count > high:
            problems.append(f"{name}: text has {count} words (max {high}).")
        if count < low:
            problems.append(f"{name}: text has {count} words (min {low}).")
        problems += [f"{name}: {p}" for p in check_text(headline + "\n\n" + text, lang)]
    return _dedupe(problems)
