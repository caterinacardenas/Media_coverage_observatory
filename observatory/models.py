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
# Sport: pagine di servizio (risultati, tabellini, streaming, scommesse) e dirette
# che raccontano un'intera giornata di più partite. Le dirette di una sola partita restano.
SPORT_LEAGUE = (
    r"(?:premier league|championship|champions league|europa league|conference league|la liga|serie a"
    r"|bundesliga|ligue 1|scottish premiership|wsl|efl|a-league|nfl|nba|nhl|mlb)"
)
SPORT_ROUNDUP_TITLE = re.compile(
    rf"\b{SPORT_LEAGUE} live\b.*\b(?:from across|other games?|all the action|every game)\b"
    r"|^follow \w+'s .*\bgames live$|\bmatchday live$"
    rf"|^{SPORT_LEAGUE} predictions\b"
)
# Una diretta che elenca più partite ("Newcastle vs Brighton, Sunderland vs Tottenham…",
# "… and more"); non basta ripetere la stessa partita ("India vs New Zealand… IND vs NZ").
MATCH_LIST = re.compile(
    r"\w \bv(?:s\.?)? [\w .'-]+?(?:,| &| before| and) [\w .'-]+? \bv(?:s\.?)? \w|\bv(?:s\.?)? [\w .'-]+ and more\b"
)
SPORT_SERVICE_TITLE = re.compile(
    r"\bbetting tips\b|\bprediction,? (?:betting tips|odds|picks)\b|\bodds,? (?:expert )?(?:\w+ )?picks\b"
    r"|\btips and (?:super 6 )?predictions\b"
    r"|^how to watch\b.*(?:\bvs?\b|\bstream|\btv\b|\bchannel\b|kick-?off|start time|\blive\b|\d{4}$)"
    r"|^where to watch\b|\btv channel,? (?:and )?(?:live )?stream"
    r"|live score and stats$|box score & stats$|^ball by ball commentary\b|^playing xi - "
)
# Pagine sportive dal vivo, anche di una sola partita: lo dice la sezione dell'URL o il sito.
# Il solo titolo non basta ("Cop31 live: … final day", "Israel Election Live Updates").
# "live" come verbo o in "live TV" non conta: serve il segno della diretta ("LIVE", "live updates", "– live").
LIVE_TITLE = re.compile(
    r"^live\b|\blive$|\blive ?[:|]|[-–:|] live\b|\blive (?:updates?|blog|scores?|scorecard|text|commentary|reaction"
    r"|discussion|results|grades|coverage|streams?|streaming|now|audio commentary)\b|\bwatch live\b|as it happened|clockwatch"
    r"|minute-by-minute|play-by-play|^(?:f1|formula (?:one|1)|motogp) live\b"
)
LIVE_MARK = re.compile(r"\bLIVE\b")
SPORT_PATH = re.compile(
    r"/(?:sports?|football|soccer|nfl|nba|nhl|mlb|ncaa[a-z]*|college-(?:football|basketball)|cricket|rugby(?:-union|-league)?"
    r"|formula-?1|f1(?:-autosport)?|motogp|motorsport|tennis|golf|boxing|ufc|mma|wwe|wrestling|afl|nrl|cycling|athletics"
    r"|snooker|darts|hockey|basketball|baseball|live-scores?|gameday)(?:/|-|$)"
)
SPORT_HOSTS = (
    "skysports.com", "espn.com", "espn.co.uk", "espn.com.au", "espn.ph", "cbssports.com", "si.com", "theathletic.com",
    "talksport.com", "cricbuzz.com", "cricinfo.com", "espncricinfo.com", "crictracker.com", "foxsports.com",
    "nbcsports.com", "vavel.com", "sportingnews.com", "autosport.com", "formula1.com", "motorsport.com", "crash.net",
    "racingnews365.com", "the-race.com", "nfl.com", "nba.com", "mlb.com", "nhl.com", "bleacherreport.com", "90min.com",
    "football.london", "planetfootball.com", "rugbypass.com", "3downnation.com", "barcablaugranes.com", "fourfourtwo.com",
)
# Informazioni sui biglietti, non notizie sui biglietti ("ticket touts", lotterie, "NPP ticket").
TICKET_INFO_TITLE = re.compile(
    r"^get your tickets\b|\btickets? (?:for [^:]+ )?(?:are |go |goes )?on (?:general sale|sale now)\b|^ticket allocation\b"
    r"|where to buy tickets|how to (?:get|buy) [^:]*\btickets\b|\bticket information\b|: tickets for\b"
    r"|\btickets (?:&|and) parking\b|\bopening night tickets$"
)
# Schede prepartita e fantacalcio: formazioni, "team news", rapporti sugli infortuni.
SPORT_PREVIEW_TITLE = re.compile(
    r"predicted (?:line-?ups?|xi)\b|confirmed line-?ups?\b|\bxi vs\.? |(?:preview|prediction)[,:&]? [^|]*\bteam news\b"
    r"|\bteam news[,:&]? (?:[^|]*\b)?(?:prediction|line-?ups?|odds|how to watch|stats)\b|team injury news"
    r"|injury report: \d{4} week|\binjury report$|\b(?:fpl|fantasy football)\b.*\b(?:tips|picks|rankings|captain)"
)
SPORT_SERVICE_PATHS = {
    "cbssports.com": re.compile(r"/[^/]+/gametracker/"),
    "cricbuzz.com": re.compile(r"/(?:live-cricket-scores?|live-cricket-scorecard|player-match-performance|cricket-match-facts|cricket-match-highlights)/"),
    "cricinfo.com": re.compile(r"/(?:full-scorecard|match-playing-xi|ball-by-ball-commentary|live-cricket-score)/?$"),
    "espncricinfo.com": re.compile(r"/(?:full-scorecard|match-playing-xi|ball-by-ball-commentary|live-cricket-score)/?$"),
    "flashscore.com": re.compile(r"/match/"),
    "livescore.com": re.compile(r"/en/(?:football|cricket|tennis|basketball|hockey)/"),
    "sportinglife.com": re.compile(r"/racing/(?:results|racecards|fast-results)/"),
    "sportsgambler.com": re.compile(r"/betting-tips/"),
}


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
    if SPORT_ROUNDUP_TITLE.search(normalized_title) or (
        re.search(r"\blive\b", normalized_title) and MATCH_LIST.search(normalized_title)
    ):
        return "sport_roundup"
    if SPORT_SERVICE_TITLE.search(normalized_title):
        return "sport_service"
    site = next((name for name in SPORT_SERVICE_PATHS if host == name or host.endswith("." + name)), None)
    if site and SPORT_SERVICE_PATHS[site].search(parsed.path):
        return "sport_service"
    if SPORT_PREVIEW_TITLE.search(normalized_title):
        return "sport_service"
    if TICKET_INFO_TITLE.search(normalized_title):
        return "ticket_info"
    if (LIVE_TITLE.search(normalized_title) or LIVE_MARK.search(title)) and _is_sport_page(host, domain, parsed.path):
        return "sport_live"
    return None


def _is_sport_page(host: str, domain: str, path: str) -> bool:
    hosts = {host, clean_text(domain).casefold().removeprefix("www.")}
    if any(h.startswith(("sport.", "sports.")) or h == name or h.endswith("." + name) for h in hosts for name in SPORT_HOSTS):
        return True
    return SPORT_PATH.search(path.casefold()) is not None


def is_technical_article(title: str, url: str, publisher: str = "", domain: str = "") -> bool:
    return non_news_reason(title, url, publisher, domain) is not None


# Testate escluse con i sottodomini. chosun.com e mk.co.kr: GNews taglia i titoli
# al trattino dei nomi coreani ("Lee Byung-hun" → "hun …") in più di metà degli articoli.
# flohockey.tv è una piattaforma di streaming: pubblica solo pagine "How to Watch" e repliche.
EXCLUDED_OUTLETS = ("goal.com", "chosun.com", "mk.co.kr", "flohockey.tv")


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
