# newshacker

Tech and world news, explained in plain English. Two tabs:

- Hacker News: the front page, with a short news-agency-style summary of each linked article. Technical terms are explained at first mention and linked to Wikipedia. Threads with more than 20 comments also get a summary of the discussion.
- Wikipedia: the 10 most-read English Wikipedia articles of the previous day, and why people looked them up.

There is also a French edition at `/fr/`: the Hacker News summaries translated, and French Wikipedia's own most-read list written in French. The FR/EN button in the header switches between them.

The page rebuilds itself twice a day on GitHub, at 7:00 and 19:00 Paris time. Expect about €4 to €5 a day in Claude API fees with both languages, with a hard stop at €10. See [SPEC.md](SPEC.md) for the full design and cost breakdown.

## Put it online (one-time setup, about 15 minutes)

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

### 6. Make the clock reliable

GitHub's built-in schedule skips most runs on this repository. A second workflow, **Timer**, works around that using only GitHub: it waits 2 hours, then checks whether 7:00 or 19:00 Paris time comes before its next wake-up. If one does, it waits until about 10 minutes before that time and starts **Update page**. Then it starts itself again. If an update was missed or failed, the next wake-up starts it right away.

The 2-hour wait comes from a GitHub *environment*, which you create once:

1. **Settings → Environments**. If there is already an environment called `timer` with a 120-minute wait timer, skip to step 4.
2. Otherwise click **New environment**, name it `timer` and click **Configure environment**.
3. Tick **Wait timer**, type `120`, then click **Save protection rules**.
4. Open the **Actions** tab, click **Timer** in the left column, then **Run workflow → Run workflow**. This starts the chain.

Each wait shows up as a "deployment" in the repository's sidebar. That's expected. If the `timer` environment ever loses its wait timer, the Timer run fails with a message saying so instead of starting runs back to back. Fix the setting and start Timer again. To stop the chain, click **Timer** in the Actions tab, then the **⋯** menu, then **Disable workflow**.

The cron lines in `update.yml` stay as a spare. A short first step in **Update page** checks the clock and the last update, so a start that isn't needed stops after a few seconds. Those show up in the Actions tab with a grey icon. That's expected.

### If something goes wrong

- **Red cross in Actions**: click the run, then the step with the red cross, and read the last lines. "authentication_error" means the secret is missing or mistyped (step 3). "Pages" errors usually mean step 4 wasn't done.
- **Only the `deploy` job failed** ("No artifacts named github-pages" or similar): that's GitHub Pages having a hiccup. Open the run and click **Re-run failed jobs**. It republishes the page without summarizing again.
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
| Turn the French edition off for a run | `python run.py --no-french` |
| What Claude does when a site blocks our reader | `prompts/article_web.md`, and `WEB_FALLBACK_PER_RUN` in `src/newshacker/config.py` (set to 0 to turn it off) |
| The Today tab: its sources, notes and French | `src/newshacker/today.py`, `prompts/today.md`, `prompts/today_fr.md`, `templates/today.html` |
| Turn the Today tab off for a run | `python run.py --no-today` |
| Words that are never allowed | `prompts/banned.txt` |
| Icons, fonts and the offline script | `static/` (copied into the site as is) |
| The site's address used in the RSS feed | `NEWSHACKER_SITE_URL` (only needed for a custom domain) |
| How the page looks | `templates/base.html` (layout and colours), `templates/index.html` (stories), `templates/wikipedia.html`, `templates/about.html` |
| When it runs | `UPDATE_TIMES` and `UPDATE_TIMEZONE` in `src/newshacker/config.py` (Timer follows these), and the two spare `cron` lines in `.github/workflows/update.yml` (in UTC, so change both together) |
