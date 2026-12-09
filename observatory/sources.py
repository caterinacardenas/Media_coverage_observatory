"""Adapter di GNews. I moduli a valle conoscono solo gli articoli normalizzati."""

import json
import os
from dataclasses import dataclass, replace
from datetime import timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .models import Article, CollectionResult, ScopeResult, Window, is_excluded_outlet, is_technical_article, utc_now

CATEGORIES = (
    "general", "world", "nation", "business", "technology",
    "entertainment", "sports", "science", "health",
)
GNEWS_API = "https://gnews.io/api/v4"


class SourceError(RuntimeError):
    def __init__(self, message: str, stop_collection: bool = False):
        super().__init__(message)
        self.stop_collection = stop_collection


def bounded_int(value, name, minimum, maximum) -> int:
    try:
        result = int(value)
    except ValueError:
        raise ValueError(f"{name} must be an integer") from None
    if not minimum <= result <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return result


@dataclass(frozen=True)
class Sampling:
    language: str = "en"
    country: str = ""
    categories: tuple[str, ...] = CATEGORIES
    query: str = ""
    page_size: int = 25
    pages: int = 2

    @classmethod
    def from_env(cls, language=None, country=None):
        selection = cls(
            language=(language if language is not None else os.getenv("GNEWS_LANGUAGE", "en")).strip().lower(),
            country=(country if country is not None else os.getenv("GNEWS_COUNTRY", "")).strip().lower(),
            categories=tuple(dict.fromkeys(
                category.strip().lower()
                for category in os.getenv("GNEWS_CATEGORIES", ",".join(CATEGORIES)).split(",")
                if category.strip()
            )),
            query=os.getenv("GNEWS_QUERY", "").strip(),
            page_size=bounded_int(os.getenv("GNEWS_PAGE_SIZE", "25"), "GNEWS_PAGE_SIZE", 1, 100),
            pages=bounded_int(os.getenv("GNEWS_PAGES", "2"), "GNEWS_PAGES", 1, 1000),
        )
        for value in (selection.language, selection.country):
            if value and (len(value) != 2 or not value.isascii() or not value.isalpha()):
                raise ValueError("GNews language and country must be two-letter codes or empty")
        if not selection.query and (not selection.categories or set(selection.categories) - set(CATEGORIES)):
            raise ValueError("GNEWS_CATEGORIES must contain valid Top Headlines categories")
        if len(selection.query) > 200:
            raise ValueError("GNEWS_QUERY must contain at most 200 characters")
        if (selection.pages - 1) * selection.page_size >= 1000:
            raise ValueError("GNews pagination stops at 1,000 results per scope")
        return selection

    @property
    def endpoint(self):
        return "search" if self.query else "top-headlines"

    @property
    def scopes(self):
        return ("search",) if self.query else self.categories

    @property
    def method(self):
        return {
            "endpoint": self.endpoint,
            "language": self.language,
            "country": self.country,
            "categories": [] if self.query else self.categories,
            "query": self.query,
            "page_size": self.page_size,
            "pages": self.pages,
        }


class GNews:
    name = "GNews"

    def __init__(self, api_key: str, sampling: Sampling):
        self.api_key = api_key
        self.sampling = sampling

    def _page(self, parameters):
        request = Request(f"{GNEWS_API}/{self.sampling.endpoint}?{urlencode(parameters)}")
        # L'header non entra nell'URL e urllib non lo inoltra in caso di redirect.
        request.add_unredirected_header("X-Api-Key", self.api_key)
        try:
            with urlopen(request, timeout=15) as response:
                data = json.load(response)
        except HTTPError as error:
            codes = {
                400: "HTTP 400 (check filters and plan)",
                401: "HTTP 401 (check GNEWS_API_KEY)",
                403: "HTTP 403 (check plan, account and quota)",
                429: "HTTP 429 (request limit reached)",
            }
            message = codes.get(error.code, f"HTTP {error.code}")
            error.close()
            raise SourceError(message, error.code in {400, 401, 403, 429}) from None
        except (URLError, OSError, UnicodeError, ValueError):
            raise SourceError("GNews request failed or returned invalid JSON") from None
        if not isinstance(data, dict) or not isinstance(data.get("articles"), list):
            raise SourceError("GNews response is missing its article list")
        return data

    def collect(self, window: Window) -> CollectionResult:
        selection = self.sampling
        result = CollectionResult(self.name, selection.method, window, utc_now())
        stopped = False
        for scope in selection.scopes:
            stats = ScopeResult(scope, records_article_categories=not selection.query)
            result.scopes.append(stats)
            if stopped:
                stats.error = "Skipped after an account, filter or quota error"
                continue
            try:
                self._collect_scope(window, result, stats)
            except SourceError as error:
                stats.error = str(error)
                stopped = error.stop_collection
        return result

    def _collect_scope(self, window, result, stats):
        selection = self.sampling
        # L'API ha un limite superiore incluso. Internamente usiamo [inizio, fine)
        # per non contare due volte il confine fra finestre storiche adiacenti.
        inclusive_end = window.end - timedelta(milliseconds=1)
        parameters = {
            "from": window.start.isoformat(timespec="milliseconds"),
            "to": inclusive_end.isoformat(timespec="milliseconds"),
            "max": selection.page_size,
            "nullable": "description,content,image",
            "truncate": "content",
        }
        if selection.language:
            parameters["lang"] = selection.language
        if selection.country:
            parameters["country"] = selection.country
        if selection.query:
            parameters.update(q=selection.query, sortby="publishedAt")
        else:
            parameters["category"] = stats.scope

        seen_urls = set()
        seen_identifiers = set()
        plan_limited = False
        for page in range(1, selection.pages + 1):
            stats.requests += 1
            data = self._page(dict(parameters, page=page))
            items = data["articles"]
            stats.received += len(items)
            total = data.get("totalArticles")
            if isinstance(total, int) and total >= 0:
                stats.reported = max(total, stats.reported or 0)
            plan_limited |= bool(data.get("articlesRemovedFromResponse")) or (
                bool(data.get("information")) and window.end > result.started_at - timedelta(hours=12)
            )
            for item in items:
                try:
                    if not isinstance(item, dict):
                        raise ValueError("Invalid article")
                    article = Article.normalize(item, selection.language)
                    if not window.start <= article.published_at < window.end:
                        raise ValueError("Article outside requested window")
                    if is_excluded_outlet(article.domain, article.url) or is_technical_article(
                        article.title, article.url, article.publisher, article.domain,
                    ):
                        stats.filtered += 1
                        continue
                except (KeyError, TypeError, ValueError):
                    stats.skipped += 1
                    continue
                # L'archivio deve ricevere anche gli ID alternativi dello stesso URL.
                identifiers = (article.canonical_url, article.external_id)
                if identifiers not in seen_identifiers:
                    if not selection.query:
                        article = replace(article, category=stats.scope)
                    result.articles.append(article)
                    seen_identifiers.add(identifiers)
                seen_urls.add(article.canonical_url)

            stats.limited = (
                plan_limited
                or (stats.reported is not None and stats.received < stats.reported)
                or (stats.reported is None and len(items) == selection.page_size)
                or len(seen_urls) + stats.skipped + stats.filtered < stats.received
            )
            # Il numero dichiarato può superare i risultati effettivamente visibili.
            # Il parametro page avanza sempre del max richiesto, anche su una pagina corta.
            remaining = stats.reported > page * selection.page_size if stats.reported is not None else (
                len(items) == selection.page_size
            )
            if not items or not remaining:
                break
        if plan_limited:
            stats.error = "Plan restrictions were reported for this window"
