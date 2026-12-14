# Report tecnico: il piano finora

Sintesi delle decisioni prese finora per `team12_technical_report.pdf`. Il registro completo, con le scelte scartate e le motivazioni, è in [REPORT_DECISIONS.md](REPORT_DECISIONS.md).

## In breve

- **Titolo:** *What Is the World Talking About Today? A Story-Level Observatory of Online News Coverage*
- **Autori:** Nicola Rota, Caterina Cardenas (gruppo 12)
- **Formato:** in inglese, scritto in LaTeX, 6–8 pagine, con il link al repository pubblico https://github.com/caterinacardenas/Media_coverage_observatory

## Domanda di ricerca

Il report parte da quello che il sito deve far vedere, non da quale algoritmo di clustering o modello di embedding sia il migliore. Il sito mostra di quali storie parlano di più le testate in un giorno, anche passato, e come la copertura dei topic cambia nel tempo.

> **RQ:** *Which stories receive the most coverage on a given day, measured in articles and distinct outlets, and how does the coverage of a topic rise and fall over days and weeks?*

Clustering, embedding e calibrazione sono il mezzo: compaiono nelle sezioni su metodo e affidabilità. L'affidabilità non è una domanda di ricerca: la valutazione verifica la misura e alimenta i limiti.

## Struttura (circa 8 pagine)

| § | Sezione | Pagine | Contenuto |
|---|---|---|---|
| 1 | Introduzione e domanda di ricerca | 0,75 | Il problema, il prodotto, la RQ |
| 2 | Lavori correlati | 0,25 | Monitoraggio dei media (Europe Media Monitor, GDELT, Media Cloud); embedding e metriche (Snowflake Arctic Embed, B-cubed); notizie e mercati (es. Tetlock) |
| 3 | Fonti dei dati | 0,75 | GNews Top Headlines, 9 categorie, inglese, ogni 30 min; tabella del corpus; finestre riuscite e mancanti, duplicati, articoli esclusi; limiti del campionamento |
| 4 | Il sistema | 0,5 | Schema della pipeline (acquisizione ogni 30 min → deduplicazione → archivio → embedding → eventi → topic → dashboard) e uno screenshot della dashboard dell'8 dicembre |
| 5 | Metodo | 1,0 | Come si costruiscono le storie del giorno (evento = storia del giorno, al massimo 3 giorni) e i topic (le vicende), compresa la fusione degli eventi a giorno chiuso; tabella compatta delle soglie |
| 6 | **Risultati sulla copertura** | 1,0 | Risponde alla RQ: le storie più coperte dell'8 dicembre, la distribuzione delle storie per dimensione, l'andamento nel tempo di tre topic |
| 7 | **Affidabilità della misura** | 1,5 | Quanto ci si può fidare dei numeri: confronto con l'annotazione manuale, passi di calibrazione, scelta del modello di embedding |
| 8 | Caso d'uso: copertura e borsa | 1,0 | Dal risultato ufficiale dell'8 dicembre (`quality/08`): la stessa misura di copertura applicata a un'analisi esterna. Risultato nullo e preciso (H1 = 0,00). Il collega la rivede |
| 9 | Limiti | 0,25 | GNews è un campione; annotazione fatta da una sola persona |
| 10 | Conclusioni e link al repository | 0,25 | |
| — | Bibliografia | ~0,5 | |

## Risultati sulla copertura (§6)

- **Storie del giorno, 8 dicembre.** È la giornata annotata interamente a mano, quindi si può confrontare la classifica automatica con quella vera.
- **Tre topic nel tempo**, scelti tra quelli con più copertura e meno spezzati su più topic:

| Topic | Articoli / testate | Andamento |
|---|---|---|
| Governo israeliano (Eisenkot–Netanyahu) | 227 / 55 | Vicenda lunga, con picchi il 6–7 e il 10–11 dicembre |
| Telescopio spaziale NASA Roman | 62 / 54 | Picco netto il 7–8 dicembre con le prime immagini |
| Voyager 1 a un giorno-luce dalla Terra | 77 / 59 | Crescita e picco il 18–19 novembre |

  Riserve: l'esecuzione di Fort Hood e il documentario su Huw Edwards. Nvidia / Jensen Huang è il topic più grande ma è spezzato su molti topic, quindi è stato escluso.
- **I conteggi sono stime per difetto:** il sistema divide una parte delle storie. Il confronto con l'annotazione dell'8 dicembre dice di quanto.

## Affidabilità della misura (§7)

1. **Il sistema finale sull'annotazione del 5–8 dicembre** (circa 11.300 articoli valutati, con la definizione attuale di evento): sono i numeri principali.
2. **Classifica dell'8 dicembre**: quella automatica a confronto con quella annotata.
3. **Passi di calibrazione**, raccontati come un percorso unico: regole per collegare eventi e topic, unione delle storie dello stesso giorno, fusione a giorno chiuso (attiva sul sito dal 13 dicembre). Un grafico mostra precisione e richiamo a ogni passo.
4. **Scelta del modello di embedding**: confronto fra Snowflake, Mixedbread ed EmbeddingGemma per qualità, velocità e memoria. Snowflake è stato tenuto perché è circa 7 volte più veloce a parità di qualità.

## Figure previste

- Schema della pipeline
- Screenshot della dashboard
- Grafico della calibrazione (precisione e richiamo per ogni passo)
- Tabella compatta delle soglie (§5)
- Distribuzione delle storie per dimensione (§6)
- Per la borsa: una piccola tabella delle quattro ipotesi, non un grafico

## Prima di scrivere

Non ci sono più decisioni aperte. Restano da fare:
- calcolare le cifre sui dati (finestre, duplicati, esclusi, tabella del corpus) e la distribuzione delle storie;
- calcolare il confronto fra la classifica automatica e quella annotata dell'8 dicembre;
- riprendere tutti i numeri dal database live al momento della scrittura;
- fare lo screenshot dell'8 dicembre;
- far rivedere la §8 al collega.
