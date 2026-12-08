"""Run one update: fetch the front page, summarize what's new, rebuild the page.

    python -m newshacker               normal run (needs ANTHROPIC_API_KEY)
    python -m newshacker --dry-run     no API calls, placeholder summaries, nothing saved
    python -m newshacker --limit 5     only the top 5 stories
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import asdict

import anthropic
import httpx

from . import archive, config, extract, hn, render, state as state_store, wiki, wikitop
from .budget import Budget
from .summarize import NoSummary, OverBudget, Summarizer

MAX_FETCH_ATTEMPTS = 2
READER_VERSION = 2  # bump when the reader learns new ways in, to retry stories that failed


def log(message: str) -> None:
    print(message, flush=True)


def needs_discussion(entry: dict, comments: int) -> bool:
    if comments <= config.COMMENT_THRESHOLD:
        return False
    previous = entry.get("discussion")
    if not previous:
        return True
    return (previous.get("passes", 1) < config.DISCUSSION_MAX_PASSES
            and comments >= previous["comment_count"] * config.DISCUSSION_REFRESH_FACTOR)


def remember_media(entry: dict, article: extract.Article) -> None:
    if article.image:
        entry["image"] = article.image
    if article.embed_url:
        entry["embed_url"] = article.embed_url
    entry["media_checked"] = True


def update_story(http: httpx.Client, summarizer, entry: dict, story: hn.Story,
                 discussions: bool, web_slots: dict | None = None) -> None:
    # --- Article -------------------------------------------------------------
    attempts = entry.get("fetch_attempts", 0)
    if entry.get("reader_version", 1) < READER_VERSION and entry.get("article_status") == "unavailable":
        attempts = 0  # the reader learned new routes since this story failed: try again
    article = None
    if "summary" not in entry and attempts < MAX_FETCH_ATTEMPTS:
        if not summarizer.budget.can_afford_call():
            raise OverBudget()
        article = extract.fetch_article(http, story)
        entry["fetch_attempts"] = attempts + 1
        entry["reader_version"] = READER_VERSION
        entry["article_status"] = article.status
        entry["read_via"], entry["read_via_url"] = article.via, article.via_url
        remember_media(entry, article)
        result = None
        if article.status == "unavailable":
            entry["no_summary_reason"] = f"Article not accessible ({article.reason.lower()})"
            log(f"  article: unavailable, {article.reason}")
            if article.retryable and web_slots is not None:
                if web_slots["left"] <= 0:
                    entry["fetch_attempts"] = attempts  # no turn left this run; doesn't count
                else:
                    web_slots["left"] -= 1
                    try:
                        result = summarizer.article_from_web(story)
                    except NoSummary as error:
                        entry["fetch_attempts"] = MAX_FETCH_ATTEMPTS
                        log(f"  article: Claude could not get it either, {error}")
                    except anthropic.APIError as error:
                        log(f"  article: Claude API error ({type(error).__name__}), will retry next run")
        else:
            try:
                result = summarizer.article(story, article)
            except NoSummary as error:
                entry["no_summary_reason"] = f"No summary ({error})"
                entry["fetch_attempts"] = MAX_FETCH_ATTEMPTS  # don't pay for it twice
                log(f"  article: no summary, {error}")
        if result is not None:
            try:
                links = wiki.verify(http, result.get("terms", []))
            except httpx.HTTPError as error:
                log(f"  wikipedia check failed ({type(error).__name__}), no links this time")
                links = []
            entry["summary"] = {
                "headline": result["headline"],
                "paragraphs": result["paragraphs"],
                "article_type": result["article_type"],
                "links": [asdict(link) for link in links],
                "unchecked": result["unchecked"],
                "problems": result["problems"],
                "model": result["model"],
                "via": result.get("via"),
                "sources": result.get("sources", []),
            }
            entry.pop("no_summary_reason", None)
            flag = " (UNCHECKED: " + "; ".join(result["problems"]) + ")" if result["unchecked"] else ""
            via = f" via {result['via']}" if result.get("via") else ""
            log(f"  article{via}: {result['headline']} [{len(links)} links]{flag}")

    # --- Picture and live preview (also fills in stories summarized before this existed) ---
    if "media_checked" not in entry:
        remember_media(entry, article or extract.fetch_article(http, story))

    # --- Discussion ----------------------------------------------------------
    if discussions and needs_discussion(entry, story.comments):
        tree = hn.fetch_comment_tree(http, story.id)
        comments_text, included = hn.select_comments(tree, story.kids)
        if included == 0:
            return
        try:
            result = summarizer.discussion(story, comments_text)
        except NoSummary as error:
            log(f"  discussion: no summary, {error}")
            return
        passes = entry.get("discussion", {}).get("passes", 0) + 1
        entry["discussion"] = {
            "main_view": result["main_view"],
            "disagreement": result["disagreement"],
            "additions": result["additions"],
            "links": result["links"],
            "unchecked": result["unchecked"],
            "problems": result["problems"],
            "model": result["model"],
            "comment_count": story.comments,
            "comments_read": included,
            "passes": passes,
        }
        log(f"  discussion: pass {passes}, {included} comments read")


def run(http: httpx.Client, summarizer, data: dict, limit: int | None = None,
        discussions: bool = True) -> bool:
    """Update `data` in place. Returns True if the daily budget ran out."""
    ids = hn.top_story_ids(http)[: limit or config.TOP_N]
    data["front_page"] = ids
    over_budget = False
    now = time.time()
    web_slots = {"left": config.WEB_FALLBACK_PER_RUN}
    for rank, story_id in enumerate(ids, start=1):
        try:
            story = hn.fetch_story(http, story_id)
        except httpx.HTTPError as error:
            log(f"{rank:>2}. #{story_id}: could not load ({type(error).__name__})")
            continue
        if story is None:
            continue
        entry = data["stories"].setdefault(str(story.id), {})
        entry.update(id=story.id, title=story.title, url=story.url, hn_url=story.hn_url, by=story.by,
                     score=story.score, comments=story.comments, time=story.time, last_seen=now,
                     best_rank=min(entry.get("best_rank", rank), rank))
        log(f"{rank:>2}. {story.title} ({story.comments} comments)")
        if over_budget:
            continue
        try:
            update_story(http, summarizer, entry, story, discussions, web_slots)
        except OverBudget:
            over_budget = True
            log("  daily budget reached, no more summaries today")
        except httpx.HTTPError as error:
            log(f"  network error ({type(error).__name__}), will retry next run")
    return over_budget


def run_wikipedia(http: httpx.Client, summarizer, data: dict, now=None) -> bool:
    """Explain yesterday's most-read Wikipedia articles, once. Returns True if the budget ran out."""
    days = data.setdefault("wikipedia", {})
    day = wikitop.latest_day(now)
    record = days.get(day)
    if record is None:
        try:
            picked = wikitop.pick(http, day)
        except httpx.HTTPError as error:
            detail = (f"{error.response.status_code} from {error.request.url}"
                      if isinstance(error, httpx.HTTPStatusError) else type(error).__name__)
            log(f"Wikipedia: could not load the list ({detail}), will retry next run")
            return False
        if picked is None:
            log(f"Wikipedia: the list for {day} is not published yet")
            return False
        record = days[day] = {"day": day, "articles": picked}
    todo = [a for a in record["articles"] if "summary" not in a and not a.get("failed")]
    if todo:
        log(f"\nWikipedia, {day}: {len(todo)} articles to explain")
    for article in todo:
        try:
            result = summarizer.trending(article, day)
        except OverBudget:
            log("  daily budget reached, no more Wikipedia summaries today")
            return True
        except NoSummary as error:
            article["failed"] = str(error)
            log(f"  {article['title']}: no summary, {error}")
            continue
        except anthropic.APIError as error:
            # Never let this step break the Hacker News page. Retried on the next run.
            log(f"  Wikipedia stopped for this run, Claude API error: {error}")
            return False
        try:
            links = wiki.verify(http, result.get("terms", []))
        except httpx.HTTPError:
            links = []
        article["summary"] = {key: result[key] for key in
                              ("headline", "why", "about", "confidence", "sources", "unchecked", "problems", "model")}
        article["summary"]["links"] = [asdict(link) for link in links]
        log(f"  {article['title']}: {result['headline']} ({result['confidence']})")
    for old_day in sorted(days)[:-config.HISTORY_DAYS]:
        del days[old_day]
    return False


class DryRunSummarizer:
    """Stands in for Claude so the whole pipeline can be tested for free."""

    def __init__(self):
        self.budget = Budget({})

    def article(self, story, article):
        first = article.text[:400].rsplit(" ", 1)[0]
        return {"headline": story.title, "paragraphs": [f"[Dry run, no API call] {first}..."],
                "article_type": "other", "terms": [], "unchecked": False, "problems": [], "model": "dry-run"}

    def article_from_web(self, story):
        raise NoSummary("dry run: no web fetch")

    def trending(self, article, day):
        return {"headline": f"[Dry run] {article['title']}", "why": "No search in a dry run.",
                "about": article["extract"][:300], "confidence": "unclear", "terms": [], "sources": [],
                "unchecked": False, "problems": [], "model": "dry-run"}

    def discussion(self, story, comments_text):
        return {"main_view": f"[Dry run] {len(comments_text)} characters of comments selected.",
                "disagreement": "", "additions": [], "links": [], "unchecked": False,
                "problems": [], "model": "dry-run"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="newshacker", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="no API calls, nothing saved")
    parser.add_argument("--limit", type=int, help="only the top N stories")
    parser.add_argument("--no-discussions", action="store_true", help="skip comment summaries")
    parser.add_argument("--no-wikipedia", action="store_true", help="skip Wikipedia's most-read articles")
    args = parser.parse_args(argv)

    data = state_store.load()
    if args.dry_run:
        data["stories"] = {}  # start fresh so every story goes through the pipeline
        summarizer = DryRunSummarizer()
    else:
        summarizer = Summarizer(anthropic.Anthropic(), Budget(data["spend_usd"]))

    headers = {"User-Agent": config.USER_AGENT}
    with httpx.Client(timeout=config.HTTP_TIMEOUT, headers=headers, follow_redirects=True) as http:
        try:
            over_budget = run(http, summarizer, data, limit=args.limit, discussions=not args.no_discussions)
            if not over_budget and not args.no_wikipedia:
                over_budget = run_wikipedia(http, summarizer, data)
        except httpx.HTTPError as error:
            log(f"Could not reach Hacker News ({error}). Nothing was changed.")
            return 1

    if not args.dry_run:
        archive.update(data, time.time())
    render.write_site(data, over_budget)
    spent = summarizer.budget.spent_today_usd
    log(f"\nPage written to {config.SITE_DIR / 'index.html'}")
    log(f"Spent today: ${spent:.2f} (about €{spent * config.EUR_PER_USD:.2f}) "
        f"of a €{config.DAILY_CAP_EUR:.0f} cap")
    if not args.dry_run:
        state_store.save(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
