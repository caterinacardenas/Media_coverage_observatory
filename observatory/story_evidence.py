"""Extract action-bound English story identifiers from observed article text."""

from dataclasses import dataclass
from datetime import date
import re

from .labels import clean_title

BOILERPLATE = re.compile(
    r"\b(?:where|how) to (?:watch|stream|follow)\b|\blive (?:stream(?:ing)?|telecast)\b"
    r"|\b(?:tv channel|kick[- ]off time|predicted lineups?)\b", re.I,
)
GUIDE_ONLY = re.compile(r"\b(?:where|how) to (?:watch|stream|follow)\b", re.I)
BUDGET = re.compile(
    r"\b(?:budget|appropriations?)\b", re.I,
)
BUDGET_ACTION = re.compile(
    r"\b(?:allocat\w*|approv\w*|fund\w*|present\w*|debate\w*|pass\w*|vote\w*|"
    r"propos\w*|tabl\w*|earmark\w*|unveil\w*|cut\w*|rais\w*|increas\w*|reduc\w*|"
    r"reject\w*|adopt\w*|deliberat\w*|submit\w*|announc\w*|spend\w*|"
    r"bill|statement|estimates|hearing|allocation)\b", re.I,
)
# Alias classes require an explicit jurisdiction. A ministry or parliament alone is ambiguous.
JURISDICTIONS = {
    "Ghana": ("Ghanaian",), "Kenya": ("Kenyan",), "Nigeria": ("Nigerian",),
    "South Africa": ("South African",), "India": ("Indian",), "Pakistan": ("Pakistani",),
    "Bangladesh": ("Bangladeshi",), "Brazil": ("Brazilian",), "France": ("French",),
    "Germany": ("German",), "Italy": ("Italian",), "Canada": ("Canadian",),
    "Australia": ("Australian",), "United Kingdom": ("UK", "British"),
    "United States": ("U.S.", "US"), "New York City": ("NYC", "New York"),
    "California": (), "Ontario": (), "Scotland": ("Scottish",), "Wales": ("Welsh",),
    "Ethiopia": ("Ethiopian",), "Zimbabwe": ("Zimbabwean",), "Zambia": ("Zambian",),
    "Uganda": ("Ugandan",), "Tanzania": ("Tanzanian",), "Malawi": ("Malawian",),
    "Nepal": ("Nepali",), "Japan": ("Japanese",), "China": ("Chinese",),
}
JURISDICTION_NAMES = {
    alias.casefold(): name for name, aliases in JURISDICTIONS.items() for alias in (name, *aliases)
}
JURISDICTION = re.compile(
    r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(JURISDICTION_NAMES, key=len, reverse=True))) + r")(?!\w)",
    re.I,
)
YEAR = re.compile(r"\b(20\d{2})(?:\s*[-–/]\s*(20\d{2}|\d{2}))?\b")
COURT = re.compile(
    r"\b(?:U\.?S\.? Supreme Court|(?:[A-Z][\w'-]+ )(?:(?:[A-Z][\w'-]+|of|for|the) ){0,5}"
    r"(?:Supreme Court|High Court|District Court|Court of Appeals|Court of Appeal))\b"
)
DOCKET = re.compile(
    r"\b(?:case|docket|appeal|suit)\s+(?:no\.?\s*|number\s*|#\s*)?"
    r"([\w]+(?:[-/:][\w]+){1,5})\b", re.I,
)
LEGAL_ACTION = re.compile(
    r"\b(?:appeal\w*|challeng\w*|rul\w*|block\w*|upheld|uphold\w*|struck down|"
    r"overturn\w*|dismiss\w*|enjoin\w*|invalidat\w*|order\w*|hear\w*|file\w*)\b", re.I,
)
FOLLOW_UP = re.compile(
    r"\b(?:appeal(?:s|ed|ing)?|seeks? (?:review|to overturn)|challeng(?:es|ed|ing))\b", re.I,
)
RULING = re.compile(
    r"\b(?:struck down|blocked|upheld|overturned|invalidated|dismissed|enjoined|ruled)\b", re.I,
)
RULING_REFERENCE = re.compile(r"\b(?:ruling|judgment|decision|order)\b", re.I)
MEASURE = re.compile(
    r'\b(?:[A-Z][\w’-]+\s+){1,6}(?:Act|Ordinance|Directive|Regulation|Bill|Amendment)\b'
    r'|\b(?:Bill|Measure|Proposition)\s+[A-Z]*[- ]?\d+[A-Z]?\b'
)
TOLL = re.compile(r"\b(?:congestion (?:pricing|charge|toll)|downtown toll)\b", re.I)
COMPETITION = re.compile(
    r"\b(?:UEFA (?:Champions|Europa|Conference) League|Champions League|Europa League|"
    r"Premier League|FA Cup|La Liga|Bundesliga|Serie A|Ligue 1|EFL Cup|"
    r"FIFA World Cup|World Cup|Africa Cup of Nations|AFCON|Copa Libertadores|"
    r"Major League Soccer|MLS|Indian Super League|Saudi Pro League)\b", re.I,
)
TEAM = r"[A-Z][\w.’'-]*(?: (?:[A-Z0-9][\w.’'-]*|de|of|the)){0,4}"
FIXTURE = re.compile(
    rf"(?:^|[:;,]\s+|\b(?:as|when) )({TEAM})\s+"
    rf"(?i:vs\.?|v\.?|beat|beats|defeat(?:s|ed)?|face(?:s|d)?|draws? with)\s+({TEAM})(?!\w)"
)
ROUND = re.compile(
    r"\b(?:(?:matchday|round|week)\s+(\d{1,2})|(quarter[- ]?final|semi[- ]?final|round of 16|final))\b",
    re.I,
)
MATCH_ACTION = re.compile(
    r"\b(?:beat\w*|defeat\w*|defeats?|won|wins?|lost|loses?|draw\w*|"
    r"postpon\w*|reschedul\w*|confirm\w*|cancel\w*|face\w*|"
    r"result|play\w*|fixture|kick(?:s|ed) off)\b", re.I,
)
MONTHS = "January February March April May June July August September October November December".split()
MONTH_NUM = {form.casefold(): index for index, name in enumerate(MONTHS, 1) for form in (name, name[:3])}
MONTH = "|".join(sorted(MONTH_NUM, key=len, reverse=True))
DATE = re.compile(
    rf"\b(?:(20\d{{2}})-(\d{{2}})-(\d{{2}})|({MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?"
    rf"(?:,?\s+(20\d{{2}}))?|(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTH})\.?"
    rf"(?:\s+(20\d{{2}}))?)\b", re.I,
)
COP = re.compile(r"\bCOP[- ]?(\d{1,3})\b", re.I)
CLIMATE = re.compile(r"\b(?:climate|UNFCCC|emissions|decarbonization)\b", re.I)
NAMED_EDITION = (
    re.compile(r"\b(20\d{2})\s+((?:[A-Z][\w’-]*\s+){1,6}Grand Prix)\b"),
    re.compile(r"\b((?:[A-Z][\w’-]*\s+){1,6}Grand Prix)\s+(20\d{2})\b"),
    re.compile(r"\b(\d{1,3}(?:st|nd|rd|th))\s+((?:[A-Z][\w’-]*\s+){1,6}"
               r"(?:Awards|Festival|Summit|Championship|Conference))\b"),
)
EDITION_ACTION = re.compile(
    r"\b(?:negotiat\w*|talks|host\w*|open\w*|clos\w*|hold\w*|postpon\w*|"
    r"award\w*|win\w*|won|announc\w*|agreement|deal|agree\w*|"
    r"finish\w*|qualif\w*|race\w*|vote\w*|cancel\w*|nomina\w*)\b", re.I,
)
BACKGROUND = re.compile(r"\b(?:after|following|despite|amid|against the backdrop of)\b", re.I)
LEAD_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z][a-z]+\s)")
COMPETITION_NAMES = {
    "uefa champions league": "Champions League", "uefa europa league": "Europa League",
    "uefa conference league": "Conference League", "afcon": "Africa Cup of Nations",
    "mls": "Major League Soccer", "fifa world cup": "World Cup",
}


@dataclass(frozen=True)
class Evidence:
    kind: str
    scope: tuple
    value: tuple
    subject: str
    article_id: int
    field: str
    text: str
    role: str = ""

    @property
    def key(self):
        return self.kind, self.scope, self.value


def dates_in(text, published):
    for match in DATE.finditer(text):
        y, m, d, month, day, year, day_first, month_second, year_second = match.groups()
        if y:
            parts = (int(y), int(m), int(d))
        else:
            year = year or year_second
            parts = (int(year) if year else published.year, MONTH_NUM[(month or month_second).casefold()],
                     int(day or day_first))
        try:
            value = date(*parts)
            if not (y or year) and (value - published).days > 180:
                value = value.replace(year=value.year - 1)
            elif not (y or year) and (published - value).days > 180:
                value = value.replace(year=value.year + 1)
        except ValueError:
            continue
        yield match, value


def date_label(value):
    day = date.fromisoformat(value)
    return f"{MONTHS[day.month - 1]} {day.day}, {day.year}"


def _year(match):
    start, end = match.groups()
    if not end:
        return start
    return f"{start}–{end if len(end) == 4 else start[:2] + end}"


def _budget(text, jurisdiction, make):
    # A year near the word budget identifies its fiscal scope. A date elsewhere
    # in the sentence can be the vote or publication date.
    anchor = BUDGET.search(text)
    if not (anchor and jurisdiction and BUDGET_ACTION.search(text)):
        return
    years = [
        match for match in YEAR.finditer(text)
        if any(match.start() >= budget.end() and re.fullmatch(r"[\s(:]*(?:for\s+)?", text[budget.end():match.start()], re.I)
               or match.end() <= budget.start() and re.fullmatch(r"[\s-]*(?:fiscal\s+)?", text[match.end():budget.start()], re.I)
               for budget in BUDGET.finditer(text))
    ]
    for match in years:
        year = _year(match)
        yield make("budget", (jurisdiction.casefold(),), (year,), f"{jurisdiction}’s {year} budget")


def _legal(text, jurisdiction, published, make):
    if not LEGAL_ACTION.search(text):
        return
    court = COURT.search(text)
    if court:
        venue = re.sub(r"^U\.?S\.?", "US", court[0].removeprefix("The ")).strip()
        for docket in DOCKET.finditer(text):
            value = docket[1].casefold()
            if any(character.isdigit() for character in value):
                yield make("docket", (venue.casefold(),), (value,), f"{venue} case {docket[1]}")
    role = "follow_up" if FOLLOW_UP.search(text) and RULING_REFERENCE.search(text) else "ruling"
    action = RULING_REFERENCE.search(text) if role == "follow_up" else RULING.search(text)
    measure = MEASURE.search(text)
    if not action:
        return
    if jurisdiction and TOLL.search(text):
        subject = f"{jurisdiction} congestion pricing"
    elif measure and (jurisdiction or not re.match(r"^(?:Bill|Measure|Proposition)\s+\d", measure[0])):
        subject = f"{jurisdiction} {measure[0]}" if jurisdiction and jurisdiction not in measure[0] else measure[0]
    else:
        return
    for match, value in dates_in(text, published):
        # The date must modify the ruling, as in "Nov. 3 ruling" or
        # "blocked the measure on Nov. 3". Appeal filing dates are separate.
        before = text[match.end():action.start()] if match.end() <= action.start() else None
        after = text[action.end():match.start()] if match.start() >= action.end() else None
        dated_reference = before is not None and re.fullmatch(r"[\s-]*(?:court\s+)?", before, re.I)
        dated_ruling = after is not None and re.fullmatch(r"\s*(?:from|of|dated|on)\s+", after, re.I)
        if role == "ruling" and after is not None:
            dated_ruling = re.fullmatch(r"[^;.!?]{0,80}\bon\s+", after, re.I)
        if dated_reference or dated_ruling:
            yield make("ruling", (subject.casefold(),), (value.isoformat(),),
                       f"{subject} ruling of {date_label(value.isoformat())}", role)


def _fixture(text, published, make):
    competition = COMPETITION.search(text)
    if not (competition and MATCH_ACTION.search(text)):
        return
    match = FIXTURE.search(text)
    if not match:
        return
    left, right = match.groups()
    # The right team can be followed by a capitalized competition or month.
    right = re.split(rf"\s+(?i:{MONTH})\b", right, maxsplit=1)[0].strip()
    if left.casefold() == right.casefold():
        return
    league = COMPETITION_NAMES.get(competition[0].casefold(), competition[0])
    scope = (league.casefold(), *sorted((left.casefold(), right.casefold())))
    subject = f"{left}–{right}, {league}"
    for _, value in dates_in(text, published):
        yield make("fixture_date", scope, (value.isoformat(),), f"{subject} ({date_label(value.isoformat())})")
    if round_match := ROUND.search(text):
        number, name = round_match.groups()
        if not number and not YEAR.search(text):
            return  # "final" by itself can refer to different editions.
        round_label = f"round {int(number)}" if number else name.lower().replace(" ", "-")
        year = published.year - int(published.month < 7)
        if season := re.search(r"\b(?:season\s+)?(20\d{2})[-–/](?:20)?\d{2}\b", text):
            year = int(season[1])
        yield make("fixture_round", scope, (str(year), round_label), f"{subject} ({round_label}, {year}–{year + 1})")


def _edition(text, make):
    if not EDITION_ACTION.search(text):
        return
    if (cop := COP.search(text)) and CLIMATE.search(text):
        edition = str(int(cop[1]))
        yield make("edition", ("un climate conference",), (edition,), f"COP{edition} climate conference")
    for index, pattern in enumerate(NAMED_EDITION):
        if match := pattern.search(text):
            qualifier, name = match.groups() if index != 1 else match.groups()[::-1]
            yield make("edition", (name.casefold(),), (qualifier.lower(),), f"{qualifier} {name}")


def extract_evidence(article):
    if article.language.lower().split("-", 1)[0] != "en":
        return ()
    published = date.fromisoformat(article.publication_day)
    result = []
    for field in ("title", "description"):
        raw = getattr(article, field)
        if not raw:
            continue
        if field == "title":
            raw = clean_title(raw, frozenset())
        else:
            raw = LEAD_END.split(raw, maxsplit=1)[0][:420]
        for clause in re.split(r"\s+[|–—]\s+|;\s*", raw):
            if guide := GUIDE_ONLY.search(clause):
                clause = clause[:guide.start()].rstrip(" ,:-")
            text = BOILERPLATE.sub("", clause).strip()
            if not text:
                continue
            primary = BACKGROUND.split(text, maxsplit=1)[0].strip(" ,")
            result.extend(_extract_clause(article.id, field, primary, published, background=text))
    return tuple(result)


def _jurisdiction(text):
    places = {
        JURISDICTION_NAMES[match[0].casefold()] for match in JURISDICTION.finditer(text)
        if match[0].casefold() != "us" or match[0] == "US"
    }
    return next(iter(places)) if len(places) == 1 else None


def _extract_clause(article_id, field, primary, published, *, background):
    def make(kind, scope, value, subject, role=""):
        return Evidence(kind, scope, value, subject, article_id, field, primary, role)

    yield from _budget(primary, _jurisdiction(primary), make)
    yield from _fixture(primary, published, make)
    yield from _edition(primary, make)
    # A primary legal action can itself refer back to a dated ruling.
    if LEGAL_ACTION.search(primary):
        def legal_fact(kind, scope, value, subject, role=""):
            return Evidence(kind, scope, value, subject, article_id, field, background, role)

        yield from _legal(background, _jurisdiction(background), published, legal_fact)


def conflicts(left, right):
    """Report differences in identifiers that describe the same scope."""
    return (
        left.kind == right.kind and left.scope == right.scope and left.value != right.value
    )


def links(left, right):
    if left.key != right.key:
        return False
    return left.kind != "ruling" or left.role == "follow_up"
