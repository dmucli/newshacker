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


TRENDING_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "why": {"type": "string"},
        "about": {"type": "string"},
        "confidence": {"type": "string", "enum": ["clear", "likely", "unclear"]},
        "terms": ARTICLE_SCHEMA["properties"]["terms"],
        "sources": DISCUSSION_SCHEMA["properties"]["links"],
    },
    "required": ["headline", "why", "about", "confidence", "terms", "sources"],
    "additionalProperties": False,
}

PUBLISH_TOOL = {
    "name": "publish",
    "description": "Publish the finished explanation. Call this exactly once, at the end.",
    "strict": True,
    "input_schema": TRENDING_SCHEMA,
}


ARTICLE_WEB_SCHEMA = {
    "type": "object",
    "properties": {
        **ARTICLE_SCHEMA["properties"],
        "based_on": {"type": "string", "enum": ["original", "other_reporting"]},
        "sources": DISCUSSION_SCHEMA["properties"]["links"],
    },
    "required": ARTICLE_SCHEMA["required"] + ["based_on", "sources"],
    "additionalProperties": False,
}


TOPICS = ("ai", "programming", "security", "science", "hardware", "business", "policy", "culture")

TOPICS_SCHEMA = {
    "type": "object",
    "properties": {
        "stories": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "topics": {"type": "array", "items": {"type": "string", "enum": list(TOPICS)}},
                },
                "required": ["id", "topics"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["stories"],
    "additionalProperties": False,
}


TODAY_NOTES_SCHEMA = {
    "type": "object",
    "properties": {
        "notes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "section": {"type": "string", "enum": ["space", "nature", "art", "atlas", "books",
                                                               "vote_an", "vote_eu", "guardian"]},
                    "found": {"type": "boolean"},
                    "headline": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["section", "found", "headline", "text"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["notes"],
    "additionalProperties": False,
}

TRANSLATED_ITEMS_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"key": {"type": "string"}, "text": {"type": "string"}},
                "required": ["key", "text"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["items"],
    "additionalProperties": False,
}


TRANSLATED_ARTICLE_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "paragraphs": {"type": "array", "items": {"type": "string"}},
        "terms": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"en_text": {"type": "string"}, "fr_text": {"type": "string"}},
                "required": ["en_text", "fr_text"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["headline", "paragraphs", "terms"],
    "additionalProperties": False,
}

TRANSLATED_DISCUSSION_SCHEMA = {
    "type": "object",
    "properties": {
        "main_view": {"type": "string"},
        "disagreement": {"type": "string"},
        "additions": {"type": "array", "items": {"type": "string"}},
        "link_labels": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["main_view", "disagreement", "additions", "link_labels"],
    "additionalProperties": False,
}


def publish_tool(schema: dict, what: str) -> dict:
    return {"name": "publish", "strict": True, "input_schema": schema,
            "description": f"Publish the finished {what}. Call this exactly once, at the end."}


def web_search_tool(max_uses: int) -> dict:
    return {"type": "web_search_20260318", "name": "web_search", "max_uses": max_uses}


class OverBudget(Exception):
    """Today's spending cap is reached. No more API calls until tomorrow (UTC)."""


class NoSummary(Exception):
    """The model declined or returned something unusable. The story is shown without a summary."""


@lru_cache(maxsize=None)
def prompt(name: str) -> str:
    return (config.PROMPTS_DIR / f"{name}.md").read_text()


def fix_request(draft: dict, problems: list[str]) -> str:
    """The rewrite request: the draft and what's wrong with it, without the source text.

    Resending the whole article doubled the cost of every rewrite; the fixes are about
    length and style, so the draft alone is enough.
    """
    return ("Below is a draft you wrote earlier. The source text is not repeated here.\n\n"
            f"<draft>\n{json.dumps(draft, ensure_ascii=False, indent=1)}\n</draft>\n\n"
            "The draft breaks these rules:\n- " + "\n- ".join(problems) +
            "\n\nWrite a corrected version. Keep every fact, name, number, link and source exactly "
            "as they are, add nothing new, and fix only the problems listed.")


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
        if model.startswith(("claude-opus", "claude-sonnet")):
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
            retry = fix_request(result, problems)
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

    def search_trend(self, query: str, country: str, news: dict, article: Article) -> dict:
        """A summary of a news article about one of the day's top Google searches."""
        min_words = config.SUMMARY_MIN_WORDS if len(article.text) > 1500 else 20
        user = (
            f"This article is not from Hacker News. It is about one of today's most searched terms on Google "
            f"in {country}: \"{query}\". Write the summary so a reader understands what happened and why "
            f"people are searching for it. Use the same rules.\n"
            f"News headline: {news.get('title', '')}\n"
            f"Source: {news.get('source') or urlparse(news.get('url', '')).hostname}\n"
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

    # --- Wikipedia most-read: web search, then a "publish" tool call ---------

    def trending(self, article: dict, day: str, lang: str = "en") -> dict:
        user = (f"Wikipedia article: {article['title']}\n"
                f"Short description: {article.get('description') or 'none'}\n"
                f"Views on {day}: {article['views']:,}\n"
                f"Day to explain: {day} (UTC)\n\n"
                f"<article>\n{article['extract']}\n</article>")
        system = prompt("wikipedia_fr" if lang == "fr" else "wikipedia")
        tools = [web_search_tool(config.WIKI_MAX_SEARCHES), PUBLISH_TOOL]
        result, found_urls, _ = self._research(system, user, tools)
        result, problems = self._rewrite_if_needed(system, user, result, TRENDING_SCHEMA,
                                                   lambda r: lint.check_trending(r, lang))
        # Keep only sources that really came out of the searches.
        result["sources"] = [src for src in result.get("sources", [])
                             if src.get("url") in found_urls][:3]
        result["unchecked"] = bool(problems)
        result["problems"] = problems
        result["model"] = config.ARTICLE_MODEL
        return result

    # --- French edition: translations of the English summaries ----------------

    def topics(self, stories: list[dict]) -> dict[int, list[str]]:
        """One call for many stories: {id: ["ai", "security"]}. Stories missing from the answer are left out."""
        lines = []
        for story in stories:
            line = f"id {story['id']}: {story['title']}"
            if story.get("domain"):
                line += f" ({story['domain']})"
            if story.get("summary"):
                line += f"\n  {story['summary'][:300]}"
            lines.append(line)
        result = self._call(config.TOPIC_MODEL, prompt("topics"), "\n".join(lines), TOPICS_SCHEMA)
        wanted = {story["id"] for story in stories}
        found = {}
        for item in result.get("stories", []):
            topics = [t for t in dict.fromkeys(item.get("topics", [])) if t in TOPICS][:2]
            if item.get("id") in wanted and topics:
                found[item["id"]] = topics
        return found

    def translate_article(self, summary: dict) -> dict:
        source = {"headline": summary["headline"], "paragraphs": summary["paragraphs"],
                  "terms": [link["text"] for link in summary.get("links", [])]}
        result = self._call_checked(
            config.TRANSLATE_MODEL, prompt("translate"), self._source(source),
            TRANSLATED_ARTICLE_SCHEMA, lambda r: lint.check_article(r, min_words=0, lang="fr"))
        if not result.get("paragraphs"):
            raise NoSummary("Empty translation")
        return result

    def translate_discussion(self, discussion: dict) -> dict:
        source = {"main_view": discussion["main_view"], "disagreement": discussion.get("disagreement", ""),
                  "additions": discussion.get("additions", []),
                  "link_labels": [link["label"] for link in discussion.get("links", [])]}
        result = self._call_checked(
            config.TRANSLATE_MODEL, prompt("translate"), self._source(source),
            TRANSLATED_DISCUSSION_SCHEMA, lambda r: lint.check_discussion(r, lang="fr"))
        if len(result.get("link_labels", [])) != len(source["link_labels"]):
            result["link_labels"] = source["link_labels"]  # keep the English labels rather than mismatch them
        return result

    # --- Today tab ---------------------------------------------------------------

    def today_notes(self, material: dict[str, dict], day: str) -> dict:
        """{section: {"found", "headline", "text"}} for the sections in `material`, plus "unchecked"/"problems"."""
        sections = list(material)
        user = (f"Today's date: {day}\n\n<material>\n"
                f"{json.dumps(material, ensure_ascii=False, indent=1)}\n</material>")
        result = self._call_checked(config.ARTICLE_MODEL, prompt("today"), user, TODAY_NOTES_SCHEMA,
                                    lambda r: lint.check_today_notes(r, sections))
        notes = {}
        for note in result.get("notes", []):
            name = note.get("section")
            if name in material and name not in notes:
                found = bool(note.get("found")) and bool(note.get("text", "").strip())
                notes[name] = {"found": found, "headline": note.get("headline", "").strip().rstrip(".") if found else "",
                               "text": note.get("text", "").strip() if found else ""}
        return {"notes": notes, "unchecked": result["unchecked"], "problems": result["problems"],
                "model": result["model"]}

    def translate_today(self, texts: dict[str, str]) -> dict[str, str]:
        """French for each key. Keys missing from the answer are left out (the page shows the English)."""
        source = {"items": [{"key": k, "text": v} for k, v in texts.items()]}
        result = self._call(config.TRANSLATE_MODEL, prompt("today_fr"), self._source(source),
                            TRANSLATED_ITEMS_SCHEMA)
        return {item["key"]: item["text"].strip() for item in result.get("items", [])
                if item.get("key") in texts and item.get("text", "").strip()}

    @staticmethod
    def _source(source: dict) -> str:
        return f"<source>\n{json.dumps(source, ensure_ascii=False, indent=1)}\n</source>"

    # --- Blocked articles: Claude fetches the page, or reads other reporting ---

    def article_from_web(self, story: Story) -> dict:
        """For pages our reader can't get. Returns an article result plus "via" and "sources"."""
        user = (f"Hacker News title: {story.title}\n"
                f"Link: {story.url}\n"
                f"Today's date: {datetime.now(timezone.utc):%B %d, %Y}\n\n"
                "Our own reader could not load this page.")
        system = prompt("article") + "\n\n" + prompt("article_web")
        tools = [{"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 2,
                  "max_content_tokens": config.WEB_FETCH_MAX_TOKENS},
                 web_search_tool(2), publish_tool(ARTICLE_WEB_SCHEMA, "summary")]
        result, found_urls, fetched_urls = self._research(system, user, tools)
        if result.get("insufficient_source"):
            raise NoSummary("Nothing reliable found about this page")
        sources = [src for src in result.get("sources", []) if src.get("url") in found_urls][:3]
        story_host = (urlparse(story.url).hostname or "").removeprefix("www.")
        read_original = any((urlparse(u).hostname or "").removeprefix("www.") == story_host
                            for u in fetched_urls)
        via = "web" if result.get("based_on") == "original" and read_original else "coverage"
        min_words = config.SUMMARY_MIN_WORDS if via == "web" else 20
        result, problems = self._rewrite_if_needed(system, user, result, ARTICLE_SCHEMA,
                                                   lambda r: lint.check_article(r, min_words))
        result.update(via=via, sources=sources if via == "coverage" else [],
                      unchecked=bool(problems), problems=problems, model=config.ARTICLE_MODEL)
        return result

    def _rewrite_if_needed(self, system: str, user: str, result: dict, schema: dict, check) -> tuple[dict, list]:
        """One rewrite without tools when the style check fails: cheap, and the facts stay the same."""
        problems = check(result)
        if not problems:
            return result, problems
        draft = {key: result[key] for key in schema["properties"] if key in result}
        retry = fix_request(draft, problems)
        try:
            second = self._call(config.ARTICLE_MODEL, system, retry, schema)
        except NoSummary:
            return result, problems
        second_problems = check(second)
        if len(second_problems) <= len(problems):
            return {**result, **{k: v for k, v in second.items() if k in schema["properties"]}}, second_problems
        return result, problems

    def _research(self, system: str, user: str, tools: list[dict],
                  max_rounds: int = 6) -> tuple[dict, set[str], set[str]]:
        """Let the model search and fetch, then read what it passes to the publish tool.

        Returns the result, every address the tools returned, and the pages fetched successfully.
        """
        messages = [{"role": "user", "content": user}]
        found_urls: set[str] = set()
        fetched_urls: set[str] = set()
        container = None
        for _ in range(max_rounds):
            if not self.budget.can_afford_call():
                raise OverBudget()
            extra = {"container": container} if container else {}
            response = self.client.beta.messages.create(
                model=config.ARTICLE_MODEL,
                max_tokens=config.MAX_OUTPUT_TOKENS,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=messages,
                tools=tools,
                output_config={"effort": config.EFFORT},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                **extra,
            )
            self.budget.record(config.ARTICLE_MODEL, response.usage)
            if getattr(response, "container", None):
                container = response.container.id
            for block in response.content:
                if block.type == "web_search_tool_result" and isinstance(block.content, list):
                    found_urls.update(r.url for r in block.content if getattr(r, "url", None))
                if block.type == "web_fetch_tool_result" and getattr(block.content, "type", "") == "web_fetch_result":
                    found_urls.add(block.content.url)
                    fetched_urls.add(block.content.url)
                if block.type == "tool_use" and block.name == "publish":
                    data = block.input if isinstance(block.input, dict) else json.loads(block.input)
                    return data, found_urls, fetched_urls
            if response.stop_reason == "refusal":
                raise NoSummary("The model declined to explain this one")
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "pause_turn":
                continue  # the server resumes the search where it stopped
            messages.append({"role": "user", "content": "Call the publish tool now with what you found."})
        raise NoSummary("No result after several rounds")
