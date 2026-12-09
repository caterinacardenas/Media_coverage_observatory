"""Tipi condivisi tra acquisizione, archivio e viste."""

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

UTC = timezone.utc
ROME = ZoneInfo("Europe/Rome")
TRACKING_PARAMETERS = {"fbclid", "gclid", "dclid", "mc_cid", "mc_eid", "msclkid"}
DPG_PRIVACY_HOSTS = {"myprivacy.dpgmedia.be", "myprivacy.dpgmedia.nl"}
WAIT_PAGE_TITLE = re.compile(
    r"checking your browser|challenge validation|(?:just a moment|one moment)(?:,? please)?"
)
# Pagine di accesso, verifica o blocco: il titolo intero coincide con la formula.
ACCESS_PAGE_TITLE = re.compile(
    r"captcha|bot verification|browser verification|verifying device|notice of privacy|crowdsec challenge|page expired|your privacy choices"
    r"|transparent edge (?:services )?captcha|.+ is not available in your region"
)
# Titoli di pagine generiche del sito, ripetuti identici per articoli diversi.
GENERIC_PAGE_TITLE = re.compile(
    r"digital newspaper & magazine subscriptions|anime news, top stories & in|global fandom platform"
    r"|techreviewafrica - news details|physical review(?: [a-z]+)?"
)
# Il nome del gioco da solo non basta ("DNA strands hint at…"): servono anche
# la parola dei suggerimenti e un segno della rubrica quotidiana.
PUZZLE_TITLE = re.compile(
    r"(?=.*\b(?:wordle|quordle|octordle|strands|connections|hurdle|crossword|sudoku|spelling bee)\b)"
    r"(?=.*\b(?:hints?|answers?|clues?)\b)"
    r"(?=.*(?:\btoday|\bnyt\b|#\d+|\bgame\b|\bpuzzle\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d))"
    r"|crossword clue$"
)
HOROSCOPE_TITLE = re.compile(r"\bhoroscopes?\b|\bzodiac signs?\b")
FILM_LISTING_PATH = re.compile(r"/en/(?:movies|series)/\d+/(?:shots|posters|credits)/?")


def utc_now() -> datetime:
    return datetime.now(UTC)


def utc_text(value: datetime) -> str:
    # SQLite confronta gli ISO in ordine cronologico se hanno stesso fuso e precisione.
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def parse_timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Invalid timestamp")
    result = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if result.tzinfo is None:
        raise ValueError("Publication time has no time zone")
    return result.astimezone(UTC)


def day_start(day: date) -> datetime:
    # Calcolare entrambe le mezzanotti separatamente gestisce le giornate da 23 o 25 ore.
    return datetime.combine(day, time.min, ROME).astimezone(UTC)


def days_between(first: date, last: date):
    for offset in range((last - first).days + 1):
        yield first + timedelta(days=offset)


def clean_text(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def public_url(value: str) -> tuple[str, str]:
    if not isinstance(value, str) or not value or any(
        character.isspace() or ord(character) < 32 or character == "\\" for character in value
    ):
        raise ValueError("Invalid article URL")
    url = urlsplit(value)
    if url.scheme not in {"https", "http"} or not url.hostname or url.username is not None:
        raise ValueError("Article URL must use HTTP or HTTPS and have a public host")
    host = url.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    port = url.port
    if port and port != {"http": 80, "https": 443}[url.scheme]:
        host = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    elif ":" in host:
        host = f"[{host}]"

    # Il link mostrato resta quello originale. Per l'identità ignoriamo tracking
    # e frammenti; i parametri di contenuto e il percorso restano significativi.
    parameters = [
        (name, value)
        for name, value in parse_qsl(url.query, keep_blank_values=True)
        if not name.lower().startswith("utm_") and name.lower() not in TRACKING_PARAMETERS
    ]
    canonical = urlunsplit((url.scheme, host, url.path or "/", urlencode(parameters), ""))
    return canonical, url.hostname.lower().rstrip(".").removeprefix("www.")


def is_dpg_media_privacy_gate(title: str, url: str) -> bool:
    """Riconosce la pagina tecnica di consenso senza filtrare le testate DPG."""
    if clean_text(title).casefold() != "dpg media privacy gate":
        return False
    try:
        parsed = urlsplit(url)
    except (TypeError, ValueError):
        return False
    # Titolo, host e percorso devono coincidere: il solo dominio della testata
    # eliminerebbe anche gli articoli legittimi dietro allo stesso privacy gate.
    host = (parsed.hostname or "").lower().rstrip(".")
    return host in DPG_PRIVACY_HOSTS and parsed.path.rstrip("/") == "/consent"


def _site_name(value: str) -> str:
    """Riduce nome o dominio della testata a lettere e cifre, senza articolo iniziale."""
    value = re.sub(r"\([^)]*\)", " ", clean_text(value).casefold())
    value = re.sub(r"\.(?:com|net|org|info|co|news)(?:\.[a-z]{2})?$|\.[a-z]{2}$", "", value)
    value = re.sub(r"[\W_]+", "", value)
    return value.removeprefix("the")


def non_news_reason(title: str, url: str, publisher: str = "", domain: str = "") -> str | None:
    """Motivo per cui una pagina non è una notizia, oppure None.

    Le regole sono strette di proposito: la pagina scartata non entra
    nell'archivio, quindi un falso positivo è una notizia persa.
    """
    normalized_title = clean_text(title).casefold().rstrip(" .…")
    if WAIT_PAGE_TITLE.fullmatch(normalized_title) or ACCESS_PAGE_TITLE.fullmatch(normalized_title):
        return "access_page"
    if is_dpg_media_privacy_gate(title, url):
        return "access_page"
    if GENERIC_PAGE_TITLE.fullmatch(normalized_title):
        return "generic_page"
    site = _site_name(normalized_title)
    if len(site) >= 4 and site in {_site_name(publisher), _site_name(domain)}:
        return "generic_page"
    if PUZZLE_TITLE.search(normalized_title) or HOROSCOPE_TITLE.search(normalized_title):
        return "puzzle_horoscope"
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower().rstrip(".").removeprefix("www.")
    except (TypeError, ValueError):
        return None
    if host == "kinoafisha.info" and FILM_LISTING_PATH.fullmatch(parsed.path):
        return "listing_page"
    return None


def is_technical_article(title: str, url: str, publisher: str = "", domain: str = "") -> bool:
    return non_news_reason(title, url, publisher, domain) is not None


# Testate escluse con i sottodomini. chosun.com e mk.co.kr: GNews taglia i titoli
# al trattino dei nomi coreani ("Lee Byung-hun" → "hun …") in più di metà degli articoli.
EXCLUDED_OUTLETS = ("goal.com", "chosun.com", "mk.co.kr")


def is_excluded_outlet(domain: str, url: str) -> bool:
    def is_excluded(host: str) -> bool:
        host = host.lower().rstrip(".")
        return any(host == outlet or host.endswith("." + outlet) for outlet in EXCLUDED_OUTLETS)

    if is_excluded(domain):
        return True
    # Il dominio della testata fornito da GNews può differire dall'URL dell'articolo.
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return False
    return is_excluded(host)


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime

    def __post_init__(self):
        if self.start.tzinfo is None or self.end.tzinfo is None or self.start >= self.end:
            raise ValueError("Acquisition windows must be increasing and timezone-aware")

    @classmethod
    def for_day(cls, day: date):
        return cls(day_start(day), day_start(day + timedelta(days=1)))


@dataclass(frozen=True)
class Article:
    external_id: str | None
    url: str
    canonical_url: str
    title: str
    description: str
    publisher: str
    domain: str
    language: str
    published_at: datetime
    image_url: str | None = None
    category: str | None = None

    @classmethod
    def normalize(cls, item: dict, language: str):
        source = item.get("source") or {}
        if not isinstance(source, dict):
            raise ValueError("Invalid publisher")
        title = clean_text(item.get("title"))
        if not title:
            raise ValueError("Missing article title")
        url = item["url"]
        canonical, domain = public_url(url)
        if source.get("url"):
            try:
                _, domain = public_url(source["url"])
            except ValueError:
                pass  # Il dominio dell'articolo è un ripiego per il metadato della testata.
        image = item.get("image")
        image_url = None
        if isinstance(image, str) and image.lower().startswith("https://"):
            try:
                public_url(image)
            except ValueError:
                pass
            else:
                image_url = image
        return cls(
            external_id=clean_text(item.get("id")) or None,
            url=url,
            canonical_url=canonical,
            title=title,
            description=clean_text(item.get("description")),
            publisher=clean_text(source.get("name")) or domain,
            domain=domain,
            language=(clean_text(item.get("lang")) or language or "und").lower(),
            published_at=parse_timestamp(item["publishedAt"]),
            image_url=image_url,
        )


@dataclass
class ScopeResult:
    scope: str
    requests: int = 0
    received: int = 0
    reported: int | None = None
    skipped: int = 0
    filtered: int = 0
    limited: bool = False
    error: str | None = None
    records_article_categories: bool = False


@dataclass
class CollectionResult:
    source: str
    method: dict
    window: Window
    started_at: datetime
    articles: list[Article] = field(default_factory=list)
    scopes: list[ScopeResult] = field(default_factory=list)

    @property
    def status(self) -> str:
        if all(not scope.error and not scope.skipped for scope in self.scopes):
            return "success"
        if self.articles or any(not scope.error for scope in self.scopes):
            return "partial"
        return "failed"


def stable_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
