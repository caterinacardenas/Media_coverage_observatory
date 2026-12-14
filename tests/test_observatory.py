"""Verifiche sui confini temporali, sull'idempotenza e sui conteggi delle viste."""

import io
import json
import re
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from observatory.archive import Archive, get_state
from observatory.__main__ import archive_for, gnews_key, parse_args, run
from observatory.cleanup import purge_excluded_outlets, purge_technical_articles
from observatory.clustering import ClusterWorker, ClusteringSettings, EmbeddingError, Ollama
from observatory.models import (
    ROME, Article, CollectionResult, ScopeResult, Window, non_news_reason, utc_now, utc_text,
)
from observatory.reports import (
    archive_summary, chart_data, coverage_by_day, daily_points, day_overview, event_day, highest_day, outlet_list,
)
from observatory.sources import GNews, Sampling
from observatory.web import create_app

DAY = date(2025, 11, 18)
PRIVACY_GATE_URL = (
    "https://myprivacy.dpgmedia.be/consent?siteKey=fixture&"
    "callbackUrl=https%3A%2F%2Fwww.hln.be%2Fprivacy-gate%2Faccept-tcf2"
)
DETAILED_DESCRIPTION = (
    "The port authority announced the start of a trial that will move overnight freight "
    "to the eastern docks while crews repair the main terminal."
)


def payload(uid, title, *, outlet="one", published_at=None, url=None):
    published_at = published_at or Window.for_day(DAY).start + timedelta(hours=10)
    return {
        "id": uid, "title": title, "description": None,
        "url": url or f"https://{outlet}.example/{uid}",
        "publishedAt": utc_text(published_at),
        "source": {"name": outlet.title(), "url": f"https://{outlet}.example"},
    }


class TestEmbedder:
    cache_key = '["fixture","vectors-v1"]'
    vectors = {
        "Harbor trial": [0.91, 0.45, 0, 0],
        "Harbor opening": [0.91, 0, 0.45, 0],
        "Research grant": [0, 0, 0, 1],
        "DPG Media Privacy Gate": [0.91, 0.45, 0, 0],
        "Just a moment...": [0.95, 0.31, 0, 0],
        "One moment, please…": [0, 0, 1, 0],
        "Checking your browser": [0.95, 0.31, 0, 0],
        "Australia HPV vaccination record low": [1, 0, 0, 0],
        "Ireland cervical cancer elimination target": [0.86, 0.51, 0, 0],
        "Voyager reaches one light-day milestone": [0, 1, 0, 0],
        "Voyager crosses one light-day from Earth": [0, 0.835, 0.55, 0],
        "IGAD treaty ratification": [0, 0, 1, 0],
        "Olympic sailing review": [0, 0.66, 0.75, 0],
        "Harbor plans updated": [0.857, 0.515, 0, 0],
        "Quayside service approved": [0.669, 0.743, 0, 0],
        "Harbor board votes": [1, 0, 0, 0],
    }

    def __init__(self):
        self.calls = []
        self.available = True

    def embed(self, texts):
        self.calls.extend(texts)
        if not self.available:
            raise EmbeddingError("Unavailable in test")
        return [self.vectors[text] for text in texts]


class NonNewsPageTests(unittest.TestCase):
    """Le pagine scartate non entrano nell'archivio: ogni regola va provata anche sulle notizie vere."""

    def test_service_pages_are_recognized(self):
        cases = [
            ("NYT Strands hints, answers for December 8, 2026", "https://mashable.com/x", "Mashable", "mashable.com", "puzzle_horoscope"),
            ("Wordle Hint Today: Answer for Nov. 26, #1986", "https://www.cnet.com/x", "CNET", "cnet.com", "puzzle_horoscope"),
            ("Quordle hints and answers for Saturday, November 28 (game #1769)", "https://techradar.com/x", "TechRadar", "techradar.com", "puzzle_horoscope"),
            ("Garment at the heart of a 2015 viral debate Crossword Clue", "https://usatoday.com/x", "USA Today", "usatoday.com", "puzzle_horoscope"),
            ("Horoscope Today: December 8, 2026", "https://www.vogue.in/x", "Vogue India", "vogue.in", "puzzle_horoscope"),
            ("3 Zodiac Signs Attract Wealth & Success All Week From December 7 - 13, 2026", "https://yourtango.com/x", "YourTango", "yourtango.com", "puzzle_horoscope"),
            ("Ne para Shots and photos", "https://www.kinoafisha.info/en/series/16179/shots/", "Kinoafisha", "kinoafisha.info", "listing_page"),
            ("Pop, 2025 Film Posters at Kinoafisha", "https://www.kinoafisha.info/en/movies/8389361/posters/", "Kinoafisha", "kinoafisha.info", "listing_page"),
            ("Verifying Device", "https://www.thetimes.com/x", "The Times", "thetimes.com", "access_page"),
            ("Transparent Edge Services CAPTCHA", "https://europapress.es/x", "Europa Press", "europapress.es", "access_page"),
            ("Eurosport is not available in your region", "https://eurosport.it/x", "Eurosport", "eurosport.it", "access_page"),
            ("Your privacy choices", "https://uk.style.yahoo.com/x", "Yahoo", "uk.style.yahoo.com", "access_page"),
            ("Digital Newspaper & Magazine Subscriptions", "https://pressreader.com/x", "PressReader", "pressreader.com", "generic_page"),
            ("Physical Review Letters", "https://journals.aps.org/x", "APS Journals", "journals.aps.org", "generic_page"),
            ("The Brussels Times", "https://www.brusselstimes.com/x", "The Brussels Times", "brusselstimes.com", "generic_page"),
            ("The Press", "https://www.thepress.co.nz/x", "The Press", "thepress.co.nz", "generic_page"),
            ("Racing.com", "https://www.racing.com/x", "Racing.com", "racing.com", "generic_page"),
            ("Economic Commission for Africa", "https://uneca.org/x", "Economic Commission for Africa (ECA)", "uneca.org", "generic_page"),
        ]
        for title, url, publisher, domain, reason in cases:
            with self.subTest(title=title):
                self.assertEqual(non_news_reason(title, url, publisher, domain), reason)

    def test_news_with_similar_words_is_kept(self):
        cases = [
            ("Security shake-up in Iran hints at consolidation of power by supreme leader", "aljazeera.com", "Al Jazeera"),
            ("Ripple CEO Hints Crypto Recovery May Follow Anthropic's IPO", "kucoin.com", "KuCoin"),
            ("Chess.com’s next move is a new hub for classic games, from mahjong to sudoku", "theverge.com", "The Verge"),
            ("AWS Strands Team Open Sources Factory Agents for Autonomously Driven Engineering Work", "infoq.com", "InfoQ"),
            ("Bay du Nord offshore oil project off N.L. clears last major regulatory hurdle", "cbc.ca", "CBC"),
            ("Think CAPTCHA is verifying you're human? The ClickFix scam could install malware on your computer", "livemint.com", "Mint"),
            ("Sheep Zodiac Woman to Save Jun Hyun", "chosun.com", "Chosun"),
            ("Euronews Verify: Can the EU close Russia's sanctions loopholes?", "euronews.com", "Euronews"),
            ("The Press gallery walks out of the briefing", "thepress.co.nz", "The Press"),
            ("speed map ends where the East begins", "emerging-europe.com", "Emerging Europe"),
            ("Dricus Du Plessis hints at UFC return, who could be his next opponent?", "sports.yahoo.com", "Yahoo Sports"),
        ]
        for title, domain, publisher in cases:
            with self.subTest(title=title):
                self.assertIsNone(non_news_reason(title, f"https://{domain}/news/x", publisher, domain))
        self.assertIsNone(non_news_reason(
            "Harbor premiere draws crowds", "https://www.kinoafisha.info/en/news/123/", "Kinoafisha", "kinoafisha.info",
        ))

    def test_sport_roundups_and_service_pages_are_recognized(self):
        cases = [
            ("Premier League LIVE: Build-up, team news, live text, radio & score updates as it happens from across the Premier League", "https://www.bbc.com/sport/live/x", "BBC", "bbc.com", "sport_roundup"),
            ("Premier League LIVE: Newcastle vs Brighton, Sunderland vs Tottenham, Fulham vs Bournemouth", "https://www.bbc.co.uk/sport/live/x", "BBC", "bbc.co.uk", "sport_roundup"),
            ("Follow Wednesday's Premier League games live", "https://sports.yahoo.com/x", "Yahoo Sports", "sports.yahoo.com", "sport_roundup"),
            ("North London derby awaits and Newcastle v Sunderland buildup - matchday live", "https://www.theguardian.com/x", "The Guardian", "theguardian.com", "sport_roundup"),
            ("Club Brugge v Liverpool, Lille v Bayern Munich and more: Champions League clockwatch - live", "https://www.theguardian.com/x", "The Guardian", "theguardian.com", "sport_roundup"),
            ("College football live updates, scores: LSU vs. Tennessee, UCLA vs. Michigan and more", "https://sports.yahoo.com/x", "Yahoo Sports", "sports.yahoo.com", "sport_roundup"),
            ("Detroit Lions vs. Atlanta Falcons Live Score and Stats", "https://www.cbssports.com/nfl/gametracker/recap/NFL_20261206_DET@ATL/", "CBS Sports", "cbssports.com", "sport_service"),
            ("Colorado Avalanche vs. Utah Mammoth", "https://www.cbssports.com/nhl/gametracker/boxscore/NHL_20261205_COL@UTA/", "CBS Sports", "cbssports.com", "sport_service"),
            ("NZ vs IND, 1st Test, India tour of New Zealand 2026", "https://m.cricbuzz.com/player-match-performance/match/1/player/2/batting", "Cricbuzz", "m.cricbuzz.com", "sport_service"),
            ("Weatherbys Stallion Book Handicap Hurdle", "https://www.sportinglife.com/racing/results/2026-12-03/wincanton/951554/x", "Sporting Life", "sportinglife.com", "sport_service"),
            ("Chelsea vs Liverpool Prediction, Betting Tips, Lineups & Odds | 05 Dec 2026", "https://www.sportsgambler.com/betting-tips/football/x/", "SportsGambler", "sportsgambler.com", "sport_service"),
            ("How to watch Liverpool vs Man United: TV channel and streaming details", "https://sports.yahoo.com/x", "Yahoo Sports", "sports.yahoo.com", "sport_service"),
        ]
        for title, url, publisher, domain, reason in cases:
            with self.subTest(title=title):
                self.assertEqual(non_news_reason(title, url, publisher, domain), reason)

    def test_sport_live_previews_and_ticket_pages_are_recognized(self):
        cases = [
            ("Newcastle vs Sunderland live updates: Tyne-Wear derby takes center stage", "https://www.nbcsports.com/soccer/live/x", "nbcsports.com", "sport_live"),
            ("Newcastle United v Manchester United: Premier League - live", "https://www.theguardian.com/football/live/2026/dec/02/x", "theguardian.com", "sport_live"),
            ("India vs New Zealand Live Score, 1st Test: IND 159/1 vs NZ trail by 209 runs in Wellington", "https://indianexpress.com/article/sports/cricket/x/", "indianexpress.com", "sport_live"),
            ("Man United news LIVE: Pochettino backed up in row as club take Man City charges action", "https://www.manchestereveningnews.co.uk/sport/football/x", "manchestereveningnews.co.uk", "sport_live"),
            ("Hearts 3 Celtic 1 as it happened - Josh McPake stunner", "https://www.dailyrecord.co.uk/sport/football/x", "dailyrecord.co.uk", "sport_live"),
            ("LIVE: F1 Abu Dhabi GP updates - Norris quickest from Russell in final practice", "https://www.autosport.com/f1/live-text/x/", "autosport.com", "sport_live"),
            ("Liverpool FC XI vs Chelsea: Predicted lineup, confirmed team news, injury latest for Premier League", "https://www.standard.co.uk/sport/football/x", "standard.co.uk", "sport_service"),
            ("Man Utd vs Brentford Preview: Team News & Prediction", "https://thestatszone.com/x", "thestatszone.com", "sport_service"),
            ("Saints Wednesday Injury Report: 2026 Week 10 vs. Carolina Panthers", "https://www.neworleanssaints.com/news/x", "neworleanssaints.com", "sport_service"),
            ("FPL Gameweek 14 Captain Picks: 3 Top Options", "https://sports.yahoo.com/x", "sports.yahoo.com", "sport_service"),
            ("Get your tickets to watch New York Knicks vs Utah Jazz", "https://www.marca.com/en/basketball/x", "marca.com", "ticket_info"),
            ("Tickets for Celtic v St Johnstone on general sale now", "https://sports.yahoo.com/x", "sports.yahoo.com", "ticket_info"),
            ("Ticket allocation: Hearts v Celtic", "https://sports.yahoo.com/x", "sports.yahoo.com", "ticket_info"),
        ]
        for title, url, domain, reason in cases:
            with self.subTest(title=title):
                self.assertEqual(non_news_reason(title, url, "Outlet", domain), reason)

    def test_sport_news_and_other_live_pages_are_kept(self):
        cases = [
            ("Sunderland inflict fresh derby defeat on Newcastle", "https://www.bbc.com/sport/football/x", "bbc.com"),
            ("Duckett delivers hundred down under to power England to 328", "https://www.cricinfo.com/series/x/australia-vs-england-1st-odi-123/match-report", "cricinfo.com"),
            ("Tyson Fury dismisses Anthony Joshua threat with crushing knockout prediction", "https://www.theguardian.com/sport/x", "theguardian.com"),
            ("Jayden Daniels: I live for 'high pressure' moments like Commanders' comeback win over Bengals", "https://www.nfl.com/news/x", "nfl.com"),
            ("Couple breaks up on live TV as icy footage goes viral before big twist", "https://www.news.com.au/sport/sports-life/x", "news.com.au"),
            ("Pietuszewski not in Porto's starting lineup against Sporting", "https://ua.news/en/world/x", "ua.news"),
            ("Victorian election live: One Nation has 'no desire' for coalition with Liberals and Nationals", "https://www.abc.net.au/news/x", "abc.net.au"),
            ("Cop31 live: crunch time as deeply divided climate talks enter final day", "https://www.theguardian.com/world/live/2026/nov/20/x", "theguardian.com"),
            ("Israel Election 2026 Live Updates: Eisenkot, Netanyahu race to build government", "https://www.jpost.com/israel-election-2026/x", "jpost.com"),
            ("ECRL tickets on sale from Dec 5, 30% discount for 1st month", "https://www.freemalaysiatoday.com/category/nation/x", "freemalaysiatoday.com"),
            ("Tauranga man wins $1 million Lotto prize after spotting ticket in his car", "https://www.nzherald.co.nz/nz/x", "nzherald.co.nz"),
            ("Ticket resale websites to face huge fines as Burnham fast-tracks touting legislation", "https://www.theguardian.com/money/x", "theguardian.com"),
            ("Xi, Trump and Putin hold unprecedented trilateral talks", "https://www.channelnewsasia.com/east-asia/x", "channelnewsasia.com"),
            ("Genome-wide association analysis and genomics-assisted prediction of seed productivity traits", "https://www.nature.com/x", "nature.com"),
        ]
        for title, url, domain in cases:
            with self.subTest(title=title):
                self.assertIsNone(non_news_reason(title, url, "Outlet", domain))

    def test_collection_filters_pages_named_after_the_outlet(self):
        homepage = payload("home", "Harbor Times", outlet="harbor-times")  # Testata "Harbor-Times".
        article = payload("article", "Harbor trial", outlet="harbor-times")
        source = GNews("fixture-key", Sampling(categories=("general",)))
        with patch.object(source, "_page", return_value={"totalArticles": 2, "articles": [homepage, article]}):
            result = source.collect(Window.for_day(DAY))
        self.assertEqual([item.title for item in result.articles], ["Harbor trial"])
        self.assertEqual(result.scopes[0].filtered, 1)


class SourceTests(unittest.TestCase):
    def test_worker_defaults_to_thirty_minutes(self):
        with patch.object(sys, "argv", ["observatory", "worker"]):
            args = parse_args()
        self.assertEqual(args.interval_minutes, 30)

    def test_gnews_key_can_be_read_from_protected_file(self):
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as key_file:
            key_file.write("fixture-key\n")
            key_file.flush()
            with patch.dict("os.environ", {
                "GNEWS_API_KEY": "", "GNEWS_API_KEY_FILE": key_file.name,
            }):
                self.assertEqual(gnews_key(), "fixture-key")

    def test_dpg_privacy_gate_is_excluded_but_hln_article_is_kept(self):
        gate = payload("gate", "DPG Media Privacy Gate", url=PRIVACY_GATE_URL)
        article = payload("article", "Harbor trial", url="https://www.hln.be/nieuws/harbor-trial~abc/")
        for item in (gate, article):
            item["source"] = {"name": "HLN", "url": "https://www.hln.be"}
        source = GNews("fixture-key", Sampling(categories=("general",)))
        with patch("observatory.sources.urlopen", return_value=io.BytesIO(json.dumps({
            "totalArticles": 2, "articles": [gate, article],
        }).encode("utf-8"))):
            result = source.collect(Window.for_day(DAY))
        self.assertEqual([item.title for item in result.articles], ["Harbor trial"])
        self.assertEqual(result.articles[0].domain, "hln.be")
        self.assertEqual(result.status, "success")
        self.assertEqual(result.scopes[0].skipped, 0)
        self.assertEqual(result.scopes[0].filtered, 1)

    def test_wait_page_titles_are_filtered_across_outlets(self):
        headlines = [
            "One moment, please: why the city paused the trial",
            "Checking your browser settings for safer browsing",
            "Challenge validation improves authentication",
        ]
        articles = [
            payload("1", "  ONE MOMENT,\u00a0 PLEASE... "),
            payload("2", "Just a moment…", outlet="two"),
            payload("3", "Checking your browser", outlet="three"),
            payload("4", "Challenge Validation", outlet="four"),
            payload("5", "  CHALLENGE\u00a0 VALIDATION… ", outlet="five"),
            payload("6", headlines[0]),
            payload("7", headlines[1]),
            payload("8", headlines[2]),
        ]
        source = GNews("fixture-key", Sampling(categories=("general",)))
        with patch.object(source, "_page", return_value={"totalArticles": len(articles), "articles": articles}):
            result = source.collect(Window.for_day(DAY))
        self.assertEqual([article.title for article in result.articles], headlines)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.scopes[0].filtered, 5)
        self.assertFalse(result.scopes[0].limited)

    def test_goal_is_filtered_by_source_domain_or_article_host(self):
        by_source = payload("source", "Team announces squad")
        by_source["source"] = {"name": "GOAL", "url": "https://www.GOAL.com."}
        by_url = payload("host", "Coach confirms squad", url="https://edition.goal.com/news/squad")
        other = payload("other", "League sets promotion goal", url="https://notgoal.com/news/league")
        source = GNews("fixture-key", Sampling(categories=("sports",)))
        with patch.object(source, "_page", return_value={"totalArticles": 3, "articles": [by_source, by_url, other]}):
            result = source.collect(Window.for_day(DAY))

        self.assertEqual([article.external_id for article in result.articles], ["other"])
        self.assertEqual(result.scopes[0].filtered, 2)
        self.assertEqual(result.status, "success")
        self.assertFalse(result.scopes[0].limited)

    def test_korean_outlets_with_cut_titles_are_filtered(self):
        chosun = payload("chosun", "hun Apologizes", url="https://www.chosun.com/english/kpop-culture-en/2026/12/01/X/")
        mk = payload("mk", "Celebrity Wedding Set", url="https://www.mk.co.kr/en/entertain/12228432")
        other = payload("other", "Seoul exports rise", url="https://notmk.co.kr/news/exports")
        source = GNews("fixture-key", Sampling(categories=("general",)))
        with patch.object(source, "_page", return_value={"totalArticles": 3, "articles": [chosun, mk, other]}):
            result = source.collect(Window.for_day(DAY))
        self.assertEqual([article.external_id for article in result.articles], ["other"])
        self.assertEqual(result.scopes[0].filtered, 2)

    def test_gnews_auth_pagination_and_normalization(self):
        source = GNews("fixture-key", Sampling(categories=("general",), page_size=1, pages=2))
        window = Window.for_day(DAY)
        responses = [
            {"totalArticles": 3, "articles": [payload("1", "Harbor trial")]},
            {"totalArticles": 3, "articles": [payload("2", "Research grant", published_at=window.end)]},
        ]
        with patch("observatory.sources.urlopen", side_effect=[
            io.BytesIO(json.dumps(response).encode("utf-8")) for response in responses
        ]) as opener:
            result = source.collect(window)
        self.assertEqual(result.status, "partial")
        self.assertEqual(len(result.articles), 1)
        self.assertEqual(result.articles[0].language, "en")
        self.assertEqual(result.articles[0].description, "")
        self.assertEqual(result.scopes[0].skipped, 1)
        self.assertTrue(result.scopes[0].limited)
        for page, call in enumerate(opener.call_args_list, 1):
            request = call.args[0]
            parameters = parse_qs(urlsplit(request.full_url).query)
            self.assertEqual(parameters["page"], [str(page)])
            self.assertEqual(parameters["to"], [(window.end - timedelta(milliseconds=1)).isoformat(timespec="milliseconds")])
            self.assertEqual(request.get_header("X-api-key"), "fixture-key")
            self.assertNotIn("fixture-key", request.full_url)

    def test_gnews_keeps_alternate_ids_for_the_same_normalized_url(self):
        first = payload("first", "Harbor trial")
        alternate = dict(first, id="second", url=first["url"] + "?utm_source=fixture")
        source = GNews("fixture-key", Sampling(categories=("general",)))
        with patch("observatory.sources.urlopen", return_value=io.BytesIO(json.dumps({
            "totalArticles": 3, "articles": [first, alternate, first],
        }).encode("utf-8"))):
            result = source.collect(Window.for_day(DAY))
        self.assertEqual([article.external_id for article in result.articles], ["first", "second"])
        self.assertEqual(result.scopes[0].received, 3)

    def test_quota_failure_stops_other_scopes(self):
        source = GNews("fixture-key", Sampling(categories=("general", "world")))
        error = HTTPError("https://gnews.io", 429, "Too Many Requests", {}, io.BytesIO())
        with patch("observatory.sources.urlopen", side_effect=error) as opener:
            result = source.collect(Window.for_day(DAY))
        self.assertEqual(opener.call_count, 1)
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.scopes[1].requests, 0)

    def test_day_length_follows_rome(self):
        spring, autumn = (Window.for_day(day) for day in (date(2025, 3, 30), date(2025, 10, 26)))
        self.assertEqual(spring.end - spring.start, timedelta(hours=23))
        self.assertEqual(autumn.end - autumn.start, timedelta(hours=25))

    def test_ollama_batches_titles_and_descriptions(self):
        output = {"embeddings": [[0.1, 0.9], [0.8, 0.3]]}
        with patch.dict("os.environ", {
            "OBS_OLLAMA_URL": "http://127.0.0.1:54321/",
            "OBS_EMBEDDING_MODEL": "fixture-model",
        }), patch("observatory.clustering.urlopen", return_value=io.BytesIO(json.dumps(output).encode())) as opener:
            vector_batch = Ollama().embed(["Title\nDescription", "Title only"])
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:54321/api/embed")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data), {
            "model": "fixture-model", "input": ["Title\nDescription", "Title only"], "truncate": True,
        })
        self.assertEqual(vector_batch, output["embeddings"])


class ServeReadOnlyTests(unittest.TestCase):
    def test_read_only_serve_does_not_create_the_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.sqlite3"
            with patch.object(sys, "argv", ["observatory", "--database", str(path), "serve", "--read-only"]):
                archive = archive_for(parse_args())
            self.assertTrue(archive.read_only)
            self.assertFalse(path.exists())


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        with tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False) as temporary_file:
            path = Path(temporary_file.name)
        self.addCleanup(path.unlink, missing_ok=True)
        self.archive = Archive(path)
        self.archive.initialize()
        self.archive.prepare("news")
        self.embedder = TestEmbedder()
        self.settings = ClusteringSettings()
        self.worker = ClusterWorker(self.archive, self.settings, self.embedder)

    def stage(self, items, *, window=None, source="GNews", scope=None):
        articles = [Article.normalize(item, "en") for item in items]
        return self.archive.stage(CollectionResult(
            source, {"endpoint": "fixture"}, window or Window.for_day(DAY), utc_now(),
            articles, [scope or ScopeResult("test", received=len(items))],
        ))

    def insert_legacy_article(self, item):
        article = Article.normalize(item, "en")
        with self.archive.transaction(write=True) as connection:
            connection.execute(
                "INSERT INTO publishers (name, domain) VALUES (?, ?) ON CONFLICT(domain) DO NOTHING",
                (article.publisher, article.domain),
            )
            cursor = connection.execute(
                """
                INSERT INTO articles (
                    canonical_url, url, publisher_id, title, description,
                    language, published_at, publication_day
                ) VALUES (?, ?, (SELECT id FROM publishers WHERE domain = ?), ?, ?, ?, ?, ?)
                """,
                (
                    article.canonical_url, article.url, article.domain, article.title,
                    article.description, article.language, utc_text(article.published_at),
                    article.published_at.astimezone(ROME).date().isoformat(),
                ),
            )
            connection.execute(
                "INSERT INTO article_origins VALUES (?, ?, ?, ?)",
                (cursor.lastrowid, "Legacy GNews", article.external_id, utc_text(utc_now())),
            )

    def test_deduplication_and_two_clustering_levels(self):
        initial = [
            payload("1", "Harbor trial"),
            payload("1-copy", "Harbor trial", url="https://one.example/1?utm_source=x#top"),
            payload("2", "Harbor trial", outlet="two"),
            payload("3", "Harbor opening"),
            payload("4", "Research grant"),
        ]
        self.assertEqual(self.stage(initial)[1], 4)
        self.assertEqual(self.stage(initial)[1], 0)
        self.assertEqual(self.stage(initial[:1], source="Second dataset")[1], 0)
        self.assertEqual(self.worker.process(), 4)
        self.assertEqual(self.worker.process(), 0)
        self.assertEqual(len(self.embedder.calls), 4)
        with self.archive.transaction() as connection:
            events, stats, _, _ = event_day(connection, self.worker.version, DAY, None, 1)
            self.assertEqual((stats["articles"], stats["outlets"], stats["events"]), (4, 2, 3))
            self.assertEqual((events[0]["label"], events[0]["articles"]), ("Harbor trial", 2))
            rows = connection.execute("SELECT label, topic_id FROM events").fetchall()
            topic_ids = {row["label"]: row["topic_id"] for row in rows}
            self.assertEqual(topic_ids["Harbor trial"], topic_ids["Harbor opening"])
            self.assertNotEqual(topic_ids["Harbor trial"], topic_ids["Research grant"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM article_origins").fetchone()[0], 5)

    def test_metadata_match_remembers_url_and_external_id_across_runs(self):
        title = "Port authority opens freight trial"
        self.embedder.vectors = {f"{title}\n{DETAILED_DESCRIPTION}": [1, 0, 0, 0]}
        first = dict(payload("first", title), description=DETAILED_DESCRIPTION)
        alternate = dict(
            first, id="regional", url="https://one.example/region/article",
            title=first["title"].upper(), description=DETAILED_DESCRIPTION.replace(" ", "  "),
            image="https://one.example/photo.jpg",
        )
        self.assertEqual(self.stage([first])[1], 1)

        # Simula l'apertura di un archivio con articoli e provenienze già salvati.
        with self.archive.transaction(write=True) as connection:
            connection.execute("DROP TABLE article_url_aliases")
            connection.execute("DROP TABLE article_external_id_aliases")
            connection.execute("DROP INDEX articles_by_publisher_time")
        self.archive.initialize()
        self.archive.initialize()

        self.assertEqual(self.stage([alternate])[1], 0)
        updated = dict(
            alternate, title="Updated headline", description="Updated description",
            publishedAt=utc_text(Window.for_day(DAY).start + timedelta(hours=11)),
        )
        self.assertEqual(self.stage([dict(updated, id="reindexed")])[1], 0)
        self.assertEqual(self.stage([dict(updated, url="https://one.example/another-edition")])[1], 0)
        self.assertEqual(self.worker.process(), 1)
        with self.archive.transaction() as connection:
            articles = connection.execute("SELECT url, title, image_url FROM articles").fetchall()
            self.assertEqual([tuple(row) for row in articles], [(first["url"], first["title"], alternate["image"])])
            self.assertEqual(connection.execute("SELECT external_id FROM article_origins").fetchone()[0], "first")
            aliases = connection.execute(
                "SELECT external_id FROM article_external_id_aliases ORDER BY external_id"
            ).fetchall()
            self.assertEqual([row["external_id"] for row in aliases], ["regional", "reindexed"])

    def test_metadata_matching_requires_same_outlet_language_time_and_substantial_text(self):
        title = "Port authority opens freight trial"
        first = dict(payload("first", title), description=DETAILED_DESCRIPTION)
        other_outlet = dict(payload("second", title, outlet="two"), description=DETAILED_DESCRIPTION)
        other_language = dict(payload("third", title), lang="it", description=DETAILED_DESCRIPTION)
        later = Window.for_day(DAY).start + timedelta(hours=10, seconds=1)
        other_time = dict(payload("fourth", title, published_at=later), description=DETAILED_DESCRIPTION)
        other_description = dict(payload("fifth", title), description=DETAILED_DESCRIPTION + " The trial runs through May.")
        short = dict(payload("sixth", title), description="Weekly briefing")
        other_short = dict(payload("seventh", title), description="Weekly briefing")
        self.assertEqual(
            self.stage([first, other_outlet, other_language, other_time, other_description, short, other_short])[1],
            7,
        )

    def test_conflicting_known_identifiers_keep_existing_url_owner(self):
        first = payload("first", "Harbor trial")
        second = payload("second", "Harbor opening")
        self.assertEqual(self.stage([first, second])[1], 2)
        self.assertEqual(self.stage([dict(first, url=second["url"])])[1], 0)
        self.assertEqual(self.stage([dict(second, id="new", image="https://one.example/second.jpg")])[1], 0)
        self.assertEqual(self.stage([payload("new", "Research grant")], source="Other dataset")[1], 1)
        with self.archive.transaction() as connection:
            owner = connection.execute(
                """
                SELECT a.title, a.image_url FROM article_external_id_aliases alias
                JOIN articles a ON a.id = alias.article_id WHERE alias.external_id = 'new'
                """
            ).fetchone()
            self.assertEqual(tuple(owner), (second["title"], "https://one.example/second.jpg"))

    def test_title_guard_splits_distinct_facts_and_keeps_paraphrases(self):
        self.stage([
            payload("hpv-au", "Australia HPV vaccination record low"),
            payload("hpv-ie", "Ireland cervical cancer elimination target", outlet="two"),
            payload("voyager-a", "Voyager reaches one light-day milestone", outlet="three"),
            payload("voyager-b", "Voyager crosses one light-day from Earth", outlet="four"),
        ])
        self.assertEqual(self.worker.process(), 4)
        with self.archive.transaction() as connection:
            memberships = {
                row["title"]: row["event_id"] for row in connection.execute(
                    """
                    SELECT a.title, m.event_id FROM articles a
                    JOIN memberships m ON m.article_id = a.id AND m.version = ?
                    """,
                    (self.worker.version,),
                )
            }
        self.assertNotEqual(
            memberships["Australia HPV vaccination record low"],
            memberships["Ireland cervical cancer elimination target"],
        )
        self.assertEqual(
            memberships["Voyager reaches one light-day milestone"],
            memberships["Voyager crosses one light-day from Earth"],
        )

    def test_topic_similarity_threshold_splits_distant_events(self):
        self.stage([
            payload("igad", "IGAD treaty ratification"),
            payload("sailing", "Olympic sailing review", outlet="two"),
        ])
        self.assertEqual(self.worker.process(), 2)
        with self.archive.transaction() as connection:
            rows = connection.execute(
                "SELECT label, topic_id FROM events WHERE version = ? ORDER BY label",
                (self.worker.version,),
            ).fetchall()
        self.assertEqual(len({row["topic_id"] for row in rows}), 2)

    def test_evidence_topic_cutover_uses_identifiers_and_rejects_similar_guides(self):
        headlines = {
            "Ghana’s 2027 budget expands education funding": [1, 0, 0],
            "Parliament debates Ghana’s 2027 budget": [0, 1, 0],
            "Ghana’s 2028 budget expands hospital funding": [0, 0.83, 0.56],
            "Albion vs United: where to watch Premier League football": [0, 0, 1],
            "Albion vs City: where to watch Premier League football": [0.56, 0, 0.83],
        }
        self.embedder.vectors = headlines
        items = [payload(f"story-{i}", title) for i, title in enumerate(headlines)]
        self.stage(items[:1])
        self.worker.process()
        with self.archive.transaction() as connection:
            baseline = tuple(connection.execute("SELECT id, topic_id FROM events").fetchone())
        strict = ClusterWorker(self.archive, self.settings, self.embedder, topic_assignment="evidence")
        self.stage(items[1:])
        self.assertEqual(strict.process(), 4)
        self.assertEqual(strict.version, self.worker.version)
        with self.archive.transaction() as connection:
            events = list(map(tuple, connection.execute("SELECT id, topic_id FROM events ORDER BY id")))
            decisions = connection.execute(
                "SELECT reason, evidence FROM story_topic_decisions ORDER BY event_id",
            ).fetchall()
            self.assertEqual(events[0], baseline)
            self.assertEqual(events[1][1], baseline[1])
            self.assertEqual(len({topic for _, topic in events}), 4)
            self.assertEqual(decisions[0]["reason"], "shared_identifier")
            self.assertEqual(json.loads(decisions[0]["evidence"])[0]["via"], ["identifier"])
            self.assertEqual(decisions[1]["reason"], "conflicting_identifiers")
            self.assertEqual(decisions[-1]["reason"], "insufficient_action_evidence")
        self.assertEqual(self.worker.process(), 0)
        with self.archive.transaction() as connection:
            self.assertEqual(list(map(tuple, connection.execute(
                "SELECT id, topic_id FROM events ORDER BY id",
            ))), events)

    def test_evidence_topic_links_paraphrased_appeal_to_the_dated_ruling(self):
        ruling = "New York court struck down the congestion charge on November 3"
        appeal = "City appeals November 3 ruling that blocked New York’s downtown toll"
        self.embedder.vectors = {ruling: [1, 0], appeal: [0, 1]}
        strict = ClusterWorker(self.archive, self.settings, self.embedder, topic_assignment="evidence")
        self.stage([payload("ruling", ruling), payload("appeal", appeal)])
        self.assertEqual(strict.process(), 2)
        with self.archive.transaction() as connection:
            row = connection.execute(
                "SELECT reason, evidence FROM story_topic_decisions ORDER BY event_id DESC",
            ).fetchone()
            self.assertEqual(row["reason"], "concrete_continuation")
            self.assertEqual({fact["article_id"] for fact in json.loads(row["evidence"])[0]["evidence"]}, {1, 2})
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM topics").fetchone()[0], 1)

    def test_evidence_topic_leaves_two_supported_candidates_pending(self):
        headlines = {
            "Ghana’s 2027 budget expands education funding": [1, 0, 0],
            "Ghana earmarks prison funds in its 2027 budget": [0, 1, 0],
            "Parliament debates Ghana’s 2027 budget": [0, 0, 1],
        }
        self.embedder.vectors = headlines
        items = [payload(f"ambiguous-{i}", title) for i, title in enumerate(headlines)]
        self.stage(items[:2])
        self.assertEqual(self.worker.process(), 2)
        self.stage(items[2:])
        strict = ClusterWorker(self.archive, self.settings, self.embedder, topic_assignment="evidence")
        self.assertEqual(strict.process(), 1)
        with self.archive.transaction() as connection:
            row = connection.execute("SELECT reason, evidence FROM story_topic_decisions").fetchone()
            self.assertEqual(row["reason"], "ambiguous_supported_topics")
            self.assertEqual([r["outcome"] for r in json.loads(row["evidence"])], ["supported", "supported"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM topics").fetchone()[0], 3)

    def test_evidence_topics_retry_across_worker_restart_without_moving_memberships(self):
        opening = "Ghana’s 2027 budget expands education funding"
        developing = "Ghana announces a prison allocation"
        followup = "Ghana confirms prison allocation in its 2027 budget"
        self.embedder.vectors = {
            opening: [1, 0, 0], developing: [0, 1, 0], followup: [0, 1, 0],
        }
        self.archive.migrate_group_labels()
        strict = ClusterWorker(self.archive, self.settings, self.embedder, topic_assignment="evidence")
        self.stage([payload("opening", opening), payload("developing", developing)])
        self.assertEqual(strict.process(), 2)
        with self.archive.transaction() as connection:
            previous = connection.execute("SELECT topic_id FROM events ORDER BY id").fetchall()
            self.assertNotEqual(previous[0][0], previous[1][0])
            original = list(map(tuple, connection.execute(
                "SELECT article_id, event_id FROM memberships ORDER BY article_id",
            )))
        restarted = ClusterWorker(self.archive, self.settings, self.embedder, topic_assignment="evidence")
        self.stage([payload("followup", followup, outlet="two")])
        self.assertEqual(restarted.process(), 1)
        with self.archive.transaction() as connection:
            self.assertEqual(list(map(tuple, connection.execute(
                "SELECT article_id, event_id FROM memberships ORDER BY article_id",
            ))), [*original, (3, original[1][1])])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM topics").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM pending_topic_labels").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM events WHERE topic_id = ?",
                                                (previous[0][0],)).fetchone()[0], 2)
            self.assertEqual(connection.execute(
                "SELECT reason FROM story_topic_decisions WHERE event_id = ?", (original[1][1],),
            ).fetchone()[0], "shared_identifier")
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])

    def anchor_story(self, follow_up, vector, rule="anchor", follow_hours=3):
        primer = " ".join(["Officials said Leny Yoro and Manchester United spoke."] * 3)
        opening = "Leny Yoro sent off as Manchester United lose at Anfield"
        start = Window.for_day(DAY).start
        items = [
            payload("primer", "Club notes", published_at=start + timedelta(hours=1)),
            payload("opening", opening, published_at=start + timedelta(hours=2)),
            payload("follow", follow_up, outlet="two", published_at=start + timedelta(hours=follow_hours)),
        ]
        items[0]["description"] = primer
        self.embedder.vectors = {f"Club notes\n{primer}": [0, 0, 1], opening: [1, 0, 0], follow_up: vector}
        worker = ClusterWorker(self.archive, self.settings, self.embedder, topic_assignment=rule)
        self.stage(items)
        self.assertEqual(worker.process(), 3)
        with self.archive.transaction() as connection:
            return connection.execute("""
                SELECT d.reason, d.evidence, e.topic_id, (SELECT topic_id FROM events WHERE id = 2) AS opening
                FROM story_topic_decisions d JOIN events e ON e.id = d.event_id WHERE e.id = 3
            """).fetchone()

    def test_anchor_topic_links_a_close_follow_up_sharing_two_rare_names(self):
        row = self.anchor_story("Manchester United to appeal Leny Yoro red card", [0.82, 0.572, 0])
        self.assertEqual(row["reason"], "shared_anchor")
        self.assertEqual(row["topic_id"], row["opening"])
        record = next(r for r in json.loads(row["evidence"]) if r["outcome"] == "anchor_supported")
        self.assertEqual(record["anchor"]["anchors"], ["leny yoro", "manchester united"])
        self.assertIn("anchor", record["via"])

    def test_anchor_topic_needs_semantic_closeness(self):
        row = self.anchor_story("Manchester United to appeal Leny Yoro red card", [0.6, 0.8, 0])
        self.assertNotEqual(row["topic_id"], row["opening"])
        self.assertNotEqual(row["reason"], "shared_anchor")

    def test_anchor_topic_needs_two_shared_names(self):
        row = self.anchor_story("Manchester United confirm January transfer budget", [0.82, 0.572, 0])
        self.assertNotEqual(row["topic_id"], row["opening"])

    def near_story(self, vector, follow_hours=3):
        self.settings = replace(self.settings, event_threshold=0.879, event_semantic_override=0.95)
        return self.anchor_story("Fans react to Anfield defeat for Manchester United", vector, rule="near",
                                 follow_hours=follow_hours)

    def test_near_rule_links_an_event_a_looser_matcher_would_have_merged(self):
        row = self.near_story([0.86, 0.5103, 0])
        self.assertEqual(row["reason"], "near_merge")
        self.assertEqual(row["topic_id"], row["opening"])
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(DISTINCT event_id) FROM memberships").fetchone()[0], 3)
            self.assertEqual(tuple(connection.execute("SELECT * FROM story_near_links").fetchone()), (3, 2))

    def test_near_rule_ignores_events_inactive_for_more_than_a_day(self):
        row = self.near_story([0.86, 0.5103, 0], follow_hours=30)
        self.assertNotEqual(row["topic_id"], row["opening"])
        with self.archive.transaction() as connection:
            self.assertIsNone(connection.execute("SELECT * FROM story_near_links").fetchone())

    def rebuild_from(self, event_id):
        from observatory.topic_rebuild import rebuild

        with self.archive.transaction(write=True) as connection:
            version = get_state(connection, "active_clustering")
            since = connection.execute("SELECT first_at FROM events WHERE id = ?", (event_id,)).fetchone()[0]
            report = rebuild(connection, version, since, self.settings, utc_now())
            row = connection.execute("""
                SELECT d.reason, e.topic_id, (SELECT topic_id FROM events WHERE id = 2) AS opening
                FROM story_topic_decisions d JOIN events e ON e.id = d.event_id WHERE e.id = 3
            """).fetchone()
            return report, row

    def test_rebuild_drops_near_links_outside_the_current_window(self):
        from observatory.topic_assignment import TopicNear

        with patch.object(TopicNear, "near_gap", timedelta(hours=96)):
            row = self.near_story([0.86, 0.5103, 0], follow_hours=30)
        self.assertEqual(row["reason"], "near_merge")
        report, row = self.rebuild_from(1)
        self.assertEqual(report["events"], 3)
        self.assertNotEqual(row["reason"], "near_merge")
        self.assertNotEqual(row["topic_id"], row["opening"])

    def test_rebuild_keeps_near_links_inside_the_window(self):
        self.near_story([0.86, 0.5103, 0])
        report, row = self.rebuild_from(1)
        self.assertEqual(report["near_links"], 1)
        self.assertEqual(row["reason"], "near_merge")
        self.assertEqual(row["topic_id"], row["opening"])

    def test_rebuild_leaves_events_before_the_cut_in_place(self):
        from observatory.topic_assignment import TopicNear

        with patch.object(TopicNear, "near_gap", timedelta(hours=96)):
            self.near_story([0.86, 0.5103, 0], follow_hours=30)
        with self.archive.transaction() as connection:
            before = connection.execute("SELECT id, topic_id FROM events WHERE id < 3").fetchall()
        report, row = self.rebuild_from(3)
        self.assertEqual(report["events"], 1)
        self.assertNotEqual(row["topic_id"], row["opening"])
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT id, topic_id FROM events WHERE id < 3").fetchall(), before)

    def test_rebuild_shortlist_matches_the_worker_query(self):
        from observatory.topic_assignment import TopicNear, load_lexicon
        from observatory.topic_rebuild import EventIndex, RebuildNear

        self.near_story([0.86, 0.5103, 0], follow_hours=30)
        with self.archive.transaction() as connection:
            version = get_state(connection, "active_clustering")
            event = connection.execute("SELECT * FROM events WHERE id = 3").fetchone()
            lexicon, gap = load_lexicon(connection), timedelta(days=28)
            lower, upper = "2000-01-01", "2100-01-01"
            worker = TopicNear(connection, version, gap, lexicon)._shortlist(event, [], lower, upper)
            fast = RebuildNear(connection, version, gap, lexicon, EventIndex(connection, version))
            fast = fast._shortlist(event, [], lower, upper)
            self.assertEqual(worker[1].keys(), fast[1].keys())
            for key, (topic, score) in worker[1].items():
                self.assertEqual(fast[1][key][0], topic)
                self.assertAlmostEqual(fast[1][key][1], score, places=5)

    def test_near_rule_ignores_events_below_the_looser_threshold(self):
        row = self.near_story([0.84, 0.5426, 0])
        self.assertNotEqual(row["topic_id"], row["opening"])

    def test_anchor_mode_rejects_unknown_rule_names(self):
        with self.assertRaises(ValueError):
            ClusterWorker(self.archive, self.settings, self.embedder, topic_assignment="anchors")

    def test_evidence_topic_review_expires(self):
        opening = "Ghana’s 2027 budget expands education funding"
        developing = "Ghana announces a prison allocation"
        followup = "Ghana confirms prison allocation in its 2027 budget"
        self.embedder.vectors = {
            opening: [1, 0, 0], developing: [0, 1, 0], followup: [0, 1, 0],
        }
        strict = ClusterWorker(self.archive, self.settings, self.embedder, topic_assignment="evidence")
        now = utc_now()
        self.stage([payload("opening", opening), payload("developing", developing)])
        with patch("observatory.clustering.utc_now", return_value=now):
            strict.process()
        self.stage([payload("followup", followup, outlet="two")])
        with patch("observatory.clustering.utc_now", return_value=now + timedelta(hours=49)):
            self.assertEqual(strict.process(), 1)
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM topics").fetchone()[0], 2)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM story_topic_reviews").fetchone()[0], 0)

    def test_topic_matches_updated_opening_event_without_shared_title_terms(self):
        self.stage([
            payload("opening", "Harbor board votes"),
            payload("update", "Harbor plans updated"),
        ])
        self.assertEqual(self.worker.process(), 2)
        self.stage([payload("development", "Quayside service approved")])
        self.assertEqual(self.worker.process(), 1)
        with self.archive.transaction() as connection:
            events = connection.execute("SELECT topic_id, topic_score FROM events ORDER BY id").fetchall()
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["topic_id"], events[1]["topic_id"])
        self.assertGreaterEqual(events[1]["topic_score"], 0.80)
        self.assertLess(events[1]["topic_score"], 0.90)

    def test_topic_rule_upgrade_keeps_existing_assignments_and_ids(self):
        legacy_settings = replace(self.settings, topic_threshold=0.76, topic_min_shared_terms=1)
        with patch("observatory.clustering.ALGORITHM_REVISION", "centroid-anchor-and-title-2"):
            legacy = ClusterWorker(self.archive, legacy_settings, self.embedder)
        self.stage([payload("opening", "Harbor trial")])
        self.assertEqual(legacy.process(), 1)
        with self.archive.transaction() as connection:
            original = tuple(connection.execute("SELECT id, topic_id FROM events").fetchone())

        self.worker.verify_active()
        self.stage([payload("development", "Harbor opening")])
        self.assertEqual(self.worker.process(), 1)
        self.assertEqual(ClusterWorker(self.archive, self.settings, self.embedder).process(), 0)
        with self.archive.transaction() as connection:
            events = [tuple(row) for row in connection.execute("SELECT id, topic_id FROM events ORDER BY id")]
            self.assertEqual(get_state(connection, "active_clustering"), legacy.version)
            change = json.loads(get_state(connection, f"topic_rule_cutover:{legacy.version}"))
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0], original)
        self.assertEqual(events[1][1], original[1])
        self.assertEqual(change["after_event_id"], original[0])
        self.assertEqual(change["parameters"]["topic_threshold"], 0.80)

    def test_archive_filter_keeps_legitimate_article_from_same_outlet(self):
        gate = payload("gate", "DPG Media Privacy Gate", url=PRIVACY_GATE_URL)
        wait_page = payload("wait", "Just a moment, please...")
        challenge_page = payload("challenge", "Challenge Validation")
        article = payload("article", "Harbor trial", url="https://www.hln.be/nieuws/harbor-trial~abc/")
        for item in (gate, wait_page, challenge_page, article):
            item["source"] = {"name": "HLN", "url": "https://www.hln.be"}
        self.assertEqual(self.stage([gate, wait_page, challenge_page, article])[1], 1)
        self.assertEqual(self.worker.process(), 1)
        self.assertEqual(self.embedder.calls, [article["title"]])
        with self.archive.transaction() as connection:
            row = connection.execute("SELECT title, url FROM articles").fetchone()
        self.assertEqual((row["title"], row["url"]), (article["title"], article["url"]))

    def test_cleanup_removes_goal_from_existing_dashboard_and_prevents_reingestion(self):
        goal = payload("goal", "Harbor trial", url="https://www.goal.com/en/news/trial")
        goal["source"] = {"name": "Goal.com", "url": "https://www.goal.com"}
        goal_subdomain = payload("edition", "Research grant", url="https://edition.goal.com/news/grant")
        goal_subdomain["source"] = {"name": "Mirror", "url": "https://edition.example"}
        other = payload("other", "Harbor plans updated")
        self.archive.migrate_group_labels()
        self.insert_legacy_article(goal)
        self.insert_legacy_article(goal_subdomain)
        self.stage([other])
        self.assertEqual(self.worker.process(), 3)
        with self.archive.transaction() as connection:
            event = connection.execute("SELECT id, topic_id FROM events WHERE label = ?", (goal["title"],)).fetchone()
        client = create_app(Archive(self.archive.path, read_only=True)).test_client()
        query = f"?day={DAY}&start={DAY}&end={DAY}"
        event_path = f"/events/{event['id']}{query}"
        before = client.get(event_path).get_data(as_text=True)
        self.assertIn(goal["url"], before)
        self.assertIn(other["url"], before)

        with patch.object(sys, "argv", [
            "observatory", "--database", str(self.archive.path), "cleanup", "--excluded-outlets",
        ]):
            self.assertEqual(run(parse_args()), 0)
        self.assertEqual(purge_excluded_outlets(self.archive), 0)
        self.assertEqual(self.stage([goal, goal_subdomain])[1], 0)
        with self.archive.transaction() as connection:
            events, stats, _, _ = event_day(connection, self.worker.version, DAY, None, 1)
            self.assertEqual((stats["articles"], stats["outlets"], stats["events"]), (1, 1, 1))
            self.assertEqual(events[0]["label"], other["title"])
            self.assertEqual([row["domain"] for row in outlet_list(connection, self.worker.version)], ["one.example"])
            for table in ("articles", "article_origins", "embeddings", "memberships", "topics"):
                self.assertEqual(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 1)
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
        for path in (f"/{query}", event_path, f"/topics/{event['topic_id']}{query}", f"/coverage{query}"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertNotIn(b"goal.com", response.data.lower())
        self.assertIn(other["url"], client.get(event_path).get_data(as_text=True))

    def test_cleanup_removes_legacy_gates_and_repairs_groups(self):
        legitimate = payload(
            "article", "Harbor trial", url="https://www.hln.be/nieuws/harbor-trial~abc/",
        )
        legitimate["source"] = {"name": "HLN", "url": "https://www.hln.be"}
        self.stage([legitimate])
        # Il gate inglese entra nello stesso evento sintetico; quello olandese
        # crea gruppi separati e verifica anche la rimozione dei gruppi orfani.
        for language in ("en", "nl"):
            gate = payload(f"legacy-{language}", "DPG Media Privacy Gate", url=f"{PRIVACY_GATE_URL}&lang={language}")
            gate["lang"] = language
            gate["source"] = legitimate["source"]
            self.insert_legacy_article(gate)
        self.assertEqual(self.worker.process(), 3)
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM events").fetchone()[0], 2)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM topics").fetchone()[0], 2)

        self.assertEqual(purge_technical_articles(self.archive), 2)
        self.assertEqual(purge_technical_articles(self.archive), 0)
        with self.archive.transaction() as connection:
            events, stats, _, _ = event_day(connection, self.worker.version, DAY, None, 1)
            self.assertEqual((stats["articles"], stats["events"]), (1, 1))
            self.assertEqual(events[0]["label"], "Harbor trial")
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM memberships").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM events").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM topics").fetchone()[0], 1)

    def test_cleanup_removes_wait_pages_repairs_labels_and_keeps_clustering(self):
        self.archive.migrate_group_labels()
        self.insert_legacy_article(payload("wait-one", "Just a moment..."))
        self.stage([payload("news", "Harbor trial")])
        self.insert_legacy_article(payload("wait-two", "One moment, please…", outlet="two"))
        self.assertEqual(self.worker.process(), 3)
        with self.archive.transaction(write=True) as connection:
            event = connection.execute("SELECT id, topic_id FROM events WHERE label = 'Just a moment...'").fetchone()
            deleted_id = connection.execute("SELECT MAX(id) FROM articles").fetchone()[0]
            connection.execute(
                """
                UPDATE topics SET label_title = label, label_article_id = (SELECT MIN(id) FROM articles),
                    label_tags = '["moment", "wait"]', label_tag_keys = '["moment", "wait"]'
                WHERE id = ?
                """,
                (event["topic_id"],),
            )

        with patch.object(sys, "argv", ["observatory", "--database", str(self.archive.path), "cleanup"]):
            self.assertEqual(run(parse_args()), 0)
        with self.archive.transaction() as connection:
            [remaining_event] = connection.execute("SELECT id, label FROM events").fetchall()
            [remaining_topic] = connection.execute(
                "SELECT id, label, label_article_id, label_tags, label_tag_keys FROM topics"
            ).fetchall()
            self.assertEqual(tuple(remaining_event), (event["id"], "Harbor trial"))
            self.assertEqual(
                tuple(remaining_topic), (event["topic_id"], "Harbor trial", None, '["Topic to review"]', "[]"),
            )
            for table, group_id in (("pending_event_labels", event["id"]), ("pending_topic_labels", event["topic_id"])):
                [pending] = connection.execute(f"SELECT group_id, last_article_id FROM {table}").fetchall()
                self.assertEqual(tuple(pending), (group_id, 0))
            for table in ("articles", "article_origins", "embeddings", "memberships"):
                self.assertEqual(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 1)

        self.stage([payload("next", "Harbor trial")])
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT MAX(id) FROM articles").fetchone()[0], deleted_id)
        self.assertEqual(self.worker.process(), 1)

    def test_cleanup_requeues_labels_on_legacy_schema(self):
        migrations = Path(__file__).resolve().parents[1] / "observatory" / "migrations"
        with self.archive.transaction(write=True) as connection:
            for name in ("0001_group_labels.sql", "0002_label_runtime.sql"):
                connection.executescript((migrations / name).read_text(encoding="utf-8"))
        self.stage([payload("news", "Harbor trial")])
        self.insert_legacy_article(payload("wait", "Checking your browser"))
        self.assertEqual(self.worker.process(), 2)

        with self.archive.transaction(write=True) as connection:
            connection.execute("""
                UPDATE topics SET label_tags = '["browser", "security"]',
                    label_tag_keys = '["browser", "security"]', label_tags_score = 0.5
            """)

        self.assertEqual(purge_technical_articles(self.archive), 1)
        with self.archive.transaction() as connection:
            [topic] = connection.execute("SELECT label_tags, label_tag_keys, label_tags_score FROM topics").fetchall()
            self.assertEqual(tuple(topic), ("[]", "[]", None))
            for table in ("pending_event_labels", "pending_topic_labels"):
                [pending] = connection.execute(f"SELECT last_article_id FROM {table}").fetchall()
                self.assertEqual(pending["last_article_id"], 0)

    def test_cluster_skips_wait_page_removed_during_embedding(self):
        item = payload("reused", "Just a moment...")
        self.insert_legacy_article(item)
        embed = self.embedder.embed

        def cleanup_during_embedding(texts):
            if texts == [item["title"]]:
                self.assertEqual(purge_technical_articles(self.archive), 1)
                self.assertEqual(self.stage([dict(item, title="Research grant")])[1], 1)
            return embed(texts)

        with patch.object(self.embedder, "embed", side_effect=cleanup_during_embedding):
            self.assertEqual(self.worker.process(), 1)
        self.assertEqual(self.embedder.calls, [item["title"], "Research grant"])
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT label FROM events").fetchone()[0], "Research grant")

    def test_recovers_staged_and_late_articles(self):
        self.stage([payload("1", "Harbor trial")])
        self.embedder.available = False
        with self.assertRaises(EmbeddingError):
            self.worker.process()
        with self.archive.transaction() as connection:
            self.assertIsNone(archive_summary(connection)["last_success"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM articles").fetchone()[0], 1)
        self.embedder.available = True
        self.assertEqual(self.worker.process(), 1)
        self.stage([payload("2", "Research grant")])
        previous_day = Window.for_day(DAY - timedelta(days=1))
        self.stage([payload("3", "Harbor trial", published_at=previous_day.start)], window=previous_day)
        self.embedder.calls.clear()
        self.assertEqual(self.worker.process(), 2)
        self.assertEqual(self.embedder.calls, ["Harbor trial", "Research grant"])
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM events").fetchone()[0], 2)
            self.assertIsNotNone(archive_summary(connection)["last_success"])

    def test_rebuild_caches_embeddings_and_keeps_old_links(self):
        self.stage([payload("1", "Harbor trial"), payload("2", "Harbor opening")])
        self.worker.process()
        with self.archive.transaction() as connection:
            old_event = connection.execute("SELECT id FROM events LIMIT 1").fetchone()[0]
        rebuilt = ClusterWorker(
            self.archive,
            replace(self.settings, event_threshold=0.78, topic_threshold=0.72),
            self.embedder,
        )
        with self.assertRaises(ValueError):
            rebuilt.verify_active()
        self.assertEqual(rebuilt.process(rebuild=True), 2)
        self.assertEqual(len(self.embedder.calls), 2)
        with self.archive.transaction() as connection:
            self.assertEqual(get_state(connection, "active_clustering"), rebuilt.version)
            self.assertEqual(connection.execute(
                "SELECT COUNT(*) FROM events WHERE version = ?", (rebuilt.version,)
            ).fetchone()[0], 1)
        self.assertEqual(create_app(self.archive).test_client().get(f"/events/{old_event}").status_code, 200)

    def test_covered_zero_and_acquisition_gap_are_distinct(self):
        midnight = Window.for_day(DAY).start
        midday = midnight + timedelta(hours=12)
        tomorrow = Window.for_day(DAY + timedelta(days=1))
        self.stage([], window=Window(midnight, midday))
        self.stage([], window=Window(midday, tomorrow.start))
        self.stage([], window=tomorrow, scope=ScopeResult("error", error="Simulated quota failure"))
        self.worker.process()
        with self.archive.transaction() as connection:
            days = coverage_by_day(connection, DAY, DAY + timedelta(days=1))
        chart = chart_data(days, [{"id": 1, "label": "Event", "totals": {}}])
        self.assertEqual([day["status"] for day in days], ["covered", "missing"])
        self.assertEqual(chart["series"][0]["points"], [0, None])

    def test_dashboard_counts_match_archive_and_original_links(self):
        self.stage([
            payload("1", "Harbor trial"),
            payload("2", "Harbor trial", outlet="two"),
            payload("3", "Research grant"),
        ])
        self.worker.process()
        with self.archive.transaction() as connection:
            event = connection.execute("SELECT id, topic_id FROM events WHERE label = 'Harbor trial'").fetchone()
            outlet = connection.execute("SELECT id FROM publishers WHERE name = 'Two'").fetchone()[0]
        client = create_app(self.archive).test_client()
        query = f"?day={DAY}&start={DAY}&end={DAY}&outlet={outlet}"
        home = client.get("/" + query)
        self.assertEqual(home.status_code, 200)
        data = re.search(rb'<script type="application/json">(.*?)</script>', home.data).group(1)
        # La panoramica non filtra per testata: conta gli articoli di tutte le testate.
        self.assertEqual(json.loads(data)["series"][0]["points"], [2])
        response = client.get(f"/events/{event['id']}" + query)
        self.assertIn(b'href="https://two.example/2" target="_blank" rel="noopener noreferrer"', response.data)
        self.assertIn(b'https://one.example/1', response.data)
        self.assertIn(b'id="day-events-heading"', client.get(f"/topics/{event['topic_id']}" + query).data)
        self.assertIn(b'Article dates in the archive', client.get("/coverage" + query).data)
        self.assertEqual(client.get("/?start=invalid").status_code, 400)
        self.assertEqual(client.get("/events/9999").status_code, 404)

    def test_article_images_survive_schema_upgrade_and_deduplication(self):
        first = payload("1", "Harbor trial")
        second = payload("2", "Harbor opening")
        self.assertEqual(self.stage([first, second])[1], 2)
        with self.archive.transaction(write=True) as connection:
            connection.execute("ALTER TABLE articles DROP COLUMN image_url")
        self.archive.initialize()
        self.archive.initialize()

        first["image"] = "https://photos.example/harbor.jpg?signature=fixture"
        second["image"] = "https://photos.example/opening.jpg"
        self.assertEqual(self.stage([first])[1], 0)
        self.assertEqual(self.stage([second], source="Second dataset")[1], 0)
        with self.archive.transaction() as connection:
            urls = [row["image_url"] for row in connection.execute("SELECT image_url FROM articles ORDER BY id")]
        self.assertEqual(urls, [first["image"], second["image"]])
        for invalid in ("http://photos.example/insecure.jpg", "https://broken[", ["https://photos.example/"]):
            with self.subTest(image=invalid):
                self.assertIsNone(Article.normalize(dict(first, image=invalid), "en").image_url)

    def test_day_overview_ranks_events_by_outlets_and_reads_counts_as_minimums(self):
        self.stage([
            payload("1", "Harbor trial"),
            payload("2", "Harbor trial", outlet="two"),
            payload("3", "Research grant"),
            payload("4", "Research grant", url="https://one.example/4b"),
            payload("5", "Research grant", url="https://one.example/5b"),
        ])
        self.worker.process()
        with self.archive.transaction() as connection:
            version = archive_summary(connection)["version"]
            overview = day_overview(connection, version, DAY, None, limit=5)
        self.assertEqual([(event["outlets"], event["articles"]) for event in overview["events"]], [(2, 2), (1, 3)])
        self.assertEqual(overview["stats"]["shared_events"], 1)
        home = create_app(self.archive).test_client().get(f"/?day={DAY}&start={DAY}&end={DAY}").get_data(as_text=True)
        self.assertLess(home.index("Harbor trial"), home.index("Research grant"))
        self.assertIn("at least 3 articles", home)
        chart = json.loads(re.search(r'<script type="application/json">(.*?)</script>', home, re.S).group(1))
        self.assertEqual(chart["kind"], "panels")
        self.assertEqual(chart["collected"], [5])
        # Ogni pannello porta i totali del topic nel periodo, mostrati sopra la sua riga.
        for series in chart["series"]:
            self.assertEqual(series["articles"], sum(point or 0 for point in series["points"]))
            self.assertGreaterEqual(series["outlets"], 1)
        event_id = re.search(r'href="/events/(\d+)', home).group(1)
        event = create_app(self.archive).test_client().get(f"/events/{event_id}").get_data(as_text=True)
        timeline = json.loads(re.search(r'<script type="application/json">(.*?)</script>', event, re.S).group(1))
        # L'istogramma della timeline conta tutti gli articoli dell'evento, con lo stato dei giorni.
        self.assertEqual(len(timeline["times"]), sum(timeline["outlet_articles"].values()))
        self.assertEqual([day["status"] for day in timeline["days"]], ["covered"])
        for invalid in ("/?events=7", "/?topics=some", f"/events/1?sort=random"):
            with self.subTest(path=invalid):
                self.assertEqual(create_app(self.archive).test_client().get(invalid).status_code, 400)

    def test_day_merge_counts_similar_same_day_events_together_in_the_daily_view(self):
        # "Harbor trial" e "Harbor opening" hanno coseno 0.828: il matcher (0.835) li
        # tiene separati, l'unione giornaliera a 0.80 li conta insieme.
        self.stage([
            payload("1", "Harbor trial"),
            payload("2", "Harbor trial", outlet="two"),
            payload("3", "Harbor opening", outlet="three"),
            payload("4", "Research grant"),
        ])
        with patch.dict("os.environ", {"OBS_EVENT_DAY_MERGE": "0.80"}):
            worker = ClusterWorker(self.archive, self.settings, self.embedder)
        worker.process()
        with self.archive.transaction() as connection:
            version = archive_summary(connection)["version"]
            trial, opening = (connection.execute(
                "SELECT id FROM events WHERE label = ?", (label,)).fetchone()[0] for label in ("Harbor trial", "Harbor opening"))
            merges = connection.execute("SELECT day, event_id, story_id FROM event_merges").fetchall()
            overview = day_overview(connection, version, DAY, None, limit=5)
        self.assertEqual([tuple(row) for row in merges], [(DAY.isoformat(), opening, trial)])
        self.assertEqual(
            [(event["id"], event["outlets"], event["articles"], event["parts"]) for event in overview["events"]],
            [(trial, 3, 3, 2), (overview["events"][1]["id"], 1, 1, 1)],
        )
        self.assertEqual(overview["stats"]["events"], 2)
        client = create_app(self.archive).test_client()
        story = client.get(f"/events/{trial}").get_data(as_text=True)
        self.assertNotIn("joined for the daily view", story)
        self.assertIn("https://three.example/3", story)
        part = client.get(f"/events/{opening}").get_data(as_text=True)
        self.assertNotIn("counted with", part)

        # Una soglia più alta ricalcola il giorno da zero e toglie l'unione.
        with patch.dict("os.environ", {"OBS_EVENT_DAY_MERGE": "0.90"}):
            stricter = ClusterWorker(self.archive, self.settings, self.embedder)
        self.assertEqual(stricter.refresh_day_merges([DAY.isoformat()]), {DAY.isoformat(): 0})
        with self.archive.transaction() as connection:
            self.assertEqual(len(day_overview(connection, version, DAY, None)["events"]), 3)

    def test_day_merge_does_not_chain_through_live_blogs_or_partial_similarity(self):
        from observatory.event_merges import day_groups

        match, other = [1.0, 0.0, 0.0], [0.6, 0.8, 0.0]
        blog = [0.89, 0.46, 0.0]
        rows = [
            (1, "en", "Barcelona beat City in Champions League", 1, match),
            (2, "en", "City v Barcelona, Leipzig v United and more: Champions League live", 2, blog),
            (3, "en", "Leipzig beat United in Champions League", 3, other),
        ]
        self.assertEqual(day_groups(rows, 0.88), {})
        # Senza il live blog, due eventi vicini si uniscono sotto quello con più testate.
        rows = [
            (1, "en", "Barcelona beat City in Champions League", 1, match),
            (1, "en", "Barcelona beat City in Champions League", 4, match),
            (2, "en", "City lose to Barcelona", 2, [0.95, 0.31, 0.0]),
        ]
        self.assertEqual(set(day_groups(rows, 0.88)), {2})
        self.assertEqual(day_groups(rows, 0.88)[2][0], 1)

    def test_day_merge_is_off_without_the_setting(self):
        self.stage([payload("1", "Harbor trial"), payload("3", "Harbor opening", outlet="three")])
        with patch.dict("os.environ", {"OBS_EVENT_DAY_MERGE": ""}):
            worker = ClusterWorker(self.archive, self.settings, self.embedder)
        worker.process()
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM event_merges").fetchone()[0], 0)
        with patch.dict("os.environ", {"OBS_EVENT_DAY_MERGE": "1.5"}), self.assertRaises(ValueError):
            ClusterWorker(self.archive, self.settings, self.embedder)

    def fusion_worker(self, fusion_from, *, merge="0.80"):
        # Soglia topic alta: "Harbor opening" (coseno 0.828) apre un topic suo.
        settings = ClusteringSettings(topic_threshold=0.90)
        with patch.dict("os.environ", {"OBS_EVENT_DAY_MERGE": merge, "OBS_EVENT_DAY_FUSION_FROM": fusion_from}):
            return ClusterWorker(self.archive, settings, self.embedder)

    def stage_harbor_story(self):
        next_day = Window.for_day(DAY + timedelta(days=1)).start + timedelta(hours=9)
        self.stage([
            payload("1", "Harbor trial"),
            payload("2", "Harbor trial", outlet="two"),
            payload("3", "Harbor opening", outlet="three"),
            payload("4", "Research grant"),
        ])
        self.stage([payload("5", "Harbor opening", outlet="four", published_at=next_day)],
                   window=Window.for_day(DAY + timedelta(days=1)))

    def test_day_fusion_moves_joined_events_into_one_event_and_topic(self):
        self.stage_harbor_story()
        # Fusione spenta finché il giorno di partenza è nel futuro: restano tre eventi.
        worker = self.fusion_worker((DAY + timedelta(days=5)).isoformat())
        worker.process()
        with self.archive.transaction() as connection:
            trial, opening = (connection.execute(
                "SELECT id, topic_id FROM events WHERE label = ?", (label,)).fetchone() for label in ("Harbor trial", "Harbor opening"))
            self.assertNotEqual(trial["topic_id"], opening["topic_id"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM event_merges").fetchone()[0], 1)

        # Prova a vuoto: riferisce la fusione e non cambia nulla.
        from observatory.event_fusion import fuse_day

        with self.archive.transaction(write=True) as connection:
            stats = fuse_day(connection, worker.version, DAY.isoformat(), worker.model, 0.80, dry_run=True)
        self.assertEqual((stats["groups"], stats["events_absorbed"], stats["articles_moved"], stats["topics_changed"]),
                         (1, 1, 2, 1))
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM events").fetchone()[0], 3)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM event_fusions").fetchone()[0], 0)

        worker = self.fusion_worker(DAY.isoformat())
        fused = worker.fuse_closed_days()
        self.assertEqual([(row["day"], row["events_absorbed"]) for row in fused][0], (DAY.isoformat(), 1))
        with self.archive.transaction() as connection:
            events = connection.execute("SELECT id, topic_id, label FROM events ORDER BY id").fetchall()
            self.assertEqual([row["label"] for row in events], ["Harbor trial", "Research grant"])
            # Anche l'articolo del giorno dopo segue l'evento assorbito.
            articles = connection.execute(
                "SELECT COUNT(*) FROM memberships WHERE event_id = ?", (trial["id"],)).fetchone()[0]
            self.assertEqual(articles, 4)
            topics = {row[0] for row in connection.execute("SELECT id FROM topics")}
            self.assertEqual(topics, {row["topic_id"] for row in events})
            self.assertNotIn(opening["topic_id"], topics)
            log = connection.execute("SELECT * FROM event_fusions").fetchone()
            self.assertEqual((log["event_id"], log["story_id"], log["topic_id"]),
                             (opening["id"], trial["id"], opening["topic_id"]))
            self.assertEqual(len(json.loads(log["article_ids"])), 2)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM event_merges").fetchone()[0], 0)
            through = json.loads(get_state(connection, f"event_fusion_through:{worker.version}"))
            self.assertEqual(through["from"], DAY.isoformat())
            self.assertGreater(through["through"], DAY.isoformat())
            version = archive_summary(connection)["version"]
            overview = day_overview(connection, version, DAY, None, limit=5)
        self.assertEqual([(event["outlets"], event["articles"]) for event in overview["events"]], [(3, 3), (1, 1)])
        client = create_app(self.archive).test_client()
        moved = client.get(f"/events/{opening['id']}?sort=oldest")
        self.assertEqual(moved.status_code, 301)
        self.assertTrue(moved.headers["Location"].endswith(f"/events/{trial['id']}?sort=oldest"))
        self.assertEqual(client.get("/events/999").status_code, 404)
        # Una seconda passata non trova più nulla da fondere.
        self.assertEqual(worker.fuse_closed_days(revisit={DAY.isoformat()})[0]["events_absorbed"], 0)

    def test_day_fusion_keeps_events_apart_beyond_the_span_limit(self):
        # "Harbor opening" torna tre giorni dopo: l'evento unito coprirebbe quattro giorni.
        later = Window.for_day(DAY + timedelta(days=3)).start + timedelta(hours=9)
        self.stage([
            payload("1", "Harbor trial"),
            payload("2", "Harbor trial", outlet="two"),
            payload("3", "Harbor opening", outlet="three"),
        ])
        self.stage([payload("5", "Harbor opening", outlet="four", published_at=later)],
                   window=Window.for_day(DAY + timedelta(days=3)))
        self.fusion_worker((DAY + timedelta(days=30)).isoformat()).process()
        from observatory.event_fusion import fuse_day

        for max_days, absorbed in ((3, 0), (4, 1)):
            with self.subTest(max_days=max_days), self.archive.transaction(write=True) as connection:
                version = archive_summary(connection)["version"]
                stats = fuse_day(connection, version, DAY.isoformat(), TestEmbedder.cache_key, 0.80,
                                 dry_run=True, max_days=max_days, retopic=False)
                self.assertEqual(stats["events_absorbed"], absorbed)

        # Variante: l'evento tenuto separato passa almeno nel topic dell'altro.
        with self.archive.transaction(write=True) as connection:
            stats = fuse_day(connection, version, DAY.isoformat(), TestEmbedder.cache_key, 0.80,
                             max_days=3, retopic=True)
        self.assertEqual((stats["events_absorbed"], stats["kept_apart"], stats["topic_moves"]), (0, 1, 1))
        with self.archive.transaction() as connection:
            topics = {row[0] for row in connection.execute("SELECT DISTINCT topic_id FROM events")}
            move = connection.execute("SELECT event_id, topic_id, story_topic_id FROM event_topic_moves").fetchone()
            self.assertEqual(len(topics), 1)
            self.assertEqual(topics, {move["story_topic_id"]})
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM topics").fetchone()[0], 1)

    def test_day_fusion_waits_for_the_day_to_close_and_needs_the_day_merge(self):
        self.stage_harbor_story()
        worker = self.fusion_worker(DAY.isoformat())
        before_close = Window.for_day(DAY + timedelta(days=1)).start + timedelta(hours=5)
        self.assertEqual(worker.fuse_closed_days(now=before_close), [])
        worker.process()
        with self.archive.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM events").fetchone()[0], 2)
        with self.assertRaises(ValueError):
            self.fusion_worker(DAY.isoformat(), merge="")
        with patch.dict("os.environ", {"OBS_EVENT_DAY_MERGE": "0.88", "OBS_EVENT_DAY_FUSION_FROM": "tomorrow"}), \
                self.assertRaises(ValueError):
            ClusterWorker(self.archive, self.settings, self.embedder)

    def test_daily_points_keep_gaps_empty_and_partial_days_at_zero(self):
        days = [
            {"day": "2025-11-17", "status": "covered"},
            {"day": "2025-11-18", "status": "partial"},
            {"day": "2025-11-19", "status": "missing"},
            {"day": "2025-11-20", "status": "covered"},
        ]
        self.assertEqual(daily_points(days, {"2025-11-20": 4}), [0, 0, None, 4])

    def test_highest_day_prefers_complete_days_and_skips_today(self):
        days = [
            {"day": "2025-11-17", "status": "covered"},
            {"day": "2025-11-18", "status": "partial"},
            {"day": "2025-11-19", "status": "covered"},
        ]
        totals = {"2025-11-17": 3, "2025-11-18": 9, "2025-11-19": 3}
        self.assertEqual(highest_day(days, totals, date(2025, 11, 20)), "2025-11-19")
        self.assertEqual(highest_day(days, totals, date(2025, 11, 19)), "2025-11-17")
        self.assertEqual(highest_day(days[1:2], totals, date(2025, 11, 20)), "2025-11-18")
        self.assertIsNone(highest_day(days, {}, date(2025, 11, 20)))

    def test_topic_and_event_pages_show_the_day_events_and_every_article(self):
        self.stage([payload("1", "Harbor trial"), payload("2", "Harbor trial", outlet="two")])
        self.worker.process()
        with self.archive.transaction() as connection:
            event = connection.execute("SELECT id, topic_id FROM events").fetchone()
        client = create_app(self.archive).test_client()
        query = f"?day={DAY}&start={DAY}&end={DAY}"
        topic = client.get(f"/topics/{event['topic_id']}" + query).get_data(as_text=True)
        self.assertIn('<span class="selected-flag">Highest day</span>', topic)
        self.assertIn('<span class="tag-new">New</span>', topic)
        chart = json.loads(re.search(r'<script type="application/json">(.*?)</script>', topic, re.S).group(1))
        self.assertEqual((chart["kind"], chart["selected"], chart["points"]), ("columns", DAY.isoformat(), [2]))
        chosen = client.get(f"/topics/{event['topic_id']}" + query + f"&on={DAY}").get_data(as_text=True)
        self.assertNotIn('<span class="selected-flag">Highest day</span>', chosen)
        page = client.get(f"/events/{event['id']}" + query + "&sort=outlet").get_data(as_text=True)
        self.assertLess(page.index("https://one.example/1"), page.index("https://two.example/2"))
        dots = json.loads(re.search(r'<script type="application/json">(.*?)</script>', page, re.S).group(1))
        self.assertEqual(len(dots["articles"]), 2)
        self.assertEqual(len(dots["bounds"]), 2)

    def test_dashboard_topic_tags_and_sections(self):
        self.stage([
            dict(payload("1", "Harbor trial"), image="https://photos.example/trial.jpg"),
            dict(payload("2", "Harbor opening"), image="https://photos.example/opening.jpg"),
        ])
        self.worker.process()
        self.archive.migrate_group_labels()
        with self.archive.transaction(write=True) as connection:
            connection.execute("""
                UPDATE topics SET label_article_id = 1, label_title = 'Representative harbor title',
                                  label_tags = '["Harbor", "opening"]'
            """)
        client = create_app(self.archive).test_client()
        home = client.get(f"/?day={DAY}&start={DAY}&end={DAY}").get_data(as_text=True)
        self.assertLess(home.index('id="day-heading"'), home.index('id="period-heading"'))
        self.assertLess(home.index('id="period-heading"'), home.index('id="topics-heading"'))
        # I topic si leggono con i tag come nome breve; il titolo completo resta nel tooltip.
        self.assertIn('title="Representative harbor title"', home)
        self.assertIn(">Harbor · opening</a>", home)
        # Ogni grafico ha sopra il suo riquadro di spiegazione.
        self.assertLess(home.index('id="day-explain"'), home.index('class="chart-box"'))
        self.assertIn('id="period-explain"', home)
        self.assertIn("articles are a sample collected from GNews", home)
        # Le immagini delle testate non vengono caricate dalla dashboard principale.
        self.assertNotIn("https://photos.example/", home)

    def test_dashboard_topic_period_is_chosen_apart_from_the_event_day(self):
        self.stage([payload("1", "Harbor trial")])
        self.worker.process()
        client = create_app(self.archive).test_client()
        previous = DAY - timedelta(days=1)

        def period(html):
            return re.search(r'id="period-heading">.*?<span class="when">(.*?)</span>', html, re.S).group(1)

        home = client.get(f"/?day={DAY}&end={DAY}&days=5").get_data(as_text=True)
        self.assertEqual(period(home), "Nov 14 – Nov 18, 2025")
        # Niente barra dei filtri in alto: il giorno si sceglie negli eventi, il periodo nei topic.
        self.assertNotIn('class="filters"', home)
        self.assertIn('name="day" value="2025-11-18"', home)
        self.assertIn('name="days" value="5"', home)
        # La freccia degli eventi cambia solo il giorno; quella dei topic sposta solo il periodo.
        self.assertIn(f'href="/?day={previous}&amp;end={DAY}&amp;days=5#day"', home)
        self.assertIn(f'href="/?day={DAY}&amp;end={previous}&amp;days=5#period"', home)
        self.assertIn(f'href="/?day={DAY}&amp;end={DAY}&amp;days=14#period"', home)
        self.assertEqual(period(client.get(f"/?day={previous}&end={DAY}&days=5").get_data(as_text=True)),
                         "Nov 14 – Nov 18, 2025")
        self.assertEqual(period(client.get(f"/?day={DAY}&end={previous}&days=5").get_data(as_text=True)),
                         "Nov 13 – Nov 17, 2025")
        # I link delle altre pagine portano start/end e si leggono così come sono.
        linked = client.get(f"/?day={DAY}&start={DAY - timedelta(days=2)}&end={previous}").get_data(as_text=True)
        self.assertEqual(period(linked), "Nov 16 – Nov 17, 2025")
        self.assertEqual(client.get(f"/?day={DAY}&days=0").status_code, 400)

    def test_dashboard_filters_possessive_duplicates_from_stored_tags(self):
        self.stage([payload("1", "Harbor trial")])
        self.worker.process()
        self.archive.migrate_group_labels()
        tags = ["Huw Edwards", "Huw Edwards'", "Mauricio Pochettino’s", "Mauricio Pochettino"]
        with self.archive.transaction(write=True) as connection:
            connection.execute("UPDATE topics SET label_tags = ?", (json.dumps(tags),))
            event = connection.execute("SELECT id, topic_id FROM events").fetchone()
        client = create_app(self.archive).test_client()
        query = f"?day={DAY}&start={DAY}&end={DAY}"
        # La pagina evento non ripete i tag del topic: basta il collegamento al topic.
        for path in ("/", f"/topics/{event['topic_id']}"):
            with self.subTest(path=path):
                page = client.get(path + query).get_data(as_text=True)
                self.assertIn("Huw Edwards · Mauricio Pochettino", page)
                self.assertNotIn("Huw Edwards&#39;", page)
                self.assertNotIn("Mauricio Pochettino’s", page)

    def test_category_ingest_keeps_both_categories_for_a_deduplicated_variant(self):
        first = dict(payload("first", "Port authority opens freight trial"), description=DETAILED_DESCRIPTION)
        variant = dict(first, id="regional", url="https://one.example/region/article")
        source = GNews("fixture-key", Sampling(categories=("general", "world")))
        with patch("observatory.sources.urlopen", side_effect=[
            io.BytesIO(json.dumps({"articles": [article], "totalArticles": 1}).encode("utf-8"))
            for article in (first, variant)
        ]):
            result = source.collect(Window.for_day(DAY))

        self.assertEqual(self.archive.stage(result)[1], 1)
        with self.archive.transaction() as connection:
            rows = connection.execute(
                """
                SELECT c.category, a.canonical_url FROM article_categories c
                JOIN articles a ON a.id = c.article_id ORDER BY c.category
                """
            ).fetchall()
        self.assertEqual([tuple(row) for row in rows], [("general", first["url"]), ("world", first["url"])])

    def test_topic_tags_can_replace_the_topic_title_without_changing_event_titles(self):
        self.stage([payload("1", "Harbor trial")])
        self.worker.process()
        self.archive.migrate_group_labels()
        with self.archive.transaction(write=True) as connection:
            connection.execute("""
                UPDATE topics SET label_article_id = 1, label_title = 'Representative harbor title',
                                  label_tags = '["Harbor", "opening"]'
            """)
            event = connection.execute("SELECT id, topic_id FROM events").fetchone()
        client = create_app(self.archive, category_view=True, topic_tags_only=True).test_client()
        query = f"day={DAY}&start={DAY}&end={DAY}"

        for path in ("/", "/?topics=all&fragment=topics", f"/topics/{event['topic_id']}", f"/events/{event['id']}"):
            separator = "&" if "?" in path else "?"
            with self.subTest(path=path):
                response = client.get(path + separator + query)
                self.assertEqual(response.status_code, 200)
                page = response.get_data(as_text=True)
                self.assertIn("Harbor · opening", page)
                self.assertNotIn("Representative harbor title", page)
                if path.startswith("/topics/"):
                    self.assertIn("<h1>Harbor · opening</h1>", page)
                    self.assertNotIn("Representative article", page)
                if path.startswith("/events/"):
                    self.assertIn("<h1>Harbor trial</h1>", page)
                    self.assertIn('href="https://one.example/1"', page)

        original = create_app(self.archive).test_client()
        page = original.get(f"/topics/{event['topic_id']}?{query}").get_data(as_text=True)
        self.assertIn("Representative harbor title", page)

    def test_category_dashboard_filters_saved_articles_and_stacks_leading_events(self):
        previous = DAY - timedelta(days=1)
        old_window = Window.for_day(previous)
        self.stage([payload("old", "Research grant", published_at=old_window.start)], window=old_window)
        harbor = payload("1", "Harbor trial")
        # Harbor's first article already exists before the API returns it in two categories.
        self.stage([harbor])
        category_articles = [
            [harbor, payload("2", "Harbor trial", outlet="two"), payload("3", "Research grant")],
            [harbor, payload("4", "Harbor trial", outlet="three"), payload("5", "Harbor opening")],
            [],
        ]
        source = GNews("fixture-key", Sampling(categories=("general", "science", "technology")))
        with patch("observatory.sources.urlopen", side_effect=[
            io.BytesIO(json.dumps({"articles": items, "totalArticles": len(items)}).encode())
            for items in category_articles
        ]):
            batch = source.collect(Window.for_day(DAY))
        self.assertEqual(self.archive.stage(batch)[1], 4)
        self.assertEqual(self.archive.stage(batch)[1], 0)
        self.assertEqual(self.worker.process(), 6)
        with self.archive.transaction() as connection:
            row = connection.execute("""
                SELECT m.event_id, e.topic_id FROM memberships m JOIN events e ON e.id = m.event_id
                JOIN articles a ON a.id = m.article_id WHERE a.canonical_url = 'https://one.example/1'
            """).fetchone()
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM article_categories").fetchone()[0], 6)

        client = create_app(Archive(self.archive.path, read_only=True), category_view=True).test_client()
        query = f"?day={DAY}&start={previous}&end={DAY}"

        def chart(html):
            raw = re.search(r'<script type="application/json">(.*?)</script>', html).group(1)
            return json.loads(raw)

        science = client.get("/" + query + "&category=science").get_data(as_text=True)
        self.assertIn("Event trends", science)
        self.assertEqual(chart(science)["kind"], "bar")
        self.assertEqual(
            [(series["label"], series["points"]) for series in chart(science)["series"]],
            [("Harbor trial", [None, 2]), ("Harbor opening", [None, 1])],
        )
        self.assertIn("Harbor trial", science)
        self.assertNotIn("Research grant", science)
        self.assertEqual(science.count('class="ranking-item"'), 1)
        self.assertIn('name="category" value="science"', science)
        self.assertEqual(
            [series["points"] for series in chart(client.get("/" + query).get_data(as_text=True))["series"]],
            [[0, 3], [1, 1], [0, 1]],
        )
        technology = client.get("/" + query + "&category=technology").get_data(as_text=True)
        self.assertIn("No events match this period and filter selection.", technology)
        business = client.get("/" + query + "&category=business").get_data(as_text=True)
        self.assertIn("No saved GNews category data is available for this period.", business)
        fragment = client.get("/" + query + "&category=science&fragment=events").get_data(as_text=True)
        self.assertIn("category=science", fragment)
        event = client.get(f"/events/{row['event_id']}" + query + "&category=science").get_data(as_text=True)
        self.assertIn("https://three.example/4", event)
        self.assertNotIn("https://two.example/2", event)
        topic = client.get(f"/topics/{row['topic_id']}" + query + "&category=science").get_data(as_text=True)
        self.assertEqual(chart(topic)["series"][0]["points"], [None, 3])
        self.assertEqual(client.get("/?category=bad").status_code, 400)
        main = create_app(self.archive).test_client().get("/" + query + "&category=science").get_data(as_text=True)
        self.assertIn("Topics over time", main)
        self.assertIn("Research grant", main)
        with self.archive.transaction(write=True) as connection:
            connection.execute("""
                INSERT INTO article_categories(category, article_id)
                SELECT 'science', id FROM articles WHERE canonical_url = 'https://one.example/old'
            """)
        backfilled = chart(client.get("/" + query + "&category=science").get_data(as_text=True))
        self.assertEqual(backfilled["days"][0], {"day": previous.isoformat(), "status": "partial", "limited": True})
        self.assertIn([1, 0], [series["points"] for series in backfilled["series"]])


    def test_category_dashboard_filters_saved_articles_and_stacks_each_days_leading_events(self):
        previous = DAY - timedelta(days=1)
        old_window = Window.for_day(previous)
        older_titles = [f"Earlier story {index}" for index in range(5)]
        self.embedder.vectors = {title: vector + [0] * 5 for title, vector in self.embedder.vectors.items()}
        for index, title in enumerate(older_titles):
            self.embedder.vectors[title] = [0] * (4 + index) + [1] + [0] * (4 - index)
        self.stage([
            payload("old", "Research grant", published_at=old_window.start),
            *(payload(f"old{index}", title, published_at=old_window.start + timedelta(minutes=index + 1))
              for index, title in enumerate(older_titles)),
        ], window=old_window)
        harbor = payload("1", "Harbor trial")
        # Harbor's first article already exists before the API returns it in two categories.
        self.stage([harbor])
        category_articles = [
            [harbor, payload("2", "Harbor trial", outlet="two"), payload("3", "Research grant")],
            [harbor, payload("4", "Harbor trial", outlet="three"), payload("5", "Harbor opening")],
            [],
        ]
        source = GNews("fixture-key", Sampling(categories=("general", "science", "technology")))
        with patch("observatory.sources.urlopen", side_effect=[
            io.BytesIO(json.dumps({"articles": items, "totalArticles": len(items)}).encode())
            for items in category_articles
        ]):
            batch = source.collect(Window.for_day(DAY))
        self.assertEqual(self.archive.stage(batch)[1], 4)
        self.assertEqual(self.archive.stage(batch)[1], 0)
        self.assertEqual(self.worker.process(), 11)
        with self.archive.transaction() as connection:
            row = connection.execute("""
                SELECT m.event_id, e.topic_id, a.publisher_id FROM memberships m JOIN events e ON e.id = m.event_id
                JOIN articles a ON a.id = m.article_id WHERE a.canonical_url = 'https://one.example/1'
            """).fetchone()
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM article_categories").fetchone()[0], 6)

        client = create_app(
            Archive(self.archive.path, read_only=True), category_view=True, daily_event_trends=True,
        ).test_client()
        query = f"?day={DAY}&start={previous}&end={DAY}"

        def chart(html):
            raw = re.search(r'<script type="application/json">(.*?)</script>', html).group(1)
            return json.loads(raw)

        science = client.get(
            "/" + query + "&category=science", environ_overrides={"SCRIPT_NAME": "/categories"},
        ).get_data(as_text=True)
        self.assertIn("Event trends", science)
        science_chart = chart(science)
        self.assertEqual(science_chart["kind"], "daily-events")
        self.assertEqual(science_chart["selected_day"], DAY.isoformat())
        self.assertTrue(science_chart["days"][1]["events"][0]["url"].startswith("/categories/events/"))
        self.assertEqual(science_chart["days"][0]["events"], [])
        self.assertEqual(
            [(event["label"], event["articles"]) for event in science_chart["days"][1]["events"]],
            [("Harbor trial", 2), ("Harbor opening", 1)],
        )
        self.assertEqual(
            parse_qs(urlsplit(science_chart["days"][1]["events"][0]["url"]).query),
            {"day": [DAY.isoformat()], "start": [previous.isoformat()], "end": [DAY.isoformat()],
             "category": ["science"]},
        )
        self.assertIn("Harbor trial", science)
        self.assertNotIn("Research grant", science)
        self.assertEqual(science.count('class="ranking-item"'), 1)
        self.assertIn('name="category" value="science"', science)
        all_days = chart(client.get("/" + query).get_data(as_text=True))["days"]
        earlier, later = (day["events"] for day in all_days)
        self.assertEqual([event["label"] for event in earlier], ["Research grant", *older_titles[:4]])
        self.assertEqual(
            [(event["label"], event["articles"]) for event in later],
            [("Harbor trial", 3), ("Research grant", 1), ("Harbor opening", 1)],
        )
        self.assertEqual(earlier[0]["id"], later[1]["id"])
        self.assertEqual(parse_qs(urlsplit(earlier[0]["url"]).query)["day"], [previous.isoformat()])
        outlet_chart = chart(client.get("/" + query + f"&outlet={row['publisher_id']}").get_data(as_text=True))
        self.assertEqual(
            [(event["label"], event["articles"]) for event in outlet_chart["days"][1]["events"]],
            [("Research grant", 1), ("Harbor trial", 1), ("Harbor opening", 1)],
        )
        technology = client.get("/" + query + "&category=technology").get_data(as_text=True)
        self.assertIn("No events match this period and filter selection.", technology)
        business = client.get("/" + query + "&category=business").get_data(as_text=True)
        self.assertIn("No saved GNews category data is available for this period.", business)
        fragment = client.get("/" + query + "&category=science&fragment=events").get_data(as_text=True)
        self.assertIn("category=science", fragment)
        event = client.get(f"/events/{row['event_id']}" + query + "&category=science").get_data(as_text=True)
        self.assertIn("https://three.example/4", event)
        self.assertNotIn("https://two.example/2", event)
        topic = client.get(f"/topics/{row['topic_id']}" + query + "&category=science").get_data(as_text=True)
        self.assertEqual(chart(topic)["series"][0]["points"], [None, 3])
        self.assertEqual(client.get("/?category=bad").status_code, 400)
        main = create_app(self.archive).test_client().get("/" + query + "&category=science").get_data(as_text=True)
        self.assertIn("Topics over time", main)
        self.assertIn("Research grant", main)
        with self.archive.transaction(write=True) as connection:
            connection.execute("""
                INSERT INTO article_categories(category, article_id)
                SELECT 'science', id FROM articles WHERE canonical_url = 'https://one.example/old'
            """)
        backfilled = chart(client.get("/" + query + "&category=science").get_data(as_text=True))
        first_day = backfilled["days"][0]
        self.assertEqual((first_day["day"], first_day["status"], first_day["limited"]),
                         (previous.isoformat(), "partial", True))
        self.assertEqual([(event["label"], event["articles"]) for event in first_day["events"]],
                         [("Research grant", 1)])

if __name__ == "__main__":
    unittest.main()
