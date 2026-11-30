# STMAA — Stato del progetto e lavoro residuo

**Ultimo allineamento:** 30 novembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline main verificata dopo PR #408:** `713037007af83136df6d1e5891dd5160fdcdd7c6`  
**Documentazione primaria di uso e configurazione:** [README.md](README.md)  
**Registro di evidenza audit:** [A08 Evidence Dossier Register](docs/audit/A08_EVIDENCE_DOSSIER_REGISTER.md)

## Roadmap 2.0 — priorità operative post PR #408

**Stato aggiornato:** 30 novembre 2026  
**Baseline main:** `713037007af83136df6d1e5891dd5160fdcdd7c6`

### Stato effettivo dopo le ultime PR

| Elemento | Stato |
|---|---|
| A08 | CLOSED — DOCUMENTARY CONSOLIDATION WITH DECLARED GAPS (PR #404). Nessun PASS generale o certificazione. |
| SR-F02 | Corretto tecnicamente con PR #405; test mock per `OSError`; CI riportata 9/9 success. |
| A02-DEP-01 | Ancora OPEN. PR #406 introduce il percorso Conda Intel con PyTorch 2.15.0; PR #407 aggiorna le evidenze e porta a 60 secondi il timeout del test multiprocesso Intel. Manca ancora il mapping dell'advisory originario e il retest/acceptance specifico. |
| PR #403 | OPEN, NOT MERGED. Il consolidamento A04–A07 non è incorporato in main; non integrare alla cieca né sovrascrivere evidenze già valide. |
| PR #408 | MERGED. Aggiorna README, ROADMAP e checkpoint documentale; nessuna modifica tecnica o chiusura di finding. |
| Clone locale | Verificato pulito e sincronizzato su main/origin/main, HEAD `7130370`. |

PR #405, #406 e #407 riportano 9/9 check CI success. PR #408 è documentale. Il merge di una remediation o una CI verde non chiudono automaticamente un finding: serve il retest previsto dai criteri originari.

### P0 — Sicurezza delle dipendenze e chiusura A02-DEP-01

**Priorità massima.** Recuperare prima il report A02 originale e la mappatura precisa del finding agli advisory. Poi verificare:
1. dove è dichiarato/vincolato PyTorch e quale ambiente/versione viene effettivamente installato;
2. quali percorsi STMAA caricano checkpoint e con quali primitive/opzioni;
3. se e come il percorso effettivo è esposto all'advisory originario e agli advisory successivi pertinenti;
4. perché la precedente remediation non aveva chiuso il finding;
5. quale versione/percorso è sicuro e compatibile con Python 3.12, macOS Intel e CI, tenendo conto del percorso Conda già introdotto da PR #406.

Non assumere che un advisory successivo coincida con la causa originaria di A02-DEP-01. Non aggiornare dipendenze alla cieca. Non dichiarare chiuso il finding senza retest specifico e record di accettazione.

**Uscita:** advisory/finding mappati, percorso di caricamento verificato, dipendenza compatibile e sicura rispetto al rischio identificato, CI pertinente verde e retest documentato.

### P1 — Distribuzione del modello PPO

Realizzare un meccanismo leggero per distribuire il modello corretto ai nuovi checkout:
- modello identificato/versionato e manifest;
- checksum SHA-256 e verifica prima del caricamento;
- download da fonte controllata;
- installazione atomica e rollback;
- artefatto escluso dal normale versionamento Git.

**Uscita:** un checkout pulito installa e verifica autonomamente il modello previsto. Non introdurre MLflow senza una necessità dimostrata.

### P2 — First-run onboarding

Rendere l'installazione utilizzabile da un utente non sviluppatore:
- procedura guidata e ripetibile;
- rilevamento delle dipendenze e verifica di piattaforma;
- controllo di modello, configurazione, feed e account;
- diagnostica chiara tramite `doctor.py`;
- errori comprensibili e comportamento fail-closed in assenza di requisiti.

**Uscita:** installazione da zero completata seguendo il README, senza interventi tecnici manuali non documentati.

### P3 — Affidabilità operativa

Documentare e verificare in ambiente isolato:
- backup e ripristino;
- aggiornamento e rollback;
- modello mancante/corrotto;
- dati mancanti o obsoleti;
- timeout e risultati broker ambigui;
- database/processi bloccati;
- gestione incidenti.

**Uscita:** procedure riproducibili e ripristino dimostrato in ambiente isolato.

### P4 — Validazione Paper controllata

Dopo le modifiche a sicurezza, distribuzione e onboarding:
1. test mock/offline proporzionati;
2. preflight read-only;
3. eventuali test Paper solo con autorizzazione esplicita e perimetro definito.

Non ripetere automaticamente il soak di 48 ore: A07 è chiuso con rischi residui e il report automatico originario resta INCOMPLETE per il predicato coverage.

**Uscita:** integrazione verificata nel perimetro autorizzato, senza confondere Paper con validazione delle esecuzioni reali.

### P5 — Ricerca quantitativa PPO

Priorità ultima. Mantenere congelato il modello e non avviare tuning/retraining. Nuovi esperimenti richiedono ipotesi, benchmark, costi, protocollo e criteri statistici definiti prima dell'esecuzione. I risultati A04 mostrano sensibilità al seed e non dimostrano un vantaggio economico robusto.

**Uscita:** decisione quantitativa motivata sull'opportunità di proseguire, non una ricerca opportunistica del seed migliore.

### Esclusioni correnti

- Nessun Live Trading o mutazione broker.
- Nessuna attivazione/raccolta del prospective holdout.
- Nessun PPO training, tuning o hyperparameter search.
- Nessun refactoring generale di BrokerExecutor.
- Nessuna architettura multi-host/cloud non necessaria.
- Nessun nuovo audit numerato senza trigger concreto.
- Nessuna ripetizione di test/soak già validi senza motivo documentato.
- Preservare `.env`, runtime, modelli, cap, configurazione protetta e holdout.

### Prossimo intervento approvato

**P0 — recupero della fonte originaria di A02-DEP-01 e verifica mirata del percorso PyTorch/checkpoint.** Iniziare con l'inventario documentale e delle dipendenze; nessuna modifica di codice o dipendenze prima di aver stabilito advisory, percorso esposto e criteri di retest.

---
## Stato e perimetro

STMAA è un framework sperimentale/alpha per ricerca quantitativa, PPO, backtesting, controlli del rischio e integrazione Alpaca Paper. Non è certificato, non ha dimostrato redditività robusta e non è autorizzato per il trading live. Il superamento di CI, test o audit circoscritti non costituisce una garanzia di sicurezza assoluta o di performance futura.

Il sistema ha raggiunto una base tecnica ampia: pipeline dati, contratti PPO, backtesting e benchmark, risk overlay, broker executor Paper-only, percorsi DAY/OPG, persistenza e riconciliazione, dashboard locale e raccolta shadow read-only. La presenza di questi componenti non significa che il prodotto sia completo o pronto per utenti esterni.

## Stato degli audit

| Audit | Stato | Valutazione | Residuo principale |
|---|---|---:|---|
| A01 — Software Engineering & Architecture | CLOSED — PASS WITH RESIDUAL RISKS | — | Report originale e mappa finding/remediation/retest non ancora recuperati nel dossier A08. |
| A02 — Security & Supply Chain | CLOSED — PARTIAL | 6,5/10 | Remediation tecnica Intel integrata con PR #406; PR #407 aggiorna evidenze e test CI. A02-DEP-01 resta aperto in attesa di mapping advisory originale e retest specifico. |
| A03 — AI Governance & Model Risk | CLOSED — PASS WITH RESIDUAL RISKS | 8/10 | Holdout PRE-FREEZE / NOT ACTIVE; raccolta non autorizzata. |
| A04 — Quantitative & Statistical Validation | CLOSED — PASS WITH RESIDUAL RISKS | 7/10 | Seed sensitivity, nessun vantaggio economico robusto dimostrato, costi elevati; comparator exposure-matched multi-seed INCONCLUSIVE. |
| A05 — Data Governance & Provenance | CLOSED — PASS WITH RESIDUAL RISKS | 7,5/10 | Provenienza persistita ma non centralizzata; i metadati non provano da soli la verità della fonte upstream. |
| A06 — Execution Safety & Broker Boundary | CLOSED — PASS WITH RESIDUAL RISKS | 8/10 | Lock host-local, race guard-to-SDK, OPG senza catch-up automatico; nessun fault-injection broker reale o retest locale completo su macOS 12.7.6. |
| A07 — Operational Resilience & Reliability | CLOSED — PASS WITH RESIDUAL RISKS | 8/10 | Soak read-only di 48 ore completato; report automatico INCOMPLETE per il predicato coverage e gap heartbeat massimo di 165.285 secondi. |
| A08 — Audit Readiness & Evidence Dossier | CLOSED — DOCUMENTARY CONSOLIDATION WITH DECLARED GAPS | — | Dossier consolidato; gap evidenza espliciti. Chiusura amministrativa, non PASS generale. |

I dettagli e le fonti per ciascun audit sono nel registro A08 e nei report originali disponibili. Dove il report originale o il retest non è recuperato, il registro lo dichiara come gap: non inferire una catena di evidenza mancante.

## Risultati quantitativi PPO: limiti

Il benchmark multi-seed copre 3 seed (42, 7, 21), 11 fold per seed e 33 esecuzioni PPO. I risultati sono descrittivi e mostrano sensibilità al seed, costi di negoziazione elevati e assenza di un vantaggio economico robusto dimostrato. Il comparator exposure-matched equal-weight multi-seed resta INCONCLUSIVE dove manca il payload di risultato; il confronto matched single-seed del seed 42 è una verifica separata e non può essere estesa agli altri seed.

Il campione storico non autorizza ottimizzazione opportunistica, scelta retrospettiva del seed o dichiarazioni di redditività. Nessun tuning/retraining PPO va avviato senza un protocollo approvato e una motivazione basata su evidenza.

## Stato operativo e sicurezza

- Perimetro corrente: Alpaca Paper, fail-closed e nessun live trading.
- Limite nozionale lordo operativo documentato: 1.000 USD aggregati DAY/OPG, con posizioni e riserve BUY pendenti incluse.
- Il broker execution lock è host-local: è ammesso il modello single-host/single-active-executor; il coordinamento multi-host non è implementato.
- Le mutazioni broker non fanno parte del lavoro documentale A08. Ogni eventuale test Paper con ordini richiede autorizzazione esplicita separata.
- La dashboard usa provider locali read-only; le scritture di audit di sessione restano nel lifecycle di `hub.py`.
- Holdout A03: PRE-FREEZE / NOT ACTIVE / COLLECTION NOT AUTHORIZED.

### Review supplementare SR-F02

La gestione dell'errore di export delle metriche nel percorso normale è stata corretta tramite PR #405. La correzione intercetta l'eccezione di export, preserva l'esito dell'esecuzione già completata e aggiunge un test mock per `OSError`; tutti i 9 check CI sul PR head sono terminati con `success`. Questa remediation tecnica non equivale a una certificazione generale degli altri percorsi di esecuzione.

### Soak A07

La Roadmap di progetto registra il run read-only di 48 ore `8b6f062e-472f-4e3b-88d9-b692763c61a5`, sul commit `001a66cddf134ea7c5344ff292a1c08d0458c198`, con 2.641 heartbeat e 2.641 shadow observations. Il report automatico resta `INCOMPLETE` per il criterio coverage; due retry market-data sono stati recuperati e l'integrità SQLite è stata riportata `ok`. A07 è stato chiuso con rischi residui secondo la Roadmap di progetto. Questi dati sono riportati dalla Roadmap/handoff: non sono stati rieseguiti durante questo riallineamento. Il report storico A07 relativo al tentativo precedente va preservato, non sovrascritto.

## Gap di prodotto ancora aperti

Questi punti sono limiti concreti da distinguere dalla chiusura degli audit:

1. **Distribuzione del modello PPO:** il repository non distribuisce ancora ai nuovi checkout un artefatto PPO pre-addestrato, versionato e verificato. Il modello presente nell'ambiente locale di sviluppo non è un pacchetto installabile per ogni utente.
2. **A02-DEP-01 — PyTorch su macOS Intel:** PR #406 ha sostituito il percorso Intel basato su PyTorch 2.2.2 con un ambiente Conda dedicato che installa PyTorch 2.15.0; PR #407 ha aggiornato il registro documentale e aumentato il timeout del test multiprocesso Intel senza modificare il codice di produzione. Entrambe sono merged; CI PR #407 9/9 verde. Il finding resta aperto (A02 CLOSED — PARTIAL) finché non sono recuperati il mapping advisory del report originale e un retest specifico rispetto ai criteri dell'audit. La CI verde prova la validazione del percorso di packaging e del test, non la chiusura dell'audit.
3. **Gap documentali A08:** il dossier è chiuso sul piano documentale tramite PR #404, ma report A01/A02 e pacchetto artefatti del run A07 non sono ancora tutti collegati/recuperati. La chiusura non elimina tali lacune: devono restare esplicite finché non è disponibile la fonte primaria.
4. **Validazione quantitativa:** i risultati non dimostrano un edge robusto; il comparator exposure-matched multi-seed è inconclusivo. Holdout prospettico non attivo e non autorizzato.
5. **Limiti operativi A06:** coordinamento multi-host assente, nessun test fault-injection contro broker reale e nessun retest locale completo sul Mac Intel macOS 12.7.6.
6. **Runbook e operatività di prodotto:** procedure di distribuzione/aggiornamento del modello, gestione backup/restore e gestione incidenti devono essere definite prima di un impiego esterno affidabile. Non sono state validate come capacità complete dal presente riallineamento.

Questi gap sono ora ordinati nella Roadmap 2.0 qui sopra. L'ordine definisce priorità di prodotto, non autorizza automaticamente broker operations, modifiche a configurazioni protette o attività escluse.

## Prossime azioni approvate

La prossima attività è **P0 — recupero del report A02 originale e verifica mirata di A02-DEP-01**, secondo i passaggi e i limiti descritti nella Roadmap 2.0. PR #406 ha già introdotto il percorso Conda Intel con PyTorch 2.15.0; PR #407 ha aggiornato documentazione e timeout del test multiprocesso. Il finding resta aperto finché advisory originario, esposizione effettiva e retest/acceptance non sono collegati da evidenza.

## Regole permanenti

- Ogni modifica passa da branch dedicato e PR; nessuna modifica diretta a `main`.
- Verificare diff e controlli CI richiesti prima del merge. Il merge richiede autorizzazione esplicita dell'utente.
- Non dichiarare CI, test, audit o verifiche superati se il relativo risultato non è stato osservato.
- Preservare `.env`, runtime, modelli, cap, configurazione protetta e holdout.
- Nessun Live Trading e nessuna mutazione broker senza autorizzazione esplicita per uno specifico test Alpaca Paper controllato.
