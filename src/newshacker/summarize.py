"""Claude API calls: one for the article, one for the discussion."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from functools import lru_cache
from urllib.parse import urlparse

import anthropic

from . import config, lint
from .budget import Budget
from .extract import Article
from .hn import Story

ARTICLE_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "paragraphs": {"type": "array", "items": {"type": "string"}},
        "article_type": {"type": "string",
                         "enum": ["news", "opinion", "paper", "release", "tutorial", "other"]},
        "insufficient_source": {"type": "boolean"},
        "terms": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "wikipedia_title": {"type": "string"}},
                "required": ["text", "wikipedia_title"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["headline", "paragraphs", "article_type", "insufficient_source", "terms"],
    "additionalProperties": False,
}

DISCUSSION_SCHEMA = {
    "type": "object",
    "properties": {
        "main_view": {"type": "string"},
        "disagreement": {"type": "string"},
        "additions": {"type": "array", "items": {"type": "string"}},
        "links": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"url": {"type": "string"}, "label": {"type": "string"}},
                "required": ["url", "label"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["main_view", "disagreement", "additions", "links"],
    "additionalProperties": False,
}


class OverBudget(Exception):
    """Today's spending cap is reached. No more API calls until tomorrow (UTC)."""


class NoSummary(Exception):
    """The model declined or returned something unusable. The story is shown without a summary."""


@lru_cache(maxsize=None)
def prompt(name: str) -> str:
    return (config.PROMPTS_DIR / f"{name}.md").read_text()


class Summarizer:
    def __init__(self, client: anthropic.Anthropic, budget: Budget):
        self.client = client
        self.budget = budget

    # --- API plumbing -------------------------------------------------------

    def _call(self, model: str, system: str, user: str, schema: dict) -> dict:
        if not self.budget.can_afford_call():
            raise OverBudget()
        request = dict(
            model=model,
            max_tokens=config.MAX_OUTPUT_TOKENS,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
            output_config={"effort": config.EFFORT, "format": {"type": "json_schema", "schema": schema}},
        )
        if model.startswith("claude-opus"):
            # If a safety filter declines (it happens with security articles), the API
            # retries on another model by itself instead of returning nothing.
            response = self.client.beta.messages.create(
                **request, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        else:
            response = self.client.messages.create(**request)

        self.budget.record(model, response.usage)
        if response.stop_reason == "refusal":
            raise NoSummary("The model declined to summarize this")
        if response.stop_reason == "max_tokens":
            raise NoSummary("The answer was cut off")
        text = next((block.text for block in response.content if block.type == "text"), None)
        if text is None:
            raise NoSummary("Empty answer")
        try:
            return json.loads(text)
        except json.JSONDecodeError as error:
            raise NoSummary(f"Answer was not valid JSON ({error})") from error

    def _call_checked(self, model: str, system: str, user: str, schema: dict, check) -> dict:
        """Call, lint, and if the linter complains, ask for one rewrite."""
        result = self._call(model, system, user, schema)
        problems = check(result)
        if problems:
            retry = (f"{user}\n\n<draft>\n{json.dumps(result, ensure_ascii=False, indent=1)}\n</draft>\n\n"
                     "The draft above breaks these rules:\n- " + "\n- ".join(problems) +
                     "\n\nWrite a corrected version. Keep the facts, fix only the problems.")
            try:
                second = self._call(model, system, retry, schema)
                second_problems = check(second)
                if len(second_problems) <= len(problems):
                    result, problems = second, second_problems
            except NoSummary:
                pass  # keep the first draft, flagged
        result["unchecked"] = bool(problems)
        result["problems"] = problems
        result["model"] = model
        return result

    # --- Public -------------------------------------------------------------

    def article(self, story: Story, article: Article) -> dict:
        min_words = config.SUMMARY_MIN_WORDS if len(article.text) > 1500 else 20
        user = (
            f"Hacker News title: {story.title}\n"
            f"Source: {urlparse(story.url).hostname if story.url else 'Hacker News text post'}\n"
            f"Today's date: {datetime.now(timezone.utc):%B %d, %Y}\n"
            + ("Note: the article was too long and is cut short. Summarize what is here.\n"
               if article.status == "partial" else "")
            + f"\n<article>\n{article.text}\n</article>"
        )
        result = self._call_checked(
            config.ARTICLE_MODEL, prompt("article"), user, ARTICLE_SCHEMA,
            lambda r: [] if r.get("insufficient_source") else lint.check_article(r, min_words))
        if result.get("insufficient_source"):
            raise NoSummary("Page had no usable article text")
        return result

    def discussion(self, story: Story, comments_text: str) -> dict:
        user = (f"Story: {story.title}\n"
                f"The thread has {story.comments} comments. A selection follows.\n\n"
                f"<comments>\n{comments_text}\n</comments>")
        result = self._call_checked(config.DISCUSSION_MODEL, prompt("discussion"), user,
                                    DISCUSSION_SCHEMA, lint.check_discussion)
        # Keep only links that really appear in the comments, and at most three of everything.
        result["links"] = [link for link in result.get("links", [])
                           if link.get("url", "").startswith("http") and link["url"] in comments_text][:3]
        result["additions"] = result.get("additions", [])[:3]
        return result
