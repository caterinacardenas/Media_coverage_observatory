"""Generate the final Markdown comparison and precision/recall figure."""

import json

from .embeddings import MODELS


MODEL_NAMES = {
    "snowflake-arctic-embed:33m": "Snowflake",
    "mxbai-embed-large": "Mixedbread",
    "embeddinggemma": "EmbeddingGemma",
}
FAMILY_NAMES = {
    "A": "A", "B": "B", "C-locked": "C bloccato", "D-locked": "D bloccato",
    "C-complete": "C completo", "D-complete": "D completo",
}
OPERATIVE = ("A", "B", "C-locked", "D-locked")
REFERENCE = ("C-complete", "D-complete")
SIMPLICITY = {"A": 0, "C-locked": 1, "B": 2, "D-locked": 3}


def decimal(value, digits=4):
    return f"{value:.{digits}f}".replace(".", ",")


def row(values):
    return "| " + " | ".join(str(value) for value in values) + " |"


def table(headings, rows):
    return [row(headings), row(["---"] * len(headings)), *map(row, rows)]


def label(record):
    return f"{MODEL_NAMES[record['model']]} · {FAMILY_NAMES[record['family']]}"


def event_interval(record):
    return record["events"]["ci95"]["bcubed_f05"]


def describe_parameters(settings):
    names = {"threshold": "soglia", "minimum": "similarità minima", "paraphrase": "parafrasi",
             "terms": "termini condivisi", "cross_threshold": "soglia MiniLM",
             "resolution": "risoluzione CPM", "k": "k", "movable_hours": "ore mobili"}
    return ", ".join(
        f"{names[key]} {str(settings[key]).replace('.', ',')}" for key in names if key in settings
    )


def embedding_throughputs(directory):
    counts = {model: [0, 0.0] for model in MODELS}
    for path in directory.glob("embed-*.json"):
        run = json.loads(path.read_text(encoding="utf-8"))
        for stage in run["stages"]:
            counts[run["model"]][0] += stage["texts"]
            counts[run["model"]][1] += stage["seconds"]
    return {model: (texts / seconds if seconds else 0.0)
            for model, (texts, seconds) in counts.items()}


def recommendation(records, throughputs):
    best = max(records, key=lambda record: record["events"]["bcubed"]["f05"])
    low, high = event_interval(best)
    tied = [record for record in records
            if event_interval(record)[0] <= high and event_interval(record)[1] >= low]
    selected = min(tied, key=lambda record: (
        SIMPLICITY[record["family"]], -throughputs[record["model"]],
        record["costs"]["holdout_active_cycles"]["mean_seconds"], record["costs"]["peak_replay_rss_kib"],
    ))
    return selected, best, tied


def score_and_interval(metrics):
    lower, upper = metrics["ci95"]["bcubed_f05"]
    return f"{decimal(metrics['bcubed']['f05'])} [{decimal(lower)}–{decimal(upper)}]"


def event_row(record):
    metrics, costs = record["events"], record["costs"]
    time = costs["holdout_active_cycles"]
    stability = costs["stability"]["events"]
    movements = f"{stability['moved']} / {stability['moved_pinned']}" if stability else "—"
    return (
        label(record), decimal(metrics["bcubed"]["precision"]), decimal(metrics["bcubed"]["recall"]),
        score_and_interval(metrics), decimal(metrics["ari"]),
        f"{decimal(time['mean_seconds'], 3)} / {decimal(time['max_seconds'], 3)}",
        round(costs["peak_replay_rss_kib"] / 1024), costs["cross_unique"], movements,
    )


def metric_rows(records, level):
    for record in records:
        metrics = record[level]
        pairwise, bcubed = metrics["pairwise"], metrics["bcubed"]
        yield (
            label(record),
            " / ".join(decimal(pairwise[key]) for key in ("precision", "recall", "f1")),
            " / ".join(decimal(bcubed[key]) for key in ("precision", "recall", "f1")),
            score_and_interval(metrics), decimal(metrics["ari"]), decimal(metrics["v_measure"]),
            metrics["split_gold_groups"], metrics["mixed_predicted_groups"],
            decimal(100 * metrics["singleton_share"], 2) + "%",
        )


def error_rows(errors, kind, notes):
    for index, error in enumerate(errors, 1):
        parts = error["parts"]
        article_ids = " / ".join(
            f"{part} → {', '.join(map(str, members))}" for part, members in sorted(parts.items())
        )
        default = (f"Uniti {len(parts)} eventi gold distinti." if kind == "merges"
                   else f"Un evento gold distribuito in {len(parts)} gruppi predetti.")
        yield index, error["group"], error["wrong_pairs"], article_ids, notes.get(str(index), default)


def create_report(directory, verification, notes):
    records = verification["results"]
    main = [records[model][family] for model in MODELS for family in OPERATIVE]
    reference = [records[model][family] for model in MODELS for family in REFERENCE]
    throughput = embedding_throughputs(directory)
    selected, best, tied = recommendation(main, throughput)
    leaders = [label(record) for record in main
               if record["events"]["bcubed"]["f05"] == best["events"]["bcubed"]["f05"]]
    coverage = selected["coverage"]
    events, topics = selected["events"], selected["topics"]
    event_pairs = events["annotated_pairwise"]
    topic_pairs = topics["annotated_pairwise"]
    result = [
        "# Benchmark del clustering", "",
        f"**Configurazione raccomandata per la presentazione — {label(selected)}.** "
        f"F0.5 B-cubed evento **{score_and_interval(events)}**, "
        f"precisione B-cubed **{decimal(events['bcubed']['precision'])}** e "
        f"richiamo **{decimal(events['bcubed']['recall'])}**.", "",
        f"Il punteggio puntuale migliore tra le configurazioni operative è "
        f"{score_and_interval(best['events'])}, raggiunto da {' e '.join(leaders)}. "
        f"Il confronto per sovrapposizione degli intervalli comprende {len(tied)} configurazioni. "
        "Lo spareggio privilegia, nell’ordine, A, C bloccato, B e D bloccato. A parità di "
        "variante si usano la velocità di embedding, il tempo medio per ciclo e il picco RAM. "
        "Velocità di embedding misurate in testi/s "
        + ", ".join(f"{MODEL_NAMES[model]} {decimal(throughput[model], 2)}" for model in MODELS)
        + ".", "",
        f"Per gli eventi si usano {describe_parameters(selected['parameters']['event'])}. "
        f"Per i topic si usano {describe_parameters(selected['parameters']['topic'])}. "
        f"La precisione e il richiamo pairwise sugli eventi sono "
        f"{decimal(events['pairwise']['precision'])} e {decimal(events['pairwise']['recall'])}.", "",
        "## Risultati sugli eventi", "",
        "Precisione e richiamo sono B-cubed. I tempi sono media e massimo dei cicli attivi "
        "di 30 minuti in verifica. La RAM è il picco RSS del processo di replay per configurazione. "
        "Il conteggio MiniLM indica le coppie uniche richieste nell’intero replay, inclusa la storia "
        "precedente alla verifica. Gli spostamenti indicano le transizioni degli articoli tra cicli "
        "di verifica e, dopo la barra, quelle degli articoli bloccati.", "",
    ]
    columns = ["Configurazione", "Precisione", "Richiamo", "F0.5 B-cubed [IC 95%]", "ARI",
               "s/ciclo media / max", "RAM MiB", "Coppie MiniLM", "Spostati / bloccati"]
    result.extend(table(columns, map(event_row, main)))
    result.extend(["", "### Riferimenti con raggruppamento completo", "",
                   "La colonna dei tempi include il passaggio globale nell’ultimo ciclo. "
                   "Queste righe sono riferimenti offline.", ""])
    result.extend(table(columns, map(event_row, reference)))
    result.extend(["", "## Metriche aggiuntive", ""])
    for level, title in (("events", "Eventi"), ("topics", "Topic")):
        result.extend([f"### {title}", ""])
        result.extend(table(
            ["Configurazione", "Pairwise P / R / F1", "B-cubed P / R / F1", "F0.5 [IC 95%]",
             "ARI", "V-measure", "Gold spezzati", "Gruppi misti", "Singleton"],
            metric_rows(main + reference, level),
        ))
        result.append("")
    result.extend(["## Costi del cross-encoder e stabilità dei topic", ""])
    cost_rows = []
    for record in main + reference:
        cost = record["costs"]
        stability = cost["stability"]["topics"]
        cost_rows.append((
            label(record), cost["cross_event"]["requests"], cost["cross_topic"]["requests"],
            cost["cross_unique"], cost["cross_computed"],
            f"{stability['moved']} / {stability['moved_pinned']}" if stability else "—",
        ))
    result.extend(table(
        ["Configurazione", "Richieste evento", "Richieste topic", "Coppie uniche",
         "Coppie inferite in questa prova", "Spostati topic / bloccati"], cost_rows,
    ))
    result.extend(["", "## Errori della configurazione raccomandata", "",
                   "Gli errori sugli eventi sono ordinati per numero di coppie errate. Ogni riga "
                   "riporta gli ID articolo, raggruppati per evento gold nelle unioni e per evento "
                   "predetto nelle separazioni.", ""])
    reviewed_notes = notes.get(label(selected), {})
    for kind, heading, group in (("merges", "Unioni di fatti distinti", "Evento predetto"),
                                 ("splits", "Separazioni dello stesso fatto", "Evento gold")):
        result.extend([f"### {heading}", ""])
        result.extend(table(
            ["#", group, "Coppie errate", "Eventi → ID articolo", "Nota"],
            error_rows(selected["event_errors"][kind], kind, reviewed_notes.get(kind, {})),
        ))
        result.append("")
    result.extend([
        "## Protocollo e copertura", "",
        "- **A** è il replay incrementale dell’algoritmo attuale. **B** usa MiniLM nella sola "
        "zona incerta degli eventi. In calibrazione B ha confrontato l’uso congiunto di MiniLM "
        "e termini del titolo con la sostituzione del controllo lessicale.",
        "- **C** usa Leiden CPM su grafi temporali di vicini reciproci e della stessa lingua. "
        "**D** filtra con MiniLM gli archi incerti degli eventi e dei topic. Le modalità bloccate "
        "simulano l’arrivo dei dati ogni 30 minuti e vincolano le unità più vecchie.",
        "- MiniLM è eseguito su CPU con un massimo di 512 token. Il punteggio di coppia "
        "è la media delle due sigmoidi, una per ordine dei testi.",
        "- Gold SQLite v13 sullo snapshot congelato del 19 novembre 2026. Il replay usa 8.253 articoli "
        "annotati. Calibrazione 4–17 novembre e verifica 18–19 novembre in Europe/Rome.",
        f"- In verifica entrano {coverage['holdout_articles']} articoli nel replay e {events['units']} "
        f"nelle metriche di partizione evento. Sono esclusi dal punteggio "
        f"{coverage['boundary_articles']} articoli associati a eventi a cavallo del confine temporale. "
        "Le partizioni evento usano appartenenze gold univoche.",
        f"- La metrica topic primaria usa {topics['units']} eventi gold con topic univoco. Ogni evento "
        "vota per il topic predetto più frequente tra i suoi articoli. Il risultato a livello articolo "
        f"copre {topics['article_topics']['units']} unità e include i casi annotati solo per topic.",
        f"- Le coppie annotate costituiscono un controllo aggiuntivo. In verifica sono valutabili "
        f"{event_pairs['pairs']} coppie evento e {topic_pairs['pairs']} coppie topic. Il riferimento "
        f"contiene {event_pairs['ambiguous']} coppie evento e {topic_pairs['ambiguous']} coppie topic "
        "marcate `ambiguous` nei giorni di verifica.",
        "- Intervalli percentili al 95% su 1.000 ricampionamenti per blocco di evento gold, seed 42. "
        "Ogni configurazione riusa i parametri selezionati in calibrazione. I replay incrementali "
        "usano gli articoli precedenti come storia e i punteggi provengono dai giorni di verifica.",
        "- La soglia evento selezionata è 0,88 in tutte le configurazioni, al limite superiore "
        "della griglia approvata. I risultati si riferiscono a quella griglia e ai due giorni di verifica.",
        "- Il ricampionamento può omettere gruppi gold che condividono un gruppo predetto. "
        "Per questo, in alcuni casi l’intervallo percentile per B-cubed non include il punteggio "
        "puntuale calcolato sul campione originale.",
        "- A e B valutano i topic a partire dagli eventi del replay, secondo il protocollo storico. "
        "C e D bloccati aggiornano il grafo topic quando cambia l’appartenenza di un evento. "
        "Le distribuzioni delle classi e la quota di singleton sono specifiche di questo campione.",
        "- I tempi del replay riusano le cache esistenti e includono le inferenze MiniLM mancanti "
        "durante quella prova. Le durate di embedding sono misurate separatamente.",
        "- Accordo tra annotatori **non disponibile**. Il gold v13 conserva una partizione "
        "consolidata e manca un secondo insieme indipendente di annotazioni sugli stessi casi.",
        "",
        "## Riproduzione", "",
        "Con `BENCH_SNAPSHOT`, `BENCH_GOLD` e `BENCH_OUT` impostate, cache complete e selezioni congelate", "",
        "```bash",
        ".venv-experiments/bin/python scripts/benchmark_clustering.py verify --bootstrap 1000",
        ".venv-experiments/bin/python scripts/benchmark_clustering.py report --markdown quality/02_ARTICLE_EVENT_TOPIC_CLUSTERING_BENCHMARK_V13.md \\",
        '  --plot "$BENCH_OUT/precision-recall.png"',
        "```", "",
        "Il file runtime `verification.json` contiene gli intervalli per tutte le metriche di partizione, "
        "i conteggi per ciclo, le proiezioni aggregate e le impostazioni. `calibration.json` conserva "
        "le selezioni e la provenienza. La [griglia approvata](benchmark_grid.json) è nel repository.", "",
    ])
    return "\n".join(result), selected, main, reference


def create_plot(path, main, reference, selected):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import MaxNLocator

    colors = dict(zip(MODELS, ("#0072b2", "#009e73", "#c44e0b"), strict=True))
    markers = {"A": "o", "B": "s", "C-locked": "^", "D-locked": "D",
               "C-complete": "v", "D-complete": "<"}
    sizes = {"A": 120, "B": 95, "C-locked": 145, "D-locked": 75,
             "C-complete": 75, "D-complete": 65}
    figure, axis = plt.subplots(figsize=(9, 5.7), layout="constrained")
    for record in reference + main:
        metrics = record["events"]["bcubed"]
        model, family = record["model"], record["family"]
        axis.scatter(metrics["recall"], metrics["precision"], marker=markers[family], s=sizes[family],
                     facecolors="none", edgecolors=colors[model], linewidths=1.8,
                     alpha=0.55 if family in REFERENCE else 0.95)
    target = selected["events"]["bcubed"]
    axis.annotate(label(selected), (target["recall"], target["precision"]), xytext=(10, -18),
                  textcoords="offset points", fontsize=9, color=colors[selected["model"]],
                  arrowprops={"arrowstyle": "-", "color": colors[selected["model"]], "alpha": 0.6})
    axis.set(title="Eventi · verifica del 18–19 novembre", xlabel="Richiamo B-cubed",
             ylabel="Precisione B-cubed")
    axis.xaxis.set_major_locator(MaxNLocator(7))
    axis.yaxis.set_major_locator(MaxNLocator(7))
    axis.grid(alpha=0.22)
    axis.margins(x=0.09, y=0.11)
    families = [Line2D([], [], marker=markers[family], linestyle="", markerfacecolor="none",
                       markeredgecolor="#263238", label=FAMILY_NAMES[family])
                for family in OPERATIVE + REFERENCE]
    models = [Line2D([], [], linewidth=2.5, color=color, label=MODEL_NAMES[model])
              for model, color in colors.items()]
    legend = axis.legend(handles=models, loc="upper center", bbox_to_anchor=(0.5, -0.13),
                         ncols=3, frameon=False, fontsize=9)
    axis.add_artist(legend)
    axis.legend(handles=families, loc="upper center", bbox_to_anchor=(0.5, -0.23),
                ncols=3, frameon=False, fontsize=9)
    figure.savefig(path, dpi=180, facecolor="white")
    plt.close(figure)


def report(directory, markdown, plot, notes_path=None):
    verification = json.loads((directory / "verification.json").read_text(encoding="utf-8"))
    notes_path = notes_path or directory / "error-notes.json"
    notes = json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.is_file() else {}
    content, selected, main, reference = create_report(directory, verification, notes)
    plot = plot.resolve()
    if not plot.is_relative_to(directory.parent):
        raise ValueError("The plot must remain under var/experiments")
    create_plot(plot, main, reference, selected)
    markdown.write_text(content, encoding="utf-8")
    return label(selected)
