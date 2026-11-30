"""Corpus di fantasia e vettori controllati per provare il flusso in locale."""

from datetime import timedelta

from .models import Article, CollectionResult, ROME, ScopeResult, Window, stable_json

PUBLISHERS = (
    ("Civic Ledger", "civic-ledger"),
    ("Harbor Dispatch", "harbor-dispatch"),
    ("The Borough Post", "borough-post"),
    ("Northline Journal", "northline-journal"),
    ("Station Daily", "station-daily"),
    ("The Regional Wire", "regional-wire"),
    ("Westbank News", "westbank-news"),
    ("Capital Review", "capital-review"),
)

# Le sette colonne sono i giorni dal più vecchio a oggi. Un giorno è vuoto
# ma osservato, mentre un altro simula un buco completo di acquisizione.
STORIES = (
    (0, "Harbor tram begins trial runs",
     "Trial services begin on the Harbor tram extension, a week before its public opening.",
     (7, 0, 0, 5, 0, 0, 0)),
    (0, "Harbor tram extension opens to passengers",
     "The new Harbor tram stops open to passengers and connect the quay to the central station.",
     (0, 0, 0, 0, 5, 7, 12)),
    (0, "Council adds evening service on the Harbor tram",
     "The council extends the Harbor tram timetable with a separate vote on evening frequencies.",
     (0, 0, 0, 0, 0, 0, 7)),
    (1, "Flood barrier work starts along the Westbank",
     "Construction crews begin work on new flood defenses along the Westbank riverfront.",
     (4, 0, 0, 9, 6, 3, 0)),
    (1, "Westbank issues new riverfront closure dates",
     "A revised construction timetable sets out temporary riverfront closures near the flood barrier.",
     (0, 0, 0, 0, 0, 0, 5)),
    (2, "Regional grid approves two battery projects",
     "The grid operator approves two facilities intended to store power near major substations.",
     (3, 0, 0, 6, 2, 0, 0)),
    (2, "Battery storage site connects to the regional grid",
     "Engineers connect the first regional battery storage site to the electricity network.",
     (0, 0, 0, 0, 0, 4, 6)),
    (3, "City museum previews restored maritime collection",
     "Curators preview the restored maritime collection before the reopening of the city museum.",
     (5, 0, 0, 1, 4, 5, 4)),
    (4, "Universities launch a shared research fund",
     "Three universities open a joint fund for research projects led by early-career scientists.",
     (2, 0, 0, 2, 4, 4, 3)),
    (5, "Junior swimming finals move to Northline",
     "The athletics commission moves the junior swimming finals to the renovated Northline pool.",
     (1, 0, 0, 1, 0, 0, 2)),
    (6, "City opens applications for the spring market",
     "Organizers open applications for traders ahead of the annual spring market in Old Town.",
     (0, 0, 0, 1, 0, 2, 2)),
    (7, "Community clinics add Saturday appointments",
     "Community clinics add Saturday appointments in three districts to meet local demand.",
     (0, 0, 0, 0, 1, 1, 1)),
)
TOPIC_DIMENSIONS = 8
# I vettori sintetici danno circa 0,796 fra sviluppi della stessa storia.
DEMO_TOPIC_THRESHOLD = 0.79


class DemoEmbedder:
    cache_key = stable_json(["synthetic", "demo-v1"])

    @staticmethod
    def story_vector(index):
        vector = [0.0] * (TOPIC_DIMENSIONS + len(STORIES))
        # Due fatti dello stesso tema condividono una componente semantica.
        vector[STORIES[index][0]] = 0.89
        vector[TOPIC_DIMENSIONS + index] = 0.45
        return vector

    def embed(self, texts):
        index_by_description = {story[2]: index for index, story in enumerate(STORIES)}
        vectors = []
        for text in texts:
            _, separator, description = text.partition("\n")
            if separator:
                vectors.append(self.story_vector(index_by_description[description]))
                continue
            # I tag della demo usano lo stesso spazio sintetico dei suoi articoli.
            matching = [self.story_vector(index) for index, story in enumerate(STORIES)
                        if text.casefold() in story[1].casefold()]
            vectors.append([sum(axis) for axis in zip(*matching)] if matching else
                           [1.0] * (TOPIC_DIMENSIONS + len(STORIES)))
        return vectors


def build_demo(last_day, now):
    for offset in range(7):
        if offset == 2:
            continue
        day = last_day - timedelta(days=6 - offset)
        whole_day = Window.for_day(day)
        end = min(now, whole_day.end)
        if end <= whole_day.start:
            continue
        window = Window(whole_day.start, end)
        result = CollectionResult(
            "Demonstration corpus",
            {"endpoint": "Synthetic fixtures", "language": "en"},
            window,
            now,
        )
        for index, (_, title, description, schedule) in enumerate(STORIES):
            count = schedule[offset]
            for item in range(count):
                name, domain = PUBLISHERS[(index + item) % len(PUBLISHERS)]
                published = window.start + (window.end - window.start) * ((item + 1) / (count + 2))
                uid = f"{day.isoformat()}-{index}-{item}"
                edition = " | What to know" if item >= len(PUBLISHERS) else ""
                result.articles.append(Article.normalize({
                    "id": uid,
                    "url": f"https://{domain}.example.com/articles/{uid}",
                    "title": title + edition,
                    "description": description,
                    "publishedAt": published.astimezone(ROME).isoformat(),
                    "source": {"name": name, "url": f"https://{domain}.example.com"},
                }, "en"))
        result.scopes.append(ScopeResult("fixture", received=len(result.articles), reported=len(result.articles)))
        yield result
