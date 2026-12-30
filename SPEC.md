# newshacker: spec v0.6

A web page that lists the Hacker News front page and, for each story, gives a short news-agency-style summary of the linked article. Technical terms get a plain explanation at first mention and a link to Wikipedia. Once a thread passes 20 comments, it also gets a summary of the discussion.

## 1. What the reader sees

One page, refreshed twice a day (7:00 and 19:00 Paris time). For each of the top 30 stories:

```
OpenSSL flaw lets attackers read server memory                news.ycombinator.com · 812 points · 4 h
───────────────────────────────────────────────────────────────────────────────────────────────────
A bug in [OpenSSL], the free software library that encrypts traffic for a large share of websites,
lets attackers read chunks of a server's memory, researchers disclosed on Monday.

The flaw sits in the "heartbeat" feature of [TLS], the protocol behind the padlock in a browser's
address bar. ...

▸ Discussion (412 comments)          ▸ Original article          ▸ HN thread
```

The discussion block stays folded until clicked. Links in square brackets go to Wikipedia.

## 2. Writing rules (the product)

The writing is the whole product, so the rules are enforced in code as well as in the prompt.

### Article summary

- Inverted pyramid, AFP style. The first sentence says who did what, and when. Background goes last.
- 80 to 180 words. Short sentences, average under 20 words, none over 30.
- Facts only. No adjectives of value ("major", "groundbreaking", "impressive"). No speculation about what something "could mean for the industry".
- Attribute claims: "the company says", "according to the paper". If the article is an opinion piece, the summary says so in the first sentence.
- Explain each technical term once, at first mention, in an apposition of 12 words or fewer: "Rust, a programming language designed to prevent memory bugs, ...". Skip words a general reader already knows (email, app, browser).
- Up to 5 Wikipedia links per summary, first mention only.
- Headline: factual, 12 words maximum, sentence case, no question marks, no colon-subtitle tricks.

### Discussion summary

Only for threads with more than 20 comments. Four short parts, each optional:

1. Main view: what most commenters argue, in one or two sentences.
2. Disagreement: the strongest counter-position.
3. Corrections and additions: factual fixes to the article, or first-hand accounts ("a commenter who says they worked on X reports...").
4. Useful links shared in the thread (max 3).

Proportions stay vague ("most", "several", "one commenter") because counting is unreliable. No usernames.

### Banned output (checked by a linter after generation)

Words: delve, crucial, pivotal, landscape (abstract), tapestry, testament, underscore, showcase, vibrant, groundbreaking, game-changer, seamless, robust (outside engineering), leverage (as a verb), "it's worth noting", "in today's", "not just X but Y", "serves as", "stands as", plus the rest of the list in `prompts/banned.txt` (taken from Wikipedia's "Signs of AI writing" page).

Punctuation and form: no em dashes, no exclamation marks, no rhetorical questions, no closing sentence that sums up or looks ahead.

If the linter finds violations, the summary is regenerated once with the violations listed. If it still fails, it is published with a small "unchecked" flag and logged for review.

## 3. How it works

```
 7:00 and 19:00 Paris time (Railway cron starts the GitHub workflow)
        │
        ▼
 1. Fetch top 30 IDs  ──── HN Firebase API (free)
 2. Skip stories already summarized (state.json)
 3. For each new story:
      a. Fetch article  ──── direct HTTP + trafilatura (text extraction)
      b. Summarize      ──── Claude API, structured JSON output
      c. Lint           ──── local regex checks, 1 retry
      d. Verify links   ──── Wikipedia API (free): keep only titles that exist
                              and are not disambiguation pages
 4. For stories with > 20 comments and no discussion summary yet
    (or comment count tripled since the last one, max 2 passes):
      a. Fetch thread   ──── Algolia HN API (whole tree in one call)
      b. Select comments in HN rank order, up to ~15k tokens
      c. Summarize      ──── Claude API
 5. Render static HTML (Jinja template), commit state.json, deploy
```

No server and no database. The site is static files, rebuilt by a scheduled job.

### Article fetching edge cases

| Case | Handling |
|---|---|
| Normal web page | trafilatura extracts the main text |
| PDF (arXiv papers etc.) | pypdf extracts text; first 20k tokens |
| Ask HN / Show HN without link | summarize the post text |
| GitHub repo | fetch the README |
| Paywall, blocked, JS-only page, video | no article summary; show "Article not accessible" and rely on the discussion summary |
| Article over 20k tokens | summarize the first 20k tokens and mark "partial" |

The model never sees an article it could not read, so it cannot invent one.

### Wikipedia links

The model returns a list of `{text, wikipedia_title}` pairs alongside the summary. The script checks each title against the Wikipedia API (`action=query&redirects=1&prop=pageprops`). Titles that don't exist or land on a disambiguation page are dropped. The rest become links on the first matching phrase. This costs nothing and removes the risk of made-up URLs.

### Structured output

Each Claude call returns JSON validated against a schema:

```json
{
  "headline": "string",
  "summary_paragraphs": ["string"],
  "article_type": "news | opinion | paper | release | tutorial | other",
  "terms": [{"text": "OpenSSL", "wikipedia_title": "OpenSSL"}],
  "source_status": "full | partial"
}
```

## 4. Stack

| Part | Choice | Why |
|---|---|---|
| Language | Python 3.12 | readable for a beginner; best article-extraction library (trafilatura) |
| LLM | Claude API, official `anthropic` SDK | structured outputs, prompt caching |
| Scheduler | A Railway cron job that starts the GitHub workflow at 7:00 and 19:00 Paris time, with GitHub's own cron as a backup and a short check job that lets only the first start run | GitHub's cron proved late and patchy; Railway only keeps time, so the site stays free on GitHub |
| Hosting | GitHub Pages | free, deploys from the same repo |
| Secrets | `ANTHROPIC_API_KEY` in GitHub repository secrets | never in code |

Layout:

```
newshacker/
  run.py              start here: `python run.py`
  src/newshacker/
    __main__.py       one update run, start to finish
    config.py         every setting (models, limits, budget, prices)
    hn.py             fetch stories and comment trees
    extract.py        article text extraction
    summarize.py      Claude calls, lint retry
    lint.py           banned-word and style checks
    wiki.py           Wikipedia title verification and linking
    budget.py         daily spend tracking and hard stop
    state.py          state.json load/save
    render.py         HTML generation (front page, day pages, list of days)
    archive.py        history files
  prompts/
    article.md        system prompt + 3 hand-written examples
    discussion.md
    banned.txt
  templates/          base.html (layout), index.html (story list), archive.html (list of days)
  tests/              run with `pytest`
  state.json          created on first run: what's been summarized, spend per day
  archive/            one JSON file per day, last 7 days
  railway/main.py     Railway cron job: starts update.yml at 7:00 and 19:00 Paris time
  .github/workflows/
    update.yml        7:00 and 19:00 Paris: check the clock, summarize, commit state.json, publish the page
    tests.yml         runs the tests on every pull request
```

## 5. Cost

### Assumptions (estimates, to be measured in week 1)

- About 100 stories enter the top 30 each day.
- About 80 of them pass 20 comments.
- Article call: ~6.5k input tokens (5k article + 1.5k prompt), ~1.5k output tokens including the model's reasoning.
- Discussion call: ~12k input, ~1.2k output, about 2 passes per story.

### Per day, by model (Claude API list prices, December 2026)

| Setup | Articles | Discussions | Total $/day | ≈ €/day |
|---|---|---|---|---|
| Opus 5.5 for everything ($4 / $20 per M tokens) | $5.60 | $11.52 | $17.10 | €15.40 |
| Sonnet 5.5 for everything ($2 / $10) | $2.80 | $5.76 | $8.60 | €7.70 |
| Opus 5.5 articles + Sonnet 5.5 discussions, 1 pass | $5.60 | $2.90 | $8.50 | €7.60 |
| **Opus 5.5 articles + Haiku 5.5 discussions** | $5.60 | $0.30 | $5.90 | **€5.30** |
| Sonnet 5.5 articles + Haiku 5.5 discussions | $2.80 | $0.30 | $3.10 | €2.80 |
| Haiku 5.5 for everything ($0.10 / $0.50) | $0.15 | $0.30 | $0.45 | €0.40 |

Euro figures assume about €0.90 per dollar. Hosting, GitHub Actions, the HN API and the Wikipedia API are free.

Recommended starting point: Opus 5.5 for articles, since the explanatory writing is the product, and Haiku 5.5 for discussions. About €5 a day, half the budget. Week 1 includes a blind comparison on 20 stories to check whether a cheaper model is good enough for either job.

### Keeping it under €10

1. `budget.py` adds up `usage` tokens from every API response and stops calling the API once the day's spend reaches €10 (€8 before the French edition). Remaining stories show the title and link only.
2. Set a monthly spend limit in the Claude Console as a second safety net.
3. Prompt caching on the system prompt and examples (~1.5k tokens) trims input cost on every call.
4. Reasoning effort set to `low` for summaries. They don't need deep reasoning, and reasoning tokens are billed as output.

### Cheaper alternative (v2)

Generate summaries only when someone clicks a story, then cache them. Cost then follows reading, not publishing: 30 clicks a day on Opus 5.5 for everything is about $4. This needs a small server (a Cloudflare Worker, free tier) instead of a static site, so it's a second step.

## 6. Build plan

| Step | What | Time for me | What you do |
|---|---|---|---|
| 1 | Fetch HN + extract articles, print text to terminal | 1 session | run one command |
| 2 | Article summaries + linter + Wikipedia check, output to terminal | 1 session | create an API key, read 20 summaries, mark the bad ones |
| 3 | Prompt tuning from your feedback | 1–2 sessions | more reading |
| 4 | Discussion summaries | 1 session | same |
| 5 | HTML page + GitHub Actions + Pages | 1 session | add the API key to GitHub secrets, enable Pages (I'll write step-by-step instructions) |
| 6 | Week of running, cost check, model comparison | — | read the page daily, note problems |

Steps 2 and 3 matter most. The prompts get tuned against your judgment of real output.

## 7. Decisions (8 December 2026)

1. Models: Claude Opus 5.5 for articles, Claude Haiku 5.5 for discussions.
2. Language: English. Wikipedia links point to en.wikipedia.org.
3. Repository: public, so GitHub Actions and Pages cost nothing.
4. Scope: the top 30 only.
5. Refresh: every 2 hours at first, twice a day since v0.9 (section 14). A story that enters and leaves the top 30 between two runs is never summarized, so the real daily volume, and cost, should come in below the estimate in section 5.

## 8. Pictures, live previews and history (v0.3)

Pictures. Each story shows the page's own preview picture (its `og:image` tag), a YouTube thumbnail for videos, or GitHub's card for repositories. The picture is loaded from the original site, never copied, and disappears if it fails to load.

Live previews. "Show HN" projects get a "Try it here" button that opens the site in a frame inside our page. YouTube links get "Watch here". The frame only loads when the reader clicks. Before offering a preview, the script checks the site's headers (`X-Frame-Options`, `Content-Security-Policy: frame-ancestors`); many sites forbid being framed, and those get no button.

History. Every run writes the day's stories to `archive/YYYY-MM-DD.json` (UTC), with summaries and the best rank each story reached that day. The files are committed to the repo. Only the last 7 days are kept (today included); older files are deleted on the next run. The site gets a "Past days" list and one page per day, with links to the previous and next day. History starts with the first run after this change.

None of this costs API money: pictures and preview checks come from the article fetch the app already does.

## 8b. Topics

Each front-page story gets one or two topics (AI, Programming, Security, Science, Hardware, Business, Policy & law, Culture). One Haiku call per run tags every front-page story that has none yet, from its headline, site and first paragraph, so it costs about a cent a run. The topics show in each story's grey line. (A row of filter buttons above the list was removed on 23 December 2026.) The prompt is `prompts/topics.md`, the list `TOPICS` in `summarize.py`.

## 8c. Reading it: app, feed, keyboard, language

- Installable: `manifest.webmanifest` per language and a service worker (`static/sw.js`). Pages are fetched from the network first and saved, so the last pages read work offline; fonts and icons come from the saved copy.
- RSS: `feed.xml` and `fr/feed.xml`, the summarized front-page stories with their Wikipedia links and topics. The feed needs the site's address: worked out from `GITHUB_REPOSITORY`, or `NEWSHACKER_SITE_URL`.
- Keyboard: j/k next and previous story, o open, c comments, m read more, d discussion, t theme, l language, ? list.
- Language: a click on FR/EN is remembered; arriving from elsewhere on the other language's page sends you to the one you chose. A browser set to French gets a one-time offer of the French edition.
- Type: Source Serif 4 (variable, optical sizes), stored in `static/fonts/` under the SIL Open Font License, so no outside requests. Icon: a bold serif "n" with a red full stop (`static/icon.svg`, PNG sizes beside it).

## 9. Wikipedia most-read (v0.4)

A second tab lists the 10 English Wikipedia articles people read most the previous day (UTC), and says why each one was popular.

Picking the list. Wikimedia publishes the top 1,000 articles for each day, usually a few hours after midnight UTC. The script reads the top 40, then drops:

- site pages (Main Page, Special:, Portal:, File: and the like) and the standing "Deaths in" list
- pages where more than 90% of views came from desktop computers. Real readers are mostly on phones, so a page read almost only on desktop is usually a bot or a script
- disambiguation pages, which list several meanings and are not about anything in particular

It keeps the first 10 that remain, with their view counts, short description and picture.

Trend. Each article also stores its human views for the 14 days ending on the list's day (one free Wikimedia request), drawn as a small line next to the view count: flat then a jump means a sudden news spike, a slow climb means growing interest. Articles stored earlier get theirs on the next run.

Folded pages. On English Wikipedia, pages about Indian films, actors and TV shows often take half the top 10. They are recognized from the title, Wikipedia's short description and the first sentence (for example "2026 Indian film by…", "Indian actor", "Hindi-language", "Bollywood"). Such pages don't take one of the 10 places: they are kept, at most 10 a day, and shown under the list in a section closed by default, with their views and description but no explanation, so they cost nothing. Indian politics, sport and news are not folded. The patterns are `WIKI_FOLD` in `config.py`, per language; French Wikipedia has none.

Writing the entry. Each article gets one call to Opus with web search (up to 3 searches). It returns:

- a headline under 12 words, no colon, no question
- "why": what happened that day to send people to the page, with the source named
- "about": who or what the article is about, for a reader who has never heard of it
- a confidence level: clear (a news event explains it), likely (a plausible reason, not confirmed) or unclear (nothing found). The page shows "Likely reason" or "No clear reason" next to the headline when it is not clear, rather than guessing
- up to 3 sources. Only links the search actually returned are kept, so the model cannot invent a source

The text goes through the same style check as Hacker News summaries, with one rewrite if it fails. The list runs once a day, on the first run after the day's data appears. Wikimedia publishes a day a few hours after midnight UTC; until then a run uses the day before if it has not been done yet, so the tab is never two days behind. Seven days are kept in `state.json`.

Cost. About 25,000 input tokens per article once search results are counted, plus 3 searches at $0.01 each. Ten articles come to roughly $1.50 to $2.50 a day, inside the same daily cap as the rest. If the cap is hit, Wikipedia is skipped for that run and tried again on the next one.

Pages and polish for sharing:

- tabs for Hacker News, Wikipedia and About; the About page explains in plain words where the content comes from and how it is checked
- "New" badges on stories you have not seen before, remembered in your browser only
- "Updated 12 min ago" instead of a timestamp
- dark mode follows the reader's system setting, and a sun/moon button in the header switches it by hand (remembered in that browser; picking what the system already shows goes back to following it)
- link previews (title, description) when the page is pasted in chat apps
- each summary's first paragraph is shown, the rest is behind "Read more"

## 10. Getting past blocked pages (v0.5)

About one story in six could not be read: sites that block automated readers, rate limits ("error 429"), paywalls, and posts on X. The reader now tries other honest routes, cheapest first, and stops at the first that works:

1. Busy sites (429, 503): wait a few seconds and try once more.
2. Posts on X: X's public embed service (the one websites use to show a post) gives the text. If the post links to a page, that page is read too.
3. The site's RSS feed at `/feed`. Medium, WordPress and Substack blogs often put the full article there.
4. The Internet Archive's latest saved copy. The page then says "Read from the Internet Archive's copy", with a link.
5. Claude, as a last resort: it fetches the page from Anthropic's servers, which sites block less often than GitHub's. If that fails too, it searches for other reporting on the same story, attributes what it uses ("according to Reuters"), and the page says "The site blocked our reader, so this is based on other reporting", followed by links to those sources. Only links the tools actually returned are shown. If nothing reliable turns up, there is no summary.

Not done on purpose: pretending to be Google's crawler, or paywall-removal services. Paywalled articles get a summary only when the publisher's feed, the Internet Archive or other outlets make the content public.

Cost. Routes 1 to 4 are free. Route 5 costs about $0.20 per article (the fetched page, the search results and the summary) and is limited to 5 articles per run. Stories that failed before this change are tried once more.

## 11. French edition (v0.6)

Switched off on 26 December 2026 to save API spend (section 18). The code stays; `EDITIONS` in `config.py` brings it back.

The whole site exists in French under `/fr/`, with a FR/EN button in the header. Decided on 8 December 2026: Opus 5.5 translates, and the French Wikipedia tab uses French Wikipedia's own list.

Hacker News. The English summaries stay the source. After each run, every summary or discussion summary on the front page that has no French version, or whose English changed since, is translated by Opus 5.5 (`prompts/translate.md`). One call per text. The French goes through the same style check with a French banned-word list (`prompts/banned_fr.txt`) and slightly looser limits (French runs about 15% longer: 35-word sentences, 14-word headlines). Wikipedia links point to the French article when one exists, found through Wikipedia's own language links, otherwise to the English one. Until a story is translated, the French page shows the English with a short note.

Wikipedia. French Wikipedia's most-read list is a different list (French politics, French television, French sport), so it runs as its own pipeline: same bot filter, French site pages excluded (Accueil, Spécial:, Décès en...), and entries written directly in French by Opus 5.5 with web search, preferring French-language sources (`prompts/wikipedia_fr.md`). Seven days are kept, as for English.

Interface. All interface text is in `src/newshacker/i18n.py`. French typography (« », spaces before colons, "1,2 M"), French dates ("lundi 7 décembre 2026"), and a French About page.

Cost. About 140 texts a day to translate at roughly $0.015 each with Opus: about €2. French Wikipedia: about €2, like the English one. The daily cap moves from €8 to €10, the ceiling set at the start of the project. Order within a run: Hacker News, French translations, English Wikipedia, French Wikipedia. If the cap is reached, the later steps wait for the next day.

## 12. Today tab (v0.7)

A fourth tab, decided on 9 December 2026: seven small things to look at each day, from free public sources, so the site isn't only news. Code in `src/newshacker/today.py`, page in `templates/today.html`.

| Section | Source | What is shown |
|---|---|---|
| Space picture | NASA Astronomy Picture of the Day (API; `NASA_API_KEY` if set, else the shared demo key). When APOD is down, NASA's Image of the Day feed | Picture, a plain note written from NASA's text |
| Chart | Our World in Data, latest "Data Insight" (Atom feed, CC BY) | Chart and the first two paragraphs of its text |
| Nature photo | iNaturalist, Observation of the Day project. The newest one not shown in the last 7 days | Photo, names, place, a note grounded on the species' Wikipedia lead |
| Artwork | Cleveland Museum of Art open access (CC0 highlights); the Art Institute of Chicago if Cleveland is down. The day number picks one | Picture (saved on the site), artist, date, a note from the museum's text |
| 100 years ago | Library of Congress, Chronicling America: a front page from the same date 100 years ago, the Washington Evening Star when there is one | Scan, and the main story read from the OCR text. If Claude can't tell what it is, the page says so |
| Word | Wiktionary word of the day (English) | Word, part of speech, two definitions per sense. In French: "Le mot anglais du jour", definitions translated |

Each source is fetched on its own. One that fails is logged and tried again on the next run; the others are kept. Fetching is free, so it runs even when the budget is spent.

Writing. One Opus call per day writes the notes for space, nature, art and history (`prompts/today.md`), only from the material given, checked by the linter (12-word headlines, 35 to 100 words, 120 for history), with one rewrite. A section whose note fails twice is shown without one. One more call translates every English text on the page into French (`prompts/today_fr.md`); later runs translate only what's new. Images are linked from the sources, not copied, with credits.

Cost: about $0.05 to $0.10 a day. Days kept: 7, like the other tabs.

## 13. Simpler pages, artwork saved on the site (v0.8)

On 9 December 2026 a mixed front page was tried and then removed: the site opens on Hacker News again. The sentence under each tab's name ("The Hacker News front page right now", "Wikipedia's most-read articles on...") is gone; pages for a given day show the date alone. The footer keeps only the "How this works" link.

The update downloads the artwork and the site serves its own copy (`today/media/`; the works are public domain). The first live runs showed that the Art Institute of Chicago's image server refuses both other sites and GitHub's servers (403), so the artwork now comes from the Cleveland Museum of Art, whose open-access pictures are CC0. Chicago stays as a fallback. If a download fails, the page uses the museum's address.

The update workflow checks out the latest `main` rather than the commit it was queued on, so a run that waited behind another one starts from that run's saved state.

## 14. Twice a day (v0.9)

The page now updates at 7:00 and 19:00 Paris time instead of every 2 hours. The Timer workflow and its `timer` environment are removed.

Why. Each story is summarized once, the first time a run sees it in the top 30. Fewer runs see fewer stories: about 45 to 55 a day instead of about 90. Spend in the first days was $7.80 to $8.10 on full days. Twice a day should come to about €4 to €5. Wikipedia and Today run once a day either way, about €1.50 together.

The cost. A story that climbs and falls between 7:00 and 19:00 is never summarized. Discussion summaries are written earlier in a thread's life, so they draw on fewer comments.

How. GitHub's cron runs in UTC and can start late. Paris is UTC+1 in winter and UTC+2 in summer, so `update.yml` has two cron lines that cover both: one try about 8 minutes before each time and a backup about 22 minutes after, plus spare tries the check skips. A small `check` job runs `newshacker.schedule`: it finds the latest update time that has passed (allowing 10 minutes early) and compares it with `last_update` in `state.json`. The update job runs only if no update has happened since that time. Runs started by hand always go ahead. Settings: `UPDATE_TIMES`, `UPDATE_TIMEZONE` and `UPDATE_EARLY_MINUTES` in `config.py`.

## 15. A Railway clock (v0.10)

GitHub's schedule did not hold up. In the first three days of the twice-daily setup, 2 of 6 updates ran: one 2.5 hours late, one 40 minutes late, and no evening update at all. Runs started through GitHub's API had been on time throughout the 2-hour Timer period.

So the clock moved to Railway and the work stayed on GitHub. A Railway cron service (`railway/main.py`, standard library plus `tzdata`) runs at `0 5,6,17,18 * * *` UTC, which covers 7:00 and 19:00 Paris time in winter and summer. On the run that matches Paris time it calls GitHub's `workflow_dispatch` API with `source: clock`, using a fine-grained token limited to "Actions: Read and write" on this repository. That input sends the run through the same `check` job as scheduled tries, so a late GitHub try and a Railway start never update twice for one time. Starts by hand (`source: hand`, the default) always update.

Moving the whole site to Railway was considered and set aside. It would need a paid always-on web service, a volume or git pushes for `state.json` and the archive, and a new address, for no gain in reliability over a clock that only presses GitHub's button. GitHub's own cron lines stay as a backup.

## 16. One feed (v0.11)

Decided on 22 December 2026: no more tabs. The site is one feed that mixes the Hacker News front page, the latest Wikipedia most-read list (English or French, by edition) and the seven daily finds.

Mixing. `mix()` in `render.py` keeps each source's own order and spreads it evenly over the feed: item i of a list of n sits at (i + offset) / n, with offsets 0 for Hacker News, 0.5 for Wikipedia and 0.8 for the daily finds. With 30 stories, 10 articles and 7 finds the feed opens with two stories, then a Wikipedia article, two stories, a daily find, and so on to the end. While stories remain, two items that aren't stories never follow each other. Each card has a coloured line saying where it comes from ("Hacker News · No. 3", "Most read on Wikipedia · No. 2", "Artwork of the day"). There is no subtitle under the site's name and no topic filter row (removed on 23 December 2026).

Past days. `archive/YYYY-MM-DD.html` is the same feed for that day: every story seen on the front page that day, the Wikipedia list published that day (the one for the day before) and that day's finds. `archive/index.html` lists the days. The old `wikipedia/index.html` and `today/index.html` addresses forward to the feed. The RSS feed still carries the Hacker News summaries only.

## 17. More daily finds (v0.12)

Decided on 23 December 2026: eleven more daily finds, all from free public sources with no key. They live in `sources.py`; the first seven stay in `today.py`.

| Card | Source | How often |
|---|---|---|
| xkcd | `xkcd.com/info.0.json` | when a new comic is out (three a week) |
| Odd place | Atlas Obscura's feed, newest place, picture from the page | daily |
| Book | Open Library's trending list | daily, not the same book twice in 7 days |
| Assemblée nationale vote | open data (`data.assemblee-nationale.fr`), the main vote of the latest sitting day: a censure motion, then a solemn vote, then a whole text | when there is a new sitting day |
| European Parliament vote | HowTheyVote.eu, a main vote of the past 7 days, preferring one with a press release, then the most divided | once a week |
| Polymarket | Gamma API, the question on politics or the economy (no sport, no crypto) whose odds moved most among the 20 most traded | daily, not the same question twice in 7 days |
| Google searches | Google Trends RSS, top 5 by traffic, France or US | daily |
| The Conversation | French or global edition's Atom feed, newest article in the edition's language (CC BY-ND) | daily |
| Guardian editorial | `theguardian.com/profile/editorial/rss`, text read from the article page | when a new one is out |
| Fact-check | Le Monde's Les Décodeurs (French); FactCheck.org, then PolitiFact (English) | when a new one is out |

Charts, searches, The Conversation and the fact-check are stored once per edition (`trends_fr`, `trends_en`...) and never translated. Cards for music and podcasts link to Apple Music or Apple Podcasts, which open the app on Apple devices, and to a Spotify search for the title, which opens the Spotify app on phones (there is no free Spotify chart feed).

A fetcher that has nothing new raises `NothingNew`: the run logs "nothing new today" and looks again next time. Each fetcher sees the ids it already showed in the 7 days kept, so a recurring item appears once.

Claude writes notes, in the same single call as before, for the place, the book, both votes and the editorial, from the source's text only. The editorial note is attributed to the paper. The French edition translates the notes, the xkcd title and hover text, and the Polymarket question.

The Guardian, Le Monde, AFP Fact Check and PolitiFact couldn't be reached from the development container, so their fetchers are written from the feeds' documented format and checked on the first GitHub run. If one fails, the card is simply missing and the log says why. That first run (23 December, 19:00) showed AFP Fact Check refusing automated requests (403) and the PolitiFact address being wrong (404), so the English fact-check now reads FactCheck.org, then PolitiFact's fact-check feed. The Guardian and Le Monde worked.

## 18. Halving the API bill (v0.13)

Decided on 26 December 2026, with the Railway service and the GitHub workflow paused. From 14 to 24 December spend averaged about $5 a day (about €4.65). The morning run, with Wikipedia, cost about $3.20; the evening run about $1.90. Estimated split: Hacker News summaries on Opus 33%, French translations 25%, English and French Wikipedia 25%, web fallbacks 17%, Haiku discussions and the rest 3%.

Changes:

1. French edition off (`EDITIONS = ("en",)`). No translations, no French Wikipedia, no `/fr/` pages; `/fr/index.html` forwards to the English feed. The FR button, the French offer and the `l` shortcut only appear when both editions are built.
2. Sonnet 5.6 instead of Opus 5.5 for articles, Wikipedia, web fallbacks and daily-find notes. It costs half ($2 / $10 per million tokens) and keeps the server-side fallback when a safety filter declines. Discussions stay on Haiku.
3. Web fallbacks: 1 per run instead of 5.
4. Top 20 stories instead of 30.
5. Rewrites send the draft and the list of problems, not the whole article again. A rewrite used to cost as much as the first call.
6. Wikipedia: 5 articles a day instead of 10.

Expected spend: about $1.20 a day (about €1.10), down from about $5, so roughly 75% less. The cap stays at €10.

## 19. Fresher feed (v0.14)

Decided on 28 December 2026.

1. Chart of the day. Our World in Data published nothing from 19 December, so the newest Data Insight stayed the same for over a week. The chart is now the newest one not shown in the past 7 days.
2. Wikipedia. Some pages sat in the top list day after day (.xxx, Avengers: Doomsday, Dune: Part Three, the JonBenét Ramsey case). A page given a place in the list is skipped for 30 days (`WIKI_REPEAT_DAYS`) and the next one takes its place. `state.json` keeps the pages and the day they were listed in `wikipedia_shown`, for 30 days; the lists themselves still keep 7.
3. "100 years ago today" (Library of Congress front pages) is removed.
4. Most played songs: the card lists the top 3. All 10 are still stored so a song's move up or down is right.
5. Google searches. The single card with five searches is replaced by one card per search (`TRENDS_TOP_N = 5`). Google's feed gives up to three news links per search; `run_trends` reads the first one it can and summarizes it with the article prompt and model, plus a line saying why people search for it. No Claude web fallback here. About $0.01 to $0.02 a search, so about $0.10 a day.
6. Mixing. Every source is spread over the whole feed and no two items of the same kind follow each other, except Hacker News stories, at most two in a row. Each item moves a little within its slot, and the daily finds are shuffled, both seeded by the day, so the order changes from day to day but not between two runs of the same day.
7. Chess puzzle of the day (Lichess) removed, on 28 December 2026.
8. Grimper, the French climbing magazine: two cards, its newest article (news and how-to) and its newest video, from the RSS feed at grimper.com/feed/all. Only items from the past 7 days, since `seen` only covers the days kept. The cards show Grimper's own French title and lead, untranslated, with no Claude note: no API cost. 8a.nu is left out: its pages sit behind a Cloudflare bot check.

## 20. Yesterday only, saved stories, original titles (v0.15)

Decided on 28 December 2026.

1. Past days. The site has one past page, yesterday's (`PAST_DAYS_SHOWN = 1`). The front page links to it ("Yesterday"); `archive/index.html` forwards to it. The data behind it (archive/*.json, the Wikipedia lists, the daily finds) is still kept 7 days (`HISTORY_DAYS`), so that a comic, a book or a Wikipedia page isn't shown again the next day.
2. Saving. Every card gets a Save button (and the `s` key). The browser keeps a copy of the card's HTML, with absolute links, in localStorage (`newshacker-saved`), so a saved story stays readable after it leaves the site. `saved.html` lists them, newest first; Save again removes one.
5. Sync across devices. The site has no server, so saved stories sync through a secret GitHub gist in the reader's own account ("newshacker saved stories", file `newshacker-saved.json`). On the Saved page the reader pastes a fine-grained GitHub token with only the Gists permission (read and write), once per device; the first device creates the gist, the others find it. The token stays in localStorage and goes only to api.github.com. Each page load, each save or removal and each return to the tab pulls the gist, merges, and writes back only if something changed. Merging is by time: the newest save or removal of a story wins, and removals are remembered 60 days, so two devices never undo each other.
3. Story cards. The title as posted on Hacker News comes first, in bold, and our plain-English headline follows in a smaller grey line. When the two are the same, only one is shown.
4. The points count is gone from story cards.

## 21. No more music and podcast charts (v0.16)

Decided on 30 December 2026. The Apple Music and Apple Podcasts cards are removed, with their source, strings and styles. Entries already stored stay in the data until they age out and are no longer shown.

## Appendix: sample output

Written by hand to show the target style, using a real 2014 event.

> **OpenSSL flaw lets attackers read server memory**
>
> A bug in [OpenSSL](https://en.wikipedia.org/wiki/OpenSSL), the free software library that encrypts traffic for a large share of websites, lets attackers read chunks of a server's memory, researchers disclosed on Monday.
>
> The flaw sits in the "heartbeat" feature of [TLS](https://en.wikipedia.org/wiki/Transport_Layer_Security), the protocol behind the padlock in a browser's address bar. A heartbeat is a small message one computer sends another to check the connection is still open. By lying about the size of that message, an attacker can make a server send back up to 64 kilobytes of its memory. That memory can hold passwords, session cookies, or the [private keys](https://en.wikipedia.org/wiki/Public-key_cryptography) a site uses to prove its identity.
>
> The attack leaves no trace in server logs. Researchers at Google and the Finnish security firm Codenomicon found the bug independently. It has been in released versions of OpenSSL since March 2012.
>
> A fixed version, 1.0.1g, is available. Administrators need to install it and also replace their keys and certificates, which may already have leaked.
