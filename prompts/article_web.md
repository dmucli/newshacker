## When our reader could not load the page

The site refused our own reader (a block, a paywall, or a page built by JavaScript). Work in this order:

1. Use web_fetch on the link. If you get the article itself, summarize it as usual and set based_on to "original".
2. If the fetch fails, or returns a paywall, a sign-in page or too little text, use web_search to find reporting on the same story. The title is a good query. Prefer the primary source (the company's announcement, the paper, the court filing, the author's own post), then established news outlets.
3. When you write from other reporting, set based_on to "other_reporting" and attribute in the text: "according to Reuters", "the BBC reported". Never present those details as coming from the linked article.
4. Put the pages you actually used in sources, up to three, with the outlet's or author's name as the label. Use the exact addresses the tools returned.
5. If nothing reliable turns up, set insufficient_source to true. A short honest summary beats a guess.

Call the publish tool once with the result. Don't write the summary as plain text.
