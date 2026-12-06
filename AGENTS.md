## Development and server workflow

- Il progetto usa un solo branch condiviso: `main`.
- Prima di iniziare qualsiasi modifica, eseguire sempre `git pull --ff-only origin main` e verificare che la working tree sia pulita.
- Prima del push, eseguire i test disponibili e ricontrollare il diff.
- Non usare force-push e non riscrivere la cronologia di `main`.
- Se il branch remoto è cambiato durante il lavoro, fermarsi, aggiornarsi e risolvere consapevolmente prima di pushare.

- Esiste un server Ubuntu dedicato alle verifiche finali e al deploy.
- Sul server il repository di sviluppo si trova in:
  `/home/nicola-rota/projects/Media_coverage_observatory`
- Il server dispone di Ollama e del modello locale:
  `snowflake-arctic-embed:33m`
- Il server serve per test d'integrazione, test con il vero modello di embedding, database, acquisizione dati, clustering, benchmark, smoke test e deploy.
- Lo sviluppo può essere eseguito da un altro computer con Codex App o altro; dopo il push su `main`, il server recupera il commit e svolge le verifiche finali.
- Un push non equivale automaticamente a un deploy.
- Nessun agente deve modificare o riavviare il servizio live senza autorizzazione esplicita dell'operatore.
- Non inserire mai nel repository API key, token, password, file `.env`, database, dataset privati o dati runtime.
- Percorsi, credenziali e configurazioni specifiche del server devono essere forniti tramite variabili d'ambiente, non hardcoded nel codice.
- Il server viene avviato e interrogato manualmente dall'utente.

## Riferimento manuale per il benchmark degli embedding

- Per riprendere l'annotazione manuale dello snapshot, segui [quality/01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md](quality/01_MANUAL_EVENT_TOPIC_ANNOTATION_GUIDE.md).
