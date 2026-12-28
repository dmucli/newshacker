# newshacker

Tech and world news, explained in plain English, in one feed that mixes three sources:

- Hacker News: the front page, with a short news-agency-style summary of each linked article. Technical terms are explained at first mention and linked to Wikipedia. Threads with more than 20 comments also get a summary of the discussion.
- Wikipedia: the 10 most-read English Wikipedia articles of the previous day, and why people looked them up.
- Daily finds: a space picture, a chart, a nature photo, an artwork, a word, the new xkcd comic, an odd place from Atlas Obscura, the top 3 most played songs and the top podcasts (with Apple Music, Apple Podcasts and Spotify links), the book most looked up on Open Library, the vote of the day in the French Assemblée nationale, the vote of the week in the European Parliament, a Polymarket question, a new article from The Conversation, The Guardian's editorial, a fact-check, and the newest article and video from Grimper, the French climbing magazine. Charts, searches, The Conversation and the fact-check follow the edition: France for the French one, the US or the English-language edition for the English one.

Each of the day's 5 top Google searches is a card of its own, with a summary of a news article about it, like a Hacker News story. The Wikipedia articles and daily finds are spread between the stories, never two in a row. Each card says where it comes from. "Past 7 days" has the same feed for each earlier day.

The site summarizes the top 20 stories and the 5 most-read Wikipedia articles. A French edition (`/fr/`, with translated summaries and French Wikipedia's own list) exists in the code but has been switched off since 26 December 2026 to save API spend. To bring it back, set `EDITIONS = ("en", "fr")` in `src/newshacker/config.py`.

The page rebuilds itself twice a day on GitHub, at 7:00 and 19:00 Paris time. Expect about €4 to €5 a day in Claude API fees with both languages, with a hard stop at €10. See [SPEC.md](SPEC.md) for the full design and cost breakdown.

## Put it online (one-time setup, about 25 minutes)

You do all of this in your web browser. No terminal needed.

### 1. Get a Claude API key

1. Go to https://platform.claude.com and sign in (or create an account).
2. Add a payment method under **Billing** if you haven't.
3. Set a monthly spending limit in the billing settings, for example 300 a month. The code stops itself at €10 a day, and this limit is a second safety net.
4. Go to **API keys**, click **Create key**, name it `newshacker`, and copy the key (it starts with `sk-ant-`). You only see it once.

### 2. Make the repository public

1. On GitHub, open this repository and click **Settings**.
2. Scroll to the bottom, **Danger Zone → Change visibility → Make public**.

The code becomes visible to anyone. Your API key does not, because it goes in the next step, which GitHub keeps secret.

### 3. Give GitHub the key

1. **Settings → Secrets and variables → Actions → New repository secret**.
2. Name: `ANTHROPIC_API_KEY`. Secret: paste the key. Click **Add secret**.

### 4. Turn on GitHub Pages

1. **Settings → Pages**.
2. Under **Build and deployment → Source**, choose **GitHub Actions**.

### 5. Run it once by hand

1. Merge the pull request that added this code, so it's on the `main` branch.
2. Open the **Actions** tab, click **Update page** in the left column, then **Run workflow → Run workflow**.
3. Wait 3 to 5 minutes. A green tick means it worked. Click the run, then the link under **deploy**. That's your page.

After that it runs by itself at 7:00 and 19:00 Paris time. Your page address is `https://<your-github-username>.github.io/newshacker/`.

### 6. Keep the time with Railway

GitHub's own schedule runs late or skips runs on quiet repositories. Its "Run workflow" button, though, starts a run within seconds. So a small cron job on [Railway](https://railway.com) presses that button for you at 7:00 and 19:00 Paris time. The page itself stays on GitHub. The job is `railway/main.py`. It runs for about a second, four times a day, and should fit in Railway's free monthly credit.

**a. Make a GitHub token that can only start workflows**

1. On GitHub, click your picture (top right) → **Settings** → **Developer settings** (bottom of the left column) → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. Name it `newshacker clock`. For **Expiration**, choose the longest option, and put a reminder in your calendar a week before that date.
3. Under **Repository access**, choose **Only select repositories** and pick `newshacker`.
4. Under **Permissions**, find **Actions** and set it to **Read and write**. Leave everything else alone.
5. Click **Generate token** and copy it (it starts with `github_pat_`). GitHub shows it only once.

**b. Create the job on Railway**

1. Go to railway.com and sign in with GitHub.
2. Click **New Project** → **Deploy from GitHub repo** and pick `newshacker`. If it isn't listed, click **Configure GitHub App** and give Railway access to that repository. The first build may fail. That's fine, the next steps fix it.
3. Click the new service, then **Settings**, and set:
   - **Root Directory**: `/railway`
   - **Watch Paths**: `/railway/**` (so the twice-daily page updates don't rebuild the job)
   - **Custom Start Command**: `python main.py`
   - **Cron Schedule**: `0 5,6,17,18 * * *`
   - **Restart Policy**: **Never**
4. Open the **Variables** tab, click **New Variable**, name it `GITHUB_TOKEN` and paste the token from step a.
5. Click **Deploy** (Railway collects your changes until you do).

Railway's clock is UTC, so the job runs at 6:00, 7:00, 18:00 and 19:00 Paris time in winter (one hour later in summer). It starts the update only on the run that falls at 7:00 or 19:00 Paris time. At the other two it logs "not an update time".

**c. Check it worked**

After the next 7:00 or 19:00, open the service's **Deployments** or **Logs** in Railway. You should see "started the Update page workflow". On GitHub, the **Actions** tab shows a new **Update page** run from that minute.

GitHub's own schedule stays on as a backup. A short first step checks the clock and the last update, so a late GitHub try after Railway already ran stops within seconds. Those skipped runs show a grey icon in Actions. That's expected.

If you set up the old **Timer** and its `timer` environment from an earlier version, you can delete the environment: **Settings → Environments → timer → Delete environment**.

### If something goes wrong

- **Red cross in Actions**: click the run, then the step with the red cross, and read the last lines. "authentication_error" means the secret is missing or mistyped (step 3). "Pages" errors usually mean step 4 wasn't done.
- **Only the `deploy` job failed** ("No artifacts named github-pages" or similar): that's GitHub Pages having a hiccup. Open the run and click **Re-run failed jobs**. It republishes the page without summarizing again.
- **No update at 7:00 or 19:00**: open the Railway service's logs. "GitHub refused (401)" means the token expired or was mistyped: make a new one (step 6a) and replace `GITHUB_TOKEN`. "(403)" means the token lacks **Actions: Read and write**. "(404)" means it can't see the `newshacker` repository.
- **Stories say "No summary yet"**: the daily budget may be used up. The last line of the run's log shows what was spent today.

## Run it on your own computer (optional)

Useful for trying prompt changes before they go live. You need Python 3.12 or newer (https://www.python.org/downloads/).

Open a terminal in the project folder, then:

```bash
python -m venv .venv                     # a private Python install for this project
source .venv/bin/activate                # on Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt      # install the libraries

pytest                                   # run the tests (no internet or API key needed)
python run.py --dry-run --limit 5        # whole pipeline, no API calls, nothing saved

export ANTHROPIC_API_KEY=sk-ant-...      # on Windows: set ANTHROPIC_API_KEY=sk-ant-...
python run.py --limit 3 --no-wikipedia --no-french   # real summaries of the top 3 stories (a few cents)
```

If the Wikipedia step says it was refused (403), Wikimedia wants to know who is asking: run `export NEWSHACKER_CONTACT=you@example.com` first. On GitHub the repository's address is sent instead, so there's nothing to do there.

Open `site/index.html` in your browser to see the result. A real run also writes `state.json`, which records what has been summarized. Delete it to start over.

## Changing things

| To change | Edit |
|---|---|
| Models, limits, daily budget | `src/newshacker/config.py` |
| How summaries are written | `prompts/article.md`, `prompts/discussion.md`, `prompts/wikipedia.md` |
| How many Wikipedia articles, which pages are skipped | `WIKI_TOP_N` and `WIKI_EXCLUDE` in `src/newshacker/config.py` |
| Topics and how stories are sorted into them | `prompts/topics.md`, `TOPICS` in `src/newshacker/summarize.py`, labels in `src/newshacker/i18n.py` |
| Which Wikipedia pages are hidden under the list (Indian film and TV) | `WIKI_FOLD` and `WIKI_FOLD_LABEL` in `src/newshacker/config.py` |
| French translations, French Wikipedia entries | `prompts/translate.md`, `prompts/wikipedia_fr.md`, `prompts/banned_fr.txt` |
| Interface text in both languages | `src/newshacker/i18n.py` |
| Turn the French edition back on | `EDITIONS` in `src/newshacker/config.py` (off since 26 December 2026) |
| What Claude does when a site blocks our reader | `prompts/article_web.md`, and `WEB_FALLBACK_PER_RUN` in `src/newshacker/config.py` (set to 0 to turn it off) |
| The daily finds: their sources, notes and French | `src/newshacker/today.py`, `src/newshacker/sources.py` (the newer eleven), `prompts/today.md`, `prompts/today_fr.md`, `templates/_today.html` |
| Turn the daily finds off for a run | `python run.py --no-today` |
| Words that are never allowed | `prompts/banned.txt` |
| Icons, fonts and the offline script | `static/` (copied into the site as is) |
| The site's address used in the RSS feed | `NEWSHACKER_SITE_URL` (only needed for a custom domain) |
| How the page looks | `templates/base.html` (layout and colours), `templates/index.html` (the feed), `templates/_hn.html`, `_wiki.html` and `_today.html` (one card each), `templates/about.html` |
| How the feed is mixed | `mix()` in `src/newshacker/render.py` |
| When it runs | `UPDATE_TIMES` in `src/newshacker/config.py` and in `railway/main.py` (keep them the same), the Cron Schedule in Railway (UTC), and the backup `cron` lines in `.github/workflows/update.yml` |
