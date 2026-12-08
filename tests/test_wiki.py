from newshacker import wiki


def test_redirects_missing_and_disambiguation():
    data = {"query": {
        "normalized": [{"from": "python (programming language)", "to": "Python (programming language)"}],
        "redirects": [{"from": "RSA", "to": "RSA cryptosystem"}],
        "pages": [
            {"title": "Python (programming language)"},
            {"title": "RSA cryptosystem"},
            {"title": "Mercury", "pageprops": {"disambiguation": ""}},
            {"title": "Made up thing", "missing": True},
        ]}}
    terms = [
        {"text": "Python", "wikipedia_title": "python (programming language)"},
        {"text": "RSA", "wikipedia_title": "RSA"},
        {"text": "Mercury", "wikipedia_title": "Mercury"},
        {"text": "thing", "wikipedia_title": "Made up thing"},
    ]
    links = wiki.links_from_response(data, terms)
    assert [(l.text, l.title) for l in links] == [("Python", "Python (programming language)"),
                                                  ("RSA", "RSA cryptosystem")]
    assert links[1].url == "https://en.wikipedia.org/wiki/RSA_cryptosystem"


def test_linkify_first_mention_only_and_escapes():
    links = [wiki.Link("RSA", "RSA cryptosystem", "https://en.wikipedia.org/wiki/RSA_cryptosystem")]
    html = wiki.linkify(["Keys <2048 bits> for RSA are weak.", "RSA again."], links)
    assert html[0].count("<a ") == 1 and "&lt;2048 bits&gt;" in html[0]
    assert "<a " not in html[1]


def test_linkify_whole_words_only():
    links = [wiki.Link("Go", "Go (programming language)", "https://en.wikipedia.org/wiki/Go")]
    html = wiki.linkify(["Google uses Go."], links)
    assert html[0] == 'Google uses <a href="https://en.wikipedia.org/wiki/Go" class="wiki" ' \
                      'title="Wikipedia: Go (programming language)">Go</a>.'


def test_verify_drops_missing_pages(http):
    links = wiki.verify(http, [{"text": "Rust", "wikipedia_title": "Rust (programming language)"},
                               {"text": "x", "wikipedia_title": "Nonexistent page"}])
    assert [l.title for l in links] == ["Rust (programming language)"]
