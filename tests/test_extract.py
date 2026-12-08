import httpx

from newshacker import config, extract
from newshacker.hn import Story


def story(url=None, text=None):
    return Story(id=1, title="t", url=url, text=text, by="a", score=1, comments=0, time=0)


def client_for(routes):
    def handler(request):
        status, ctype, body = routes.get(str(request.url), (404, "text/plain", ""))
        return httpx.Response(status, headers={"content-type": ctype}, text=body)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_regular_article(http):
    article = extract.fetch_article(http, story("https://blog.example.com/rust"))
    assert article.status == "full" and "version 2.0" in article.text and "Copyright" not in article.text


def test_paywall_and_video(http):
    assert extract.fetch_article(http, story("https://paywall.example.com/a")).status == "unavailable"
    video = extract.fetch_article(http, story("https://youtu.be/abc"))
    assert video.status == "unavailable" and video.kind == "video"


def test_long_article_is_cut_and_marked_partial():
    body = "<html><body><article>" + "".join(
        f"<p>Sentence number {i} about the topic at hand, with enough words to count.</p>" for i in range(3000)
    ) + "</article></body></html>"
    client = client_for({"https://long.example.com/": (200, "text/html", body)})
    article = extract.fetch_article(client, story("https://long.example.com/"))
    assert article.status == "partial" and len(article.text) <= config.ARTICLE_MAX_CHARS


def test_github_repo_uses_readme():
    readme = "# Tool\n\n" + "This tool converts files between formats quickly. " * 20
    client = client_for({"https://raw.githubusercontent.com/owner/tool/HEAD/README.md": (200, "text/plain", readme)})
    article = extract.fetch_article(client, story("https://github.com/owner/tool"))
    assert article.status == "full" and article.kind == "readme"
    assert extract.github_readme_url("https://github.com/owner/tool/issues/3") is None


def test_text_post():
    article = extract.fetch_article(httpx.Client(), story(text="Ask HN: what do you use for backups?"))
    assert article.status == "full" and article.kind == "post"
