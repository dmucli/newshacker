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
        "feed_title": "newshacker: tech and world news, explained in plain English",
        "feed_description": "The Hacker News front page, Wikipedia's most-read articles and a few daily finds, "
                            "summarized in plain English.",
        "feed_empty": "Nothing here yet. The next update fills this page.",
        "day_title": "newshacker: {day}", "days_title": "newshacker: past days",
        "hn_kicker": "Hacker News · No. {n}", "wiki_kicker": "Most read on Wikipedia · No. {n}",
        "trend_kicker": {"US": "Google searches in the US · No. {n}", "FR": "Google searches in France · No. {n}"},
        "trend_no_summary": "No news article about this search could be read.",
        "updated": "Updated",
        "switch_label": "Lire en français", "switch_short": "FR", "switch_lang": "fr",
        "how": "How this works",
        "rss": "RSS feed", "keys_hint": "Press ? for keyboard shortcuts.",
        "keys_title": "Keyboard shortcuts",
        "keys": [["j / k", "Next / previous story"], ["o", "Open the article in a new tab"],
                 ["c", "Open the comments on Hacker News"], ["m", "Read more / less"],
                 ["d", "Show / hide what commenters say"], ["s", "Save / unsave the story"],
                 ["t", "Light / dark mode"],
                 ["l", "Lire en français"], ["?", "Show this list"], ["Esc", "Close"]],
        "over_budget": "Today's budget was reached, so some items have no summary until tomorrow.",
        "js": {"just_now": "just now", "min": "{n} min ago", "h": "{n} h ago",
               "to_dark": "Switch to dark mode", "to_light": "Switch to light mode",
               "save": "Save", "saved": "Saved", "unsave": "Remove from saved",
               "storage_full": "This browser has no room left to save more stories.",
               "sync_off": "Saved stories are only in this browser. Connect a GitHub token to see them on all your devices.",
               "sync_working": "Syncing…", "sync_done": "Synced with your other devices: {n} saved.",
               "sync_failed": "Could not sync ({error}). Your saves are kept here and will sync next time.",
               "sync_connect_failed": "Could not connect ({error}).",
               "sync_bad_token": "GitHub refused the token: check it can read and write gists"},
        # Hacker News
        "hn_title": "newshacker: Hacker News in plain English",
        "hn_description": "The Hacker News front page, summarized in plain English, with technical terms explained.",
        "topics": {"ai": "AI", "programming": "Programming", "security": "Security", "science": "Science",
                   "hardware": "Hardware", "business": "Business", "policy": "Policy & law", "culture": "Culture"},
        "yesterday": "Yesterday", "front_now": "Back to the latest",
        "saved_link": "Saved", "saved_title": "newshacker: saved", "saved_heading": "Saved stories",
        "saved_empty": "Nothing saved yet. Press Save under a story to keep it here.",
        "saved_note": "Saved stories keep the text as it was when you saved them.",
        "sync_title": "Sync across your devices", "sync_token": "GitHub token",
        "sync_connect": "Connect", "sync_disconnect": "Disconnect this device",
        "sync_how": "How to connect (once per device)",
        "sync_steps": ["Sign in to GitHub and open <a href=\"https://github.com/settings/personal-access-tokens/new\">Fine-grained tokens, Generate new token</a>.",
                       "Name it “newshacker saved”. Pick an expiration (up to a year).",
                       "Under Permissions, find <b>Gists</b> and set it to <b>Read and write</b>. Leave everything else as it is.",
                       "Press Generate token and copy it (it starts with github_pat_).",
                       "Paste it in the box above and press Connect. Do the same on your other devices, "
                       "with the same token or a new one."],
        "sync_privacy": "Your saved stories go in a secret gist in your GitHub account, named “newshacker saved stories”. "
                        "The token stays in this browser and is sent only to GitHub. It can only read and write your gists.",
        "stories": "items", "item": "item", "no_days": "No past days yet.", "other_days": "Other days",
        "new": "New", "comments_on_hn": "{n} comments on HN", "read_more": "Read more",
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
        "views": "views", "likely": "Likely reason", "unclear": "No clear reason", "sources": "Sources",
        "no_explanation": "No explanation", "coming": "Explanation coming in the next update.",
        "fold_summary": "{label}: {n} hidden",
        "spark_label": "Views per day over {days} days: {first} on the first day, {last} on the last, peak {peak}",
        "fold_note": "Hidden by default because these pages often fill half the list. "
                     "Listed by views, without an explanation.",
        # Today
        "kicker": {"space": "Space picture of the day", "chart": "Chart of the day", "nature": "Nature photo of the day",
                   "art": "Artwork of the day", "word": "Word of the day", "xkcd": "xkcd, the new comic", "atlas": "Odd place of the day",
                   "songs": "Most played songs in the US", "podcasts": "Top podcasts in the US",
                   "books": "Book of the day", "vote_an": "France: the vote in parliament",
                   "vote_eu": "Europe: the vote of the week", "polymarket": "What bettors expect",
                   "trends": "Top Google searches in the US", "conversation": "Researchers explain",
                   "guardian": "The Guardian's editorial", "factcheck": "Fact-check of the day",
                   "grimper": "Climbing news from Grimper", "grimper_video": "Climbing video from Grimper"},
        "source": {"apod": "NASA, Astronomy Picture of the Day", "iotd": "NASA, Image of the Day",
                   "chart": "Our World in Data", "nature": "iNaturalist, Observation of the Day",
                   "art": "Art Institute of Chicago", "art_cleveland": "Cleveland Museum of Art",
                   "word": "Wiktionary", "xkcd": "xkcd by Randall Munroe, CC BY-NC",
                   "atlas": "Atlas Obscura", "songs": "Apple Music charts", "podcasts": "Apple Podcasts charts",
                   "books": "Open Library, most looked-up books today", "vote_an": "Assemblée nationale, open data",
                   "vote_eu": "HowTheyVote.eu, European Parliament data", "polymarket": "Polymarket",
                   "trends": "Google Trends", "conversation": "The Conversation, CC BY-ND",
                   "guardian": "The Guardian", "grimper": "Grimper (in French)", "grimper_video": "Grimper (in French)"},
        "alt_text": "Hover text", "open_apple_music": "Apple Music", "open_apple_podcasts": "Apple Podcasts",
        "open_spotify": "Spotify", "chart_new": "new", "chart_up": "up {n}", "chart_down": "down {n}",
        "searches": "searches", "also_trending": "Also looked up today",
        "first_published": "first published {year}", "by": "by {author}",
        "adopted": "Adopted", "rejected": "Rejected", "for": "for", "against": "against", "abstain": "abstained",
        "votes_needed": "{n} needed to pass", "groups_voted": "How the groups voted", "position": {"pour": "for", "contre": "against",
                                                              "abstention": "abstained", "nonVotant": "did not vote"},
        "poly_note": "Odds come from money bet on Polymarket, a prediction market. They are not a poll or a forecast.",
        "poly_volume": "${n} traded in 24 hours", "poly_ends": "closes {day}",
        "yes": "Yes", "no": "No", "editorial_note": "The newspaper's opinion, summarised.",
        "image_credit": "Image", "photo_credit": "Photo", "seen_in": "Photographed in {place}",
        "public_domain": "public domain", "cc_by": "CC BY",
        "pos": {},
        "about_title": "newshacker: how it works",
    },
    "fr": {
        "lang": "fr",
        "feed_title": "newshacker : l'actualité tech et du monde, expliquée simplement",
        "feed_description": "La une de Hacker News, les articles les plus lus de Wikipédia et quelques "
                            "trouvailles du jour, résumés en français.",
        "feed_empty": "Rien pour l'instant. La prochaine mise à jour remplit cette page.",
        "day_title": "newshacker : {day}", "days_title": "newshacker : jours précédents",
        "hn_kicker": "Hacker News · n° {n}", "wiki_kicker": "Les plus lus de Wikipédia · n° {n}",
        "trend_kicker": {"US": "Recherches Google aux États-Unis · n° {n}", "FR": "Recherches Google en France · n° {n}"},
        "trend_no_summary": "Aucun article sur cette recherche n'a pu être lu.",
        "updated": "Mis à jour",
        "switch_label": "Read in English", "switch_short": "EN", "switch_lang": "en",
        "how": "Comment ça marche",
        "rss": "Flux RSS", "keys_hint": "Tapez ? pour les raccourcis clavier.",
        "keys_title": "Raccourcis clavier",
        "keys": [["j / k", "Article suivant / précédent"], ["o", "Ouvrir l'article dans un nouvel onglet"],
                 ["c", "Ouvrir les commentaires sur Hacker News"], ["m", "Lire la suite / réduire"],
                 ["d", "Afficher / masquer les commentaires résumés"], ["s", "Enregistrer / retirer l'article"],
                 ["t", "Mode clair / sombre"],
                 ["l", "Read in English"], ["?", "Afficher cette liste"], ["Échap", "Fermer"]],
        "over_budget": "Le budget du jour est atteint : certains articles n'auront pas de résumé avant demain.",
        "js": {"just_now": "à l'instant", "min": "il y a {n} min", "h": "il y a {n} h",
               "to_dark": "Passer en mode sombre", "to_light": "Passer en mode clair",
               "save": "Enregistrer", "saved": "Enregistré", "unsave": "Retirer des enregistrés",
               "storage_full": "Ce navigateur n'a plus de place pour enregistrer d'autres articles.",
               "sync_off": "Les articles enregistrés ne sont que dans ce navigateur. Connectez un jeton GitHub pour les retrouver sur tous vos appareils.",
               "sync_working": "Synchronisation…", "sync_done": "Synchronisé avec vos autres appareils : {n} enregistrés.",
               "sync_failed": "Synchronisation impossible ({error}). Vos articles restent ici et seront synchronisés la prochaine fois.",
               "sync_connect_failed": "Connexion impossible ({error}).",
               "sync_bad_token": "GitHub a refusé le jeton : vérifiez qu'il peut lire et écrire les gists"},
        # Hacker News
        "hn_title": "newshacker : Hacker News expliqué simplement",
        "hn_description": "La une de Hacker News résumée en français, avec les termes techniques expliqués.",
        "topics": {"ai": "IA", "programming": "Programmation", "security": "Sécurité", "science": "Sciences",
                   "hardware": "Matériel", "business": "Économie", "policy": "Droit et politique", "culture": "Culture"},
        "yesterday": "Hier", "front_now": "Retour au fil",
        "saved_link": "Enregistrés", "saved_title": "newshacker : enregistrés", "saved_heading": "Articles enregistrés",
        "saved_empty": "Rien d'enregistré pour l'instant. Touchez Enregistrer sous un article pour le garder ici.",
        "saved_note": "Les articles enregistrés gardent le texte du moment où vous les avez enregistrés.",
        "sync_title": "Synchroniser entre vos appareils", "sync_token": "Jeton GitHub",
        "sync_connect": "Connecter", "sync_disconnect": "Déconnecter cet appareil",
        "sync_how": "Comment se connecter (une fois par appareil)",
        "sync_steps": ["Connectez-vous à GitHub et ouvrez <a href=\"https://github.com/settings/personal-access-tokens/new\">Fine-grained tokens, Generate new token</a>.",
                       "Nommez-le « newshacker saved ». Choisissez une expiration (jusqu'à un an).",
                       "Dans Permissions, trouvez <b>Gists</b> et réglez-le sur <b>Read and write</b>. Ne touchez à rien d'autre.",
                       "Cliquez sur Generate token et copiez-le (il commence par github_pat_).",
                       "Collez-le dans la case ci-dessus et cliquez sur Connecter. Faites de même sur vos autres appareils, "
                       "avec le même jeton ou un nouveau."],
        "sync_privacy": "Vos articles enregistrés vont dans un gist secret de votre compte GitHub, nommé « newshacker saved stories ». "
                        "Le jeton reste dans ce navigateur et n'est envoyé qu'à GitHub. Il ne peut que lire et écrire vos gists.",
        "stories": "éléments", "item": "élément", "no_days": "Pas encore de jours précédents.", "other_days": "Autres jours",
        "new": "Nouveau", "comments_on_hn": "{n} commentaires sur HN", "read_more": "Lire la suite",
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
        "views": "vues", "likely": "Raison probable", "unclear": "Pas de raison claire", "sources": "Sources",
        "no_explanation": "Pas d'explication", "coming": "Explication à la prochaine mise à jour.",
        "fold_summary": "{label} : {n} masqués",
        "spark_label": "Vues par jour sur {days} jours : {first} le premier jour, {last} le dernier, pic à {peak}",
        "fold_note": "Masqués par défaut, car ces pages occupent souvent la moitié de la liste. "
                     "Classés par vues, sans explication.",
        # Today
        "kicker": {"space": "L'image de l'espace", "chart": "Le graphique du jour", "nature": "La photo nature du jour",
                   "art": "L'œuvre du jour", "word": "Le mot anglais du jour", "xkcd": "xkcd, le nouveau dessin",
                   "atlas": "Le lieu insolite du jour", "songs": "Les titres les plus écoutés en France",
                   "podcasts": "Les podcasts les plus suivis en France", "books": "Le livre du jour",
                   "vote_an": "Le vote du jour à l'Assemblée", "vote_eu": "Le vote de la semaine au Parlement européen",
                   "polymarket": "Ce que parient les marchés", "trends": "Les recherches Google du jour en France",
                   "conversation": "Des chercheurs expliquent", "guardian": "L'éditorial du Guardian",
                   "factcheck": "La vérification du jour",
                   "grimper": "L'actu escalade de Grimper", "grimper_video": "La vidéo escalade de Grimper"},
        "source": {"apod": "NASA, Astronomy Picture of the Day", "iotd": "NASA, Image of the Day",
                   "chart": "Our World in Data", "nature": "iNaturalist, Observation of the Day",
                   "art": "Art Institute of Chicago", "art_cleveland": "Cleveland Museum of Art",
                   "word": "Wiktionary", "xkcd": "xkcd, de Randall Munroe, CC BY-NC",
                   "atlas": "Atlas Obscura", "songs": "Classements Apple Music", "podcasts": "Classements Apple Podcasts",
                   "books": "Open Library, livres les plus consultés du jour",
                   "vote_an": "Assemblée nationale, données ouvertes",
                   "vote_eu": "HowTheyVote.eu, données du Parlement européen", "polymarket": "Polymarket",
                   "trends": "Google Trends", "conversation": "The Conversation, CC BY-ND",
                   "guardian": "The Guardian", "grimper": "Grimper", "grimper_video": "Grimper"},
        "alt_text": "Texte au survol", "open_apple_music": "Apple Music", "open_apple_podcasts": "Apple Podcasts",
        "open_spotify": "Spotify", "chart_new": "nouveau", "chart_up": "+{n}", "chart_down": "−{n}",
        "searches": "recherches", "also_trending": "Aussi consultés aujourd'hui",
        "first_published": "paru en {year}", "by": "de {author}",
        "adopted": "Adopté", "rejected": "Rejeté", "for": "pour", "against": "contre", "abstain": "abstention",
        "votes_needed": "{n} voix nécessaires", "groups_voted": "Le vote des groupes", "position": {"pour": "pour", "contre": "contre",
                                                            "abstention": "abstention", "nonVotant": "non-votant"},
        "poly_note": "Ces probabilités viennent de l'argent misé sur Polymarket, un marché de paris. Ce n'est ni un "
                     "sondage ni une prévision.",
        "poly_volume": "{n} $ échangés en 24 heures", "poly_ends": "clôture le {day}",
        "yes": "Oui", "no": "Non", "editorial_note": "L'opinion du journal, résumée.",
        "image_credit": "Image", "photo_credit": "Photo", "seen_in": "Photographié à {place}",
        "public_domain": "domaine public", "cc_by": "CC BY",
        "pos": {"noun": "nom", "verb": "verbe", "adjective": "adjectif", "adverb": "adverbe",
                "proper noun": "nom propre", "interjection": "interjection", "preposition": "préposition",
                "conjunction": "conjonction", "pronoun": "pronom", "phrase": "locution",
                "prepositional phrase": "locution prépositionnelle", "idiom": "expression", "prefix": "préfixe",
                "suffix": "suffixe", "proverb": "proverbe"},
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
