"""Settings in one place. Change values here, not in the code."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = ROOT / "prompts"
TEMPLATES_DIR = ROOT / "templates"
STATE_FILE = ROOT / "state.json"
ARCHIVE_DIR = ROOT / "archive"
SITE_DIR = ROOT / "site"
STATIC_DIR = ROOT / "static"     # fonts, icons and the offline script, copied into the site as is

# When the page updates: these times in Paris, every day (see src/newshacker/schedule.py).
# The cron lines in .github/workflows/update.yml must try a little before each of them.
UPDATE_TIMES = ("07:00", "19:00")
UPDATE_TIMEZONE = "Europe/Paris"
UPDATE_EARLY_MINUTES = 10       # may start this much before, so the page is ready on time

# Hacker News
TOP_N = 20                      # was 30 until 26 December 2026, cut to save API spend
COMMENT_THRESHOLD = 20          # summarize the discussion once a thread has more comments than this
DISCUSSION_MAX_PASSES = 2       # first pass, then one refresh
DISCUSSION_REFRESH_FACTOR = 3   # refresh when the comment count has tripled since the last pass
HISTORY_DAYS = 7               # days kept in archive/ and state.json, today included, so nothing repeats
PAST_DAYS_SHOWN = 1            # past days with a page on the site: yesterday only
FORGET_AFTER_DAYS = 3           # drop stories from state.json this long after they leave the top 30

# Models (see SPEC.md section 5)
ARTICLE_MODEL = "claude-sonnet-5-6"   # Opus 5.5 until 26 December 2026; Sonnet costs half
DISCUSSION_MODEL = "claude-haiku-5-5"
EFFORT = "low"
MAX_OUTPUT_TOKENS = 8000

# Input limits, in characters (about 4 characters per token)
ARTICLE_MAX_CHARS = 80_000      # ~20k tokens; longer articles are cut and marked "partial"
ARTICLE_MIN_CHARS = 400         # less than this is treated as "not accessible"
BUSY_WAIT_MAX = 8.0             # seconds to wait before retrying a site that answers "too many requests"
FEED_MAX_BYTES = 5_000_000      # ignore RSS feeds bigger than this
# When a site refuses us and its feed and the Internet Archive don't help, Claude fetches
# the page from Anthropic's servers, or summarizes other reporting on the story.
WEB_FALLBACK_PER_RUN = 1        # about $0.08 each on Sonnet (was 5 until 26 December 2026)
WEB_FETCH_MAX_TOKENS = 20_000
COMMENTS_MAX_CHARS = 60_000     # ~15k tokens of comments per discussion summary
COMMENT_MAX_CHARS = 1_500       # a single comment is cut after this
REPLIES_PER_COMMENT = 3
REPLY_DEPTH = 2

# Writing limits (checked by lint.py)
HEADLINE_MAX_WORDS = 12
SENTENCE_MAX_WORDS = 30
SUMMARY_MIN_WORDS = 80
SUMMARY_MAX_WORDS = 180
MAX_WIKI_LINKS = 5

# Wikipedia most-read (see SPEC.md section 9)
TRENDS_TOP_N = 5                # Google searches a day, each summarized as its own card
SONGS_SHOWN = 3                 # songs listed on the card; all 10 are kept to show moves
WIKI_REPEAT_DAYS = 30           # an article explained once is skipped for this many days
WIKI_TOP_N = 5                  # articles summarized per day (was 10 until 26 December 2026)
WIKI_CANDIDATES = 40            # how far down the raw list to look for 10 good ones
WIKI_MAX_SEARCHES = 3           # web searches allowed per article
WIKI_DESKTOP_MAX_SHARE = 0.9    # above this share of desktop views, the spike is probably automated
WIKI_EXCLUDE = ("Main_Page", "Deaths_in_", "Wikipedia", "Special:", "Portal:", "File:", "Help:",
                "Talk:", "Category:", "Template:", "User:", "Draft:", "-", "Undefined")
# Pages folded away under the list by default, per language (regular expressions,
# matched against the title, Wikipedia's short description and the first sentence).
# They are listed with their views but not explained, so they cost nothing.
# On English Wikipedia, Indian film and TV pages often fill half the top 10.
WIKI_FOLD = {
    "en": (
        r"\bIndian\b[^.;]{0,40}\b(?:films?|cinema|actor|actress|actors|singer|playback singer|television|TV"
        r"|web series|series|soap opera|director|filmmaker|producer|composer|music director|lyricist"
        r"|screenwriter|dancer|model|comedian|YouTuber|rapper|reality show)\b",
        r"\b(?:Hindi|Telugu|Tamil|Malayalam|Kannada|Marathi|Bengali|Punjabi|Bhojpuri|Gujarati|Odia)-language\b",
        r"\b(?:Bollywood|Tollywood|Kollywood|Mollywood|Bigg Boss)\b",
    ),
}
WIKI_FOLD_LABEL = {"en": "Indian film and TV"}
WIKI_TREND_DAYS = 14            # days of views drawn as a small line next to the count
WIKI_FOLD_MAX = 10              # folded pages kept per day, at most
WIKI_SUMMARY_MIN_WORDS = 50
WIKI_SUMMARY_MAX_WORDS = 160

# Today tab (see SPEC.md section 12): seven daily features from free public sources.
TODAY_NOTE_WORDS = {"other": (35, 100)}   # a little looser than the prompt asks
AN_LEGISLATURE = 17             # Assemblée nationale term whose votes the feed reads
TODAY_NOTE_TRIES = 2            # calls per day for a section's note before giving up on it

# Editions built. French was switched off on 26 December 2026 to save API spend: put "fr"
# back to bring back the translated summaries, French Wikipedia's list and the /fr/ pages.
EDITIONS = ("en",)

# French edition (site/fr/), when "fr" is in EDITIONS. Hacker News summaries are translated from the English;
# the Wikipedia tab is French Wikipedia's own most-read list, written in French.
TRANSLATE_MODEL = ARTICLE_MODEL
TOPIC_MODEL = DISCUSSION_MODEL   # one cheap call per run tags the new front-page stories
WIKI_FR_EXCLUDE = ("Wikipédia:Accueil_principal", "Accueil", "Spécial:", "Special:", "Wikipédia",
                   "Portail:", "Fichier:", "Aide:", "Discussion:", "Catégorie:", "Modèle:",
                   "Utilisateur:", "Projet:", "Décès_en_", "Décès_", "-", "Undefined")
# French runs about 15% longer than English, so its limits are a little looser.
LIMITS = {
    "en": {"headline": HEADLINE_MAX_WORDS, "sentence": SENTENCE_MAX_WORDS,
           "summary": (SUMMARY_MIN_WORDS, SUMMARY_MAX_WORDS),
           "wiki": (WIKI_SUMMARY_MIN_WORDS, WIKI_SUMMARY_MAX_WORDS)},
    "fr": {"headline": 14, "sentence": 35, "summary": (90, 215), "wiki": (55, 190)},
}

# Budget. The script stops calling the API once today's spend reaches the cap.
DAILY_CAP_EUR = 10.0
EUR_PER_USD = 0.90              # update now and then
# USD per million tokens: (input, output). Cache writes cost 1.25x input, cache reads 0.1x.
PRICES_USD_PER_MTOK = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    # Refusal fallbacks may run on these; priced here so the budget stays honest.
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
}
WEB_SEARCH_USD_PER_SEARCH = 0.01   # $10 per 1,000 searches
# Worst case for a single call, used to decide whether there's room for one more.
WORST_CASE_CALL_USD = 0.60

# Network
HTTP_TIMEOUT = 20.0
# Wikimedia refuses automated requests that don't say who is asking and how to reach
# them. On GitHub the repository's public address is used; on your own computer, set
# NEWSHACKER_CONTACT to an email or a URL if Wikipedia refuses your requests.
_CONTACT = os.environ.get("NEWSHACKER_CONTACT") or (
    f"https://github.com/{os.environ['GITHUB_REPOSITORY']}" if os.environ.get("GITHUB_REPOSITORY") else "")
USER_AGENT = f"newshacker/0.2 ({_CONTACT or 'personal news summarizer'})"

# The site's public address, for the RSS feed. On GitHub it's worked out from the
# repository name (https://<owner>.github.io/<repo>/). Set NEWSHACKER_SITE_URL for a custom domain.
def _site_url() -> str:
    url = os.environ.get("NEWSHACKER_SITE_URL", "")
    if not url and "/" in os.environ.get("GITHUB_REPOSITORY", ""):
        owner, repo = os.environ["GITHUB_REPOSITORY"].split("/", 1)
        url = f"https://{owner.lower()}.github.io/{repo}/"
    return url if not url or url.endswith("/") else url + "/"


SITE_URL = _site_url()
