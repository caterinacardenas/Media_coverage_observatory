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


def is_technical_article(title: str, url: str) -> bool:
    normalized_title = clean_text(title).casefold().rstrip(" .…")
    return WAIT_PAGE_TITLE.fullmatch(normalized_title) is not None or is_dpg_media_privacy_gate(title, url)


def is_excluded_outlet(domain: str, url: str) -> bool:
    def is_goal(host: str) -> bool:
        host = host.lower().rstrip(".")
        return host == "goal.com" or host.endswith(".goal.com")

    if is_goal(domain):
        return True
    # Il dominio della testata fornito da GNews può differire dall'URL dell'articolo.
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return False
    return is_goal(host)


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
