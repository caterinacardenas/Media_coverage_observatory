-- Tutte le date con orario sono UTC. publication_day è il giorno civile a Roma.
CREATE TABLE IF NOT EXISTS archive_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS publishers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    domain TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY,
    canonical_url TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL,
    publisher_id INTEGER NOT NULL REFERENCES publishers(id),
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    language TEXT NOT NULL,
    published_at TEXT NOT NULL,
    publication_day TEXT NOT NULL,
    image_url TEXT
);
CREATE INDEX IF NOT EXISTS articles_by_day ON articles(publication_day, publisher_id);
CREATE INDEX IF NOT EXISTS articles_in_order ON articles(published_at, id);
CREATE INDEX IF NOT EXISTS articles_by_publisher ON articles(publisher_id);
CREATE INDEX IF NOT EXISTS articles_by_publisher_time ON articles(publisher_id, published_at, language);

CREATE TABLE IF NOT EXISTS article_categories (
    category TEXT NOT NULL,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    PRIMARY KEY (category, article_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS article_categories_by_article ON article_categories(article_id);

-- Lo stesso articolo può comparire in più sorgenti, anche senza un ID remoto.
CREATE TABLE IF NOT EXISTS article_origins (
    article_id INTEGER NOT NULL REFERENCES articles(id),
    dataset TEXT NOT NULL,
    external_id TEXT,
    acquired_at TEXT NOT NULL,
    PRIMARY KEY (article_id, dataset),
    UNIQUE (dataset, external_id)
);

-- Gli alias preservano gli identificatori alternativi senza creare una nuova copia.
CREATE TABLE IF NOT EXISTS article_url_aliases (
    canonical_url TEXT NOT NULL PRIMARY KEY,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS article_url_aliases_by_article ON article_url_aliases(article_id);

CREATE TABLE IF NOT EXISTS article_external_id_aliases (
    dataset TEXT NOT NULL,
    external_id TEXT NOT NULL,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    PRIMARY KEY (dataset, external_id)
);
CREATE INDEX IF NOT EXISTS article_external_id_aliases_by_article ON article_external_id_aliases(article_id);

CREATE TABLE IF NOT EXISTS acquisition_runs (
    id INTEGER PRIMARY KEY,
    dataset TEXT NOT NULL,
    method TEXT NOT NULL,
    window_start TEXT NOT NULL,
    window_end TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    processed_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('success', 'partial', 'failed')),
    scopes TEXT NOT NULL,
    received INTEGER NOT NULL,
    inserted INTEGER NOT NULL,
    limited INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_by_window ON acquisition_runs(window_end, window_start);
CREATE INDEX IF NOT EXISTS runs_pending ON acquisition_runs(id) WHERE processed_at IS NULL;

CREATE TABLE IF NOT EXISTS clustering_versions (
    id TEXT PRIMARY KEY,
    parameters TEXT NOT NULL,
    created_at TEXT NOT NULL,
    processed_through INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS embedding_models (
    id TEXT PRIMARY KEY,
    dimensions INTEGER NOT NULL CHECK (dimensions > 0)
);
CREATE TABLE IF NOT EXISTS embeddings (
    article_id INTEGER NOT NULL REFERENCES articles(id),
    model TEXT NOT NULL REFERENCES embedding_models(id),
    vector BLOB NOT NULL,
    PRIMARY KEY (article_id, model)
);

-- I gruppi rimangono consultabili dopo un ricalcolo. La dashboard usa la versione attiva.
CREATE TABLE IF NOT EXISTS topics (
    id INTEGER PRIMARY KEY,
    version TEXT NOT NULL REFERENCES clustering_versions(id),
    language TEXT NOT NULL,
    label TEXT NOT NULL,
    first_at TEXT NOT NULL,
    last_at TEXT NOT NULL,
    anchor BLOB NOT NULL,
    vector_sum BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS topics_recent ON topics(version, language, last_at, first_at);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    version TEXT NOT NULL REFERENCES clustering_versions(id),
    topic_id INTEGER NOT NULL REFERENCES topics(id),
    topic_score REAL NOT NULL,
    language TEXT NOT NULL,
    label TEXT NOT NULL,
    first_at TEXT NOT NULL,
    last_at TEXT NOT NULL,
    anchor BLOB NOT NULL,
    vector_sum BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS events_recent ON events(version, language, last_at, first_at);
CREATE INDEX IF NOT EXISTS events_by_topic ON events(topic_id);

CREATE TABLE IF NOT EXISTS memberships (
    article_id INTEGER NOT NULL REFERENCES articles(id),
    version TEXT NOT NULL REFERENCES clustering_versions(id),
    event_id INTEGER NOT NULL REFERENCES events(id),
    score REAL NOT NULL,
    PRIMARY KEY (article_id, version)
);
CREATE INDEX IF NOT EXISTS memberships_by_event ON memberships(event_id, article_id);

-- Indice sparso dei fatti e stato della revisione dei nuovi eventi.
CREATE TABLE IF NOT EXISTS story_evidence_articles (
    article_id INTEGER PRIMARY KEY REFERENCES articles(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS story_article_facts (
    article_id INTEGER NOT NULL REFERENCES story_evidence_articles(article_id) ON DELETE CASCADE,
    fact_key TEXT NOT NULL,
    role TEXT NOT NULL,
    evidence TEXT NOT NULL,
    PRIMARY KEY (article_id, fact_key, role)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS story_facts_by_key ON story_article_facts(fact_key, article_id);

CREATE TABLE IF NOT EXISTS story_topic_decisions (
    event_id INTEGER PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
    decided_at TEXT NOT NULL,
    reason TEXT NOT NULL,
    evidence TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS story_topic_reviews (
    event_id INTEGER PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS story_reviews_by_expiry ON story_topic_reviews(expires_at);
CREATE TABLE IF NOT EXISTS story_topic_watches (
    event_id INTEGER NOT NULL REFERENCES story_topic_reviews(event_id) ON DELETE CASCADE,
    prior_event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    PRIMARY KEY (event_id, prior_event_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS story_watches_by_prior ON story_topic_watches(prior_event_id);

-- Nomi propri per gli agganci evento→topic tramite ancore (OBS_TOPIC_ASSIGNMENT=anchor).
CREATE TABLE IF NOT EXISTS story_name_counts (
    word TEXT PRIMARY KEY,
    capitalized INTEGER NOT NULL,
    total INTEGER NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS story_anchor_articles (
    article_id INTEGER PRIMARY KEY REFERENCES articles(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS story_article_anchors (
    article_id INTEGER NOT NULL REFERENCES story_anchor_articles(article_id) ON DELETE CASCADE,
    anchor TEXT NOT NULL,
    PRIMARY KEY (article_id, anchor)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS story_anchors_by_name ON story_article_anchors(anchor, article_id);

-- Unione giornaliera degli eventi per la vista del giorno (OBS_EVENT_DAY_MERGE).
-- Solo lettura: memberships ed eventi non cambiano. Una riga per evento unito.
CREATE TABLE IF NOT EXISTS event_merges (
    version TEXT NOT NULL REFERENCES clustering_versions(id),
    day TEXT NOT NULL,
    event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    story_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    score REAL NOT NULL,
    PRIMARY KEY (version, day, event_id)
);
CREATE INDEX IF NOT EXISTS event_merges_by_story ON event_merges(version, story_id);
CREATE INDEX IF NOT EXISTS event_merges_by_event ON event_merges(version, event_id);

-- Fusione a giorno chiuso degli eventi uniti (OBS_EVENT_DAY_FUSION_FROM, observatory/event_fusion.py).
-- Una riga per evento assorbito, che non esiste più: nessuna chiave esterna sugli eventi.
-- Conserva articoli spostati, topic di prima e ancora per controllo e ripristino.
CREATE TABLE IF NOT EXISTS event_fusions (
    id INTEGER PRIMARY KEY,
    version TEXT NOT NULL REFERENCES clustering_versions(id),
    day TEXT NOT NULL,
    event_id INTEGER NOT NULL,
    story_id INTEGER NOT NULL,
    score REAL NOT NULL,
    topic_id INTEGER NOT NULL,
    story_topic_id INTEGER NOT NULL,
    label TEXT NOT NULL,
    first_at TEXT NOT NULL,
    last_at TEXT NOT NULL,
    topic_score REAL NOT NULL,
    anchor BLOB NOT NULL,
    article_ids TEXT NOT NULL,
    fused_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS event_fusions_by_event ON event_fusions(event_id);
CREATE INDEX IF NOT EXISTS event_fusions_by_day ON event_fusions(version, day);

-- Variante in prova (OBS_EVENT_DAY_FUSION_RETOPIC=1): evento unito nella vista del giorno ma
-- non fuso per il limite di durata, spostato nel topic dell'evento che sarebbe rimasto.
CREATE TABLE IF NOT EXISTS event_topic_moves (
    id INTEGER PRIMARY KEY,
    version TEXT NOT NULL REFERENCES clustering_versions(id),
    day TEXT NOT NULL,
    event_id INTEGER NOT NULL,
    story_id INTEGER NOT NULL,
    score REAL NOT NULL,
    topic_id INTEGER NOT NULL,
    story_topic_id INTEGER NOT NULL,
    moved_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS event_topic_moves_by_event ON event_topic_moves(event_id);

-- Evento che il matcher avrebbe unito a soglia più larga (OBS_TOPIC_ASSIGNMENT=near).
CREATE TABLE IF NOT EXISTS story_near_links (
    event_id INTEGER PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
    near_event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE
);
