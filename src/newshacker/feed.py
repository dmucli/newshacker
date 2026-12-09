"""RSS feed of the Hacker News front page, one per language (site/feed.xml, site/fr/feed.xml).

Each summarized story is one item. Feed readers remember what they've shown, so a
story appears once even though it stays in the feed across several updates.
"""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape

from markupsafe import Markup

from . import config
from .i18n import STRINGS


def _date(timestamp: float) -> str:
    return format_datetime(datetime.fromtimestamp(timestamp, timezone.utc))


def build(views: list[dict], now: float, lang: str = "en") -> str:
    """views: story_view() dicts for the front page, in rank order."""
    t = STRINGS[lang]
    base = config.SITE_URL and config.SITE_URL + ("" if lang == "en" else f"{lang}/")
    items = []
    for view in views:
        if not view["summary_html"]:
            continue
        body = Markup("").join(Markup("<p>{}</p>").format(Markup(p)) for p in view["summary_html"])
        body += Markup('<p><a href="{}">{}</a></p>').format(
            view["hn_url"], t["comments_on_hn"].format(n=view["comments"]))
        categories = "".join(f"\n      <category>{escape(tp['label'])}</category>" for tp in view["topics"])
        items.append(f"""    <item>
      <title>{escape(view['headline'])}</title>
      <link>{escape(view['link'])}</link>
      <guid isPermaLink="false">newshacker-hn-{view['id']}</guid>
      <pubDate>{_date(view['time'])}</pubDate>
      <comments>{escape(view['hn_url'])}</comments>{categories}
      <description>{escape(str(body))}</description>
    </item>""")
    self_link = f'\n    <atom:link href="{escape(base)}feed.xml" rel="self" type="application/rss+xml"/>' if base else ""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{escape(t['hn_title'])}</title>
    <link>{escape(base or 'index.html')}</link>
    <description>{escape(t['hn_description'])}</description>
    <language>{lang}</language>
    <lastBuildDate>{_date(now)}</lastBuildDate>{self_link}
{chr(10).join(items)}
  </channel>
</rss>
"""
