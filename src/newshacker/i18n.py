"""Every piece of interface text, in English and French. Summaries themselves live in state.json."""

from __future__ import annotations

from datetime import datetime

LANGS = ("en", "fr")

DAYS_FR = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MONTHS_FR = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
             "septembre", "octobre", "novembre", "décembre")
MONTHS_FR_SHORT = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août",
                   "sept.", "oct.", "nov.", "déc.")

STRINGS = {
    "en": {
        "lang": "en",
        "tagline": "Tech and world news, explained in plain English.",
        "tab_hn": "Hacker News", "tab_wiki": "Wikipedia", "tab_about": "About",
        "sections": "Sections",
        "updated": "Updated",
        "switch_label": "Lire en français", "switch_short": "FR", "switch_lang": "fr",
        "footer": "Summaries are written by Claude and checked automatically. Nobody reviews them before "
                  "they go up, so check the original before relying on a detail.",
        "how": "How this works",
        "rss": "RSS feed", "keys_hint": "Press ? for keyboard shortcuts.",
        "keys_title": "Keyboard shortcuts",
        "keys": [["j / k", "Next / previous story"], ["o", "Open the article in a new tab"],
                 ["c", "Open the comments on Hacker News"], ["m", "Read more / less"],
                 ["d", "Show / hide what commenters say"], ["t", "Light / dark mode"],
                 ["l", "Lire en français"], ["?", "Show this list"], ["Esc", "Close"]],
        "over_budget": "Today's budget was reached, so some items have no summary until tomorrow.",
        "js": {"just_now": "just now", "min": "{n} min ago", "h": "{n} h ago",
               "to_dark": "Switch to dark mode", "to_light": "Switch to light mode"},
        # Hacker News
        "hn_title": "newshacker: Hacker News in plain English",
        "hn_description": "The Hacker News front page, summarized in plain English, with technical terms explained.",
        "hn_intro": "The Hacker News front page right now.",
        "topics": {"ai": "AI", "programming": "Programming", "security": "Security", "science": "Science",
                   "hardware": "Hardware", "business": "Business", "policy": "Policy & law", "culture": "Culture"},
        "all_topics": "All", "filter_label": "Filter by topic",
        "hn_day_title": "newshacker: Hacker News, {day}",
        "hn_day_intro": "Every story on the front page on {day} (UTC), best-ranked first.",
        "hn_days_title": "newshacker: Hacker News, past days",
        "hn_days_intro": "The last {n} days of the Hacker News front page.",
        "all_days": "All days", "past_days": "Past 7 days", "front_now": "Front page now",
        "stories": "stories", "no_days": "No past days yet.", "other_days": "Other days",
        "new": "New", "points": "points", "comments_on_hn": "{n} comments on HN",
        "original_title": "Original title: “{title}”", "read_more": "Read more",
        "partial": "Summary of the first part of a long article.",
        "unchecked": "This summary failed an automatic style check.",
        "discussion_below": "The discussion summary is below.",
        "watch_here": "Watch here", "try_here": "Try it here", "preview_of": "Preview of {title}",
        "open_tab": "Open in a new tab", "if_blank": "if the preview stays blank.",
        "commenters": "What commenters say ({n} comments)", "disagreement": "Disagreement",
        "added": "Added by commenters", "links_shared": "Links shared",
        "untranslated": "",
        "no_summary_yet": "No summary yet",
        "blocked_note": "The site blocked our reader, so this is based on other reporting",
        "archive_note": "Read from the <a href=\"{url}\">Internet Archive's copy</a> of the page.",
        "ago_min": "{n} min ago", "ago_h": "{n} h ago", "ago_d": "{n} days ago",
        # Wikipedia
        "wiki_title": "newshacker: Wikipedia's most read",
        "wiki_description": "Why people read these Wikipedia articles yesterday, explained in plain English.",
        "wiki_intro": "Wikipedia's most-read articles on {day}, and why people looked them up.",
        "wiki_intro_none": "Wikipedia's most-read articles of the previous day, and why people looked them up.",
        "views": "views", "likely": "Likely reason", "unclear": "No clear reason", "sources": "Sources",
        "no_explanation": "No explanation", "coming": "Explanation coming in the next update.",
        "not_ready": "The list for the latest day isn't ready yet. Wikipedia publishes it a few hours "
                     "after midnight UTC.",
        "fold_summary": "{label}: {n} hidden",
        "spark_label": "Views per day over {days} days: {first} on the first day, {last} on the last, peak {peak}",
        "fold_note": "Hidden by default because these pages often fill half the list. "
                     "Listed by views, without an explanation.",
        # Front page
        "tab_home": "Front page",
        "home_title": "newshacker: the day in plain English",
        "home_description": "Tech news, what the world is reading on Wikipedia, and things to look at, "
                            "explained in plain English.",
        "home_intro": "A bit of everything: the top of Hacker News, today's pictures and puzzle, and what "
                      "the world read on Wikipedia.",
        "home_all_hn": "All {n} stories", "home_all_today": "All seven", "home_all_wiki": "Top 10",
        "home_wiki": "Most read on Wikipedia",
        # Today
        "tab_today": "Today",
        "today_title": "newshacker: today",
        "today_description": "A space picture, a chart, a nature photo, an artwork, a front page from 100 years ago, "
                             "a word and a chess puzzle, every day.",
        "today_intro": "Seven things to look at on {day}, from public collections. A new set every day (UTC).",
        "today_none": "Nothing here yet. The first update after midnight UTC fills this page.",
        "kicker": {"space": "Space picture of the day", "chart": "Chart of the day", "nature": "Nature photo of the day",
                   "art": "Artwork of the day", "history": "100 years ago today", "word": "Word of the day",
                   "chess": "Chess puzzle of the day"},
        "source": {"apod": "NASA, Astronomy Picture of the Day", "iotd": "NASA, Image of the Day",
                   "chart": "Our World in Data", "nature": "iNaturalist, Observation of the Day",
                   "art": "Art Institute of Chicago", "art_cleveland": "Cleveland Museum of Art",
                   "history": "Library of Congress, Chronicling America",
                   "word": "Wiktionary", "chess": "Lichess"},
        "image_credit": "Image", "photo_credit": "Photo", "seen_in": "Photographed in {place}",
        "public_domain": "public domain", "cc_by": "CC BY",
        "front_page_of": "Front page of {paper}, {day}",
        "story_unread": "The main story couldn't be read automatically from the scan. Open the page to read it.",
        "untranslated_note": "",
        "white_to_move": "White to move", "black_to_move": "Black to move",
        "find_best": "Find the best move.", "rating": "Puzzle rating {n}",
        "last_move": "The opponent's last move is highlighted.",
        "solution": "Show the solution", "solve_on": "Solve it on Lichess",
        "pos": {},
        "board_label": "Chess position, {side}",
        "about_title": "newshacker: how it works",
    },
    "fr": {
        "lang": "fr",
        "tagline": "L'actualité tech et du monde, expliquée simplement.",
        "tab_hn": "Hacker News", "tab_wiki": "Wikipédia", "tab_about": "À propos",
        "sections": "Rubriques",
        "updated": "Mis à jour",
        "switch_label": "Read in English", "switch_short": "EN", "switch_lang": "en",
        "footer": "Les résumés sont écrits par Claude, en anglais puis traduits, et vérifiés automatiquement. "
                  "Personne ne les relit avant publication : vérifiez l'original avant de vous fier à un détail.",
        "how": "Comment ça marche",
        "rss": "Flux RSS", "keys_hint": "Tapez ? pour les raccourcis clavier.",
        "keys_title": "Raccourcis clavier",
        "keys": [["j / k", "Article suivant / précédent"], ["o", "Ouvrir l'article dans un nouvel onglet"],
                 ["c", "Ouvrir les commentaires sur Hacker News"], ["m", "Lire la suite / réduire"],
                 ["d", "Afficher / masquer les commentaires résumés"], ["t", "Mode clair / sombre"],
                 ["l", "Read in English"], ["?", "Afficher cette liste"], ["Échap", "Fermer"]],
        "over_budget": "Le budget du jour est atteint : certains articles n'auront pas de résumé avant demain.",
        "js": {"just_now": "à l'instant", "min": "il y a {n} min", "h": "il y a {n} h",
               "to_dark": "Passer en mode sombre", "to_light": "Passer en mode clair"},
        # Hacker News
        "hn_title": "newshacker : Hacker News expliqué simplement",
        "hn_description": "La une de Hacker News résumée en français, avec les termes techniques expliqués.",
        "hn_intro": "La une de Hacker News en ce moment.",
        "topics": {"ai": "IA", "programming": "Programmation", "security": "Sécurité", "science": "Sciences",
                   "hardware": "Matériel", "business": "Économie", "policy": "Droit et politique", "culture": "Culture"},
        "all_topics": "Tout", "filter_label": "Filtrer par sujet",
        "hn_day_title": "newshacker : Hacker News, {day}",
        "hn_day_intro": "Tous les articles passés en une le {day} (UTC), les mieux classés d'abord.",
        "hn_days_title": "newshacker : Hacker News, jours précédents",
        "hn_days_intro": "Les {n} derniers jours de la une de Hacker News.",
        "all_days": "Tous les jours", "past_days": "7 derniers jours", "front_now": "La une maintenant",
        "stories": "articles", "no_days": "Pas encore de jours précédents.", "other_days": "Autres jours",
        "new": "Nouveau", "points": "points", "comments_on_hn": "{n} commentaires sur HN",
        "original_title": "Titre original : « {title} »", "read_more": "Lire la suite",
        "partial": "Résumé de la première partie d'un long article.",
        "unchecked": "Ce résumé n'a pas passé la vérification de style automatique.",
        "discussion_below": "Le résumé de la discussion figure plus bas.",
        "watch_here": "Regarder ici", "try_here": "Essayer ici", "preview_of": "Aperçu de {title}",
        "open_tab": "Ouvrir dans un nouvel onglet", "if_blank": "si l'aperçu reste vide.",
        "commenters": "Ce que disent les commentateurs ({n} commentaires)", "disagreement": "Désaccord",
        "added": "Apports des commentateurs", "links_shared": "Liens partagés",
        "untranslated": "Pas encore traduit : version anglaise en attendant la prochaine mise à jour.",
        "no_summary_yet": "Pas encore de résumé",
        "blocked_note": "Le site a bloqué notre lecteur : ce résumé s'appuie sur d'autres médias",
        "archive_note": "Lu dans la <a href=\"{url}\">copie de l'Internet Archive</a>.",
        "ago_min": "il y a {n} min", "ago_h": "il y a {n} h", "ago_d": "il y a {n} jours",
        # Wikipedia
        "wiki_title": "newshacker : les articles les plus lus de Wikipédia",
        "wiki_description": "Pourquoi ces articles de Wikipédia en français ont été lus hier, expliqué simplement.",
        "wiki_intro": "Les articles les plus lus de Wikipédia en français le {day}, et pourquoi.",
        "wiki_intro_none": "Les articles les plus lus de Wikipédia en français la veille, et pourquoi.",
        "views": "vues", "likely": "Raison probable", "unclear": "Pas de raison claire", "sources": "Sources",
        "no_explanation": "Pas d'explication", "coming": "Explication à la prochaine mise à jour.",
        "not_ready": "La liste de la veille n'est pas encore prête. Wikipédia la publie quelques heures "
                     "après minuit UTC.",
        "fold_summary": "{label} : {n} masqués",
        "spark_label": "Vues par jour sur {days} jours : {first} le premier jour, {last} le dernier, pic à {peak}",
        "fold_note": "Masqués par défaut, car ces pages occupent souvent la moitié de la liste. "
                     "Classés par vues, sans explication.",
        # Front page
        "tab_home": "À la une",
        "home_title": "newshacker : la journée expliquée simplement",
        "home_description": "L'actualité tech, ce que le monde lit sur Wikipédia et des choses à découvrir, "
                            "expliqués simplement.",
        "home_intro": "Un peu de tout : le haut de Hacker News, les images et le problème du jour, et ce que "
                      "les lecteurs de Wikipédia ont consulté.",
        "home_all_hn": "Les {n} articles", "home_all_today": "Les sept", "home_all_wiki": "Le top 10",
        "home_wiki": "Les plus lus sur Wikipédia",
        # Today
        "tab_today": "Aujourd'hui",
        "today_title": "newshacker : aujourd'hui",
        "today_description": "Une image de l'espace, un graphique, une photo de nature, une œuvre, une une d'il y a "
                             "cent ans, un mot anglais et un problème d'échecs, chaque jour.",
        "today_intro": "Sept choses à découvrir le {day}, tirées de collections publiques. Une nouvelle sélection "
                       "chaque jour (UTC).",
        "today_none": "Rien pour l'instant. La première mise à jour après minuit UTC remplit cette page.",
        "kicker": {"space": "L'image de l'espace", "chart": "Le graphique du jour", "nature": "La photo nature du jour",
                   "art": "L'œuvre du jour", "history": "Il y a 100 ans", "word": "Le mot anglais du jour",
                   "chess": "Le problème d'échecs du jour"},
        "source": {"apod": "NASA, Astronomy Picture of the Day", "iotd": "NASA, Image of the Day",
                   "chart": "Our World in Data", "nature": "iNaturalist, Observation of the Day",
                   "art": "Art Institute of Chicago", "art_cleveland": "Cleveland Museum of Art",
                   "history": "Bibliothèque du Congrès, Chronicling America",
                   "word": "Wiktionary", "chess": "Lichess"},
        "image_credit": "Image", "photo_credit": "Photo", "seen_in": "Photographié à {place}",
        "public_domain": "domaine public", "cc_by": "CC BY",
        "front_page_of": "{paper}, une du {day}",
        "story_unread": "L'article principal n'a pas pu être lu automatiquement sur la numérisation. Ouvrez la "
                        "page pour le lire.",
        "untranslated_note": "Pas encore traduit : version anglaise en attendant la prochaine mise à jour.",
        "white_to_move": "Les Blancs jouent", "black_to_move": "Les Noirs jouent",
        "find_best": "Trouvez le meilleur coup.", "rating": "Difficulté {n}",
        "last_move": "Le dernier coup de l'adversaire est surligné.",
        "solution": "Voir la solution", "solve_on": "Le résoudre sur Lichess",
        "pos": {"noun": "nom", "verb": "verbe", "adjective": "adjectif", "adverb": "adverbe",
                "proper noun": "nom propre", "interjection": "interjection", "preposition": "préposition",
                "conjunction": "conjonction", "pronoun": "pronom", "phrase": "locution",
                "prepositional phrase": "locution prépositionnelle", "idiom": "expression", "prefix": "préfixe",
                "suffix": "suffixe", "proverb": "proverbe"},
        "board_label": "Position d'échecs, {side}",
        "about_title": "newshacker : comment ça marche",
    },
}

# Reasons an article has no summary, as __main__ writes them, in French.
REASONS_FR = {
    "paywall or access blocked": "paywall ou accès bloqué",
    "paywall or sign-in page": "paywall ou page de connexion",
    "site blocks automated readers": "le site bloque les lecteurs automatiques",
    "video": "vidéo",
    "too little text on the page": "trop peu de texte sur la page",
    "no link and no text": "ni lien ni texte",
}


def day_label(day: str, lang: str = "en") -> str:
    date = datetime.strptime(day, "%Y-%m-%d")
    if lang == "fr":
        return f"{DAYS_FR[date.weekday()]} {date.day} {MONTHS_FR[date.month - 1]} {date.year}"
    return f"{date:%A} {date.day} {date:%B %Y}"


def updated_label(moment: datetime, lang: str = "en") -> str:
    if lang == "fr":
        return f"{moment.day} {MONTHS_FR_SHORT[moment.month - 1]}, {moment:%H:%M} UTC"
    return moment.strftime("%d %b, %H:%M UTC")


def reason(text: str, lang: str = "en") -> str:
    """Translate a stored "no summary" reason. Unknown details are left out rather than shown in English."""
    if lang == "en":
        return text
    if text.startswith("Article not accessible"):
        detail = text[len("Article not accessible"):].strip(" ()").lower()
        if detail.startswith("page returned error"):
            return f"Article non accessible (erreur {detail.rsplit(' ', 1)[-1]})"
        french = REASONS_FR.get(detail)
        return f"Article non accessible ({french})" if french else "Article non accessible"
    if text.startswith("No summary"):
        return "Pas de résumé"
    return STRINGS["fr"]["no_summary_yet"]
