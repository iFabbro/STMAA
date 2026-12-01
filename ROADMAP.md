# STMAA — Stato del progetto e lavoro residuo

**Ultimo allineamento:** 1 dicembre 2026 — PR #425, correzione README onboarding Intel  
**Repository:** `iFabbro/STMAA`  
**Baseline main aggiornata con PR #425:** merge commit `c93f2cda95ae6bdd73a887c2d6a25d5d71c8da9a`  
**Documentazione primaria di uso e configurazione:** [README.md](README.md)  
**Registro di evidenza audit:** [A08 Evidence Dossier Register](docs/audit/A08_EVIDENCE_DOSSIER_REGISTER.md)

## Roadmap 2.2 — aggiornamento dopo PR #414 e Release PPO `ppo-v1.0.0`

**Stato aggiornato:** 30 novembre 2026  
**Baseline main:** `9a4b072d1897c18ff33cd4c5e824de0de7b03afc`

### Stato effettivo dopo le ultime PR

| Elemento | Stato |
|---|---|
| A08 | CLOSED — DOCUMENTARY CONSOLIDATION WITH DECLARED GAPS (PR #404). Nessun PASS generale o certificazione. |
| SR-F02 | Corretto tecnicamente con PR #405; test mock per `OSError`; CI riportata 9/9 success. |
| A02-DEP-01 | **TECHNICAL CLOSURE CRITERIA MET**. PR #411 aggiunge inventory esplicito e assert `pip-audit` su macOS Intel. Job `142096135097` della run `46488992898`: `torch==2.15.0` presente nell'inventory, `No known vulnerabilities found`, assert PASS, job success. Resta il gap documentale: report A02 originale/advisory mapping non recuperato. |
| PR #403 | OPEN, NOT MERGED. Il consolidamento A04–A07 non è incorporato in main; non integrare alla cieca né sovrascrivere evidenze già valide. |
| PR #408 | MERGED. Aggiorna README, ROADMAP e checkpoint documentale; nessuna modifica tecnica o chiusura di finding. |
| PR #411 | MERGED; CI Intel log verificato, nessun rerun necessario. |
| PR #414 | MERGED; distribuzione PPO content-addressed, manifest e installer atomico; CI/security checks PASS. |
| Release `ppo-v1.0.0` | PUBBLICATA; tre asset verificati per nome, dimensione e SHA-256. |

PR #405, #406 e #407 riportano 9/9 check CI success. PR #408 è documentale. Per PR #411 il log Intel è stato ispezionato: il retest specifico richiesto per `A02-DEP-01` è ora documentato. Non generalizzare questo esito a tutto A02.

### P0 — Provenienza documentale residua A02 (nessun retest tecnico pendente)

Il retest tecnico mirato è stato completato e soddisfa i criteri tecnici di chiusura di `A02-DEP-01` (PR #411, run `46488992898`, job Intel `142096135097`; dettagli nel registro A08). Non ripetere test o scansioni già validi.

**Residuo documentale:** recuperare il report A02 originale, se disponibile, per collegare il finding agli advisory esatti citati dall'audit. Questo gap di provenienza non annulla il risultato del retest tecnico e non giustifica una nuova campagna di test. Non attribuire retroattivamente al report originario advisory non verificati.

**Uscita:** retest tecnico documentato — raggiunto; report originale/advisory mapping — gap documentale residuo.

### P1 — Distribuzione del modello PPO

**Stato:** implementazione integrata con PR #414; Release [ppo-v1.0.0](https://github.com/iFabbro/STMAA/releases/tag/ppo-v1.0.0) pubblicata; installazione isolata verificata PASS. La verifica da un clone realmente pulito non è stata eseguita.

Il meccanismo distribuisce il modello senza committare pesi o metadati runtime in Git:
- modello content-addressed e manifest di distribuzione;
- verifica SHA-256 e dimensioni degli asset;
- download HTTPS dalla GitHub Release controllata;
- installazione atomica del manifest runtime, lock host-local e rollback;
- generazioni precedenti preservate; nessuna deserializzazione del modello e nessun accesso al broker durante l'installazione.

Asset verificati:
- modello: `ppo_trading_model.fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318.zip`, 204.896 byte, SHA-256 `fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318`;
- runtime metadata: `ppo_trading_model.zip.metadata.json`, 4.649 byte, SHA-256 `810c3318e8a17cd88bf3ba56c07df59a73bf5a0cbc7b3b3a1d1afad56faeff8e`;
- distribution manifest: `ppo-distribution-manifest.json`, 477 byte, SHA-256 `f928f06411555fdb913f94df9da9647f7cbfbc9a727830d6cf61fb766d715222`.

**Evidenza installazione isolata (30-11-2026):** comando `install` eseguito dal checkout locale verso `/tmp/stmaa-ppo-install.iEha5U/models`, con nessun processo STMAA rilevato prima del test. Il file installato e il riferimento `model_sha256` coincidono (`fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318`); `artifact_file` esiste e `contract_version=7`. I file modello e metadati nella directory `~/Projects/STMAA/models` hanno mantenuto gli hash attesi; `git status --short --branch` ha riportato `main...origin/main` senza modifiche. Il test non ha caricato/deserializzato il modello né eseguito inferenza o operazioni broker.

**Uscita residua:** eseguire l'installazione da un clone realmente pulito per soddisfare letteralmente il criterio del nuovo checkout. Non introdurre MLflow senza una necessità dimostrata.

### P2 — First-run onboarding

**Stato: CLOSED — PASS WITH RESIDUAL RISKS (1 dicembre 2026, PR #425).**

Il criterio di uscita — installazione da zero seguendo il README senza interventi tecnici manuali non documentati — è soddisfatto sulla base delle verifiche isolate documentate nel checkpoint:
- First-run wizard: eseguito con `first_run.py --root /tmp/stmaa-first-run.3BrmEZ`; creato `.env` con permessi `600`, senza mostrare valori delle credenziali; il secondo avvio ha rifiutato correttamente la sovrascrittura.
- Doctor: `PASS 12/12`, zero warning e zero failure, su clone isolato macOS Intel nell'ambiente Conda `stmaa-intel`.
- Paper preflight: `PASS 5/5`, read-only; endpoint Paper, autenticazione, snapshot posizioni e stato ordini verificati; nessuna broker mutation e nessuna scrittura locale.
- Stato Paper bootstrap: il file di stato era già presente; il README prevede di saltare il bootstrap in questo caso, quindi non è stato cancellato né rigenerato.
- PR #425 ha corretto il README aggiungendo i comandi Intel Conda per `first_run.py` e `paper_preflight.py`; PR merged dopo tutti i quattro workflow CI/security in success.

**Residui e limiti:** il wizard è stato provato in una directory temporanea separata perché il clone di verifica conteneva già `.env`; Doctor e Paper preflight sono stati eseguiti sul clone. Non è stato dichiarato un test feed indipendente: il README non documenta un comando separato di feed test in questo flusso. L'esito non equivale a validazione del trading o autorizzazione Live.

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

**P3 — Affidabilità operativa.** Procedere con gli scenari e i criteri già definiti nella sezione P3, in ambiente isolato e senza workstream paralleli. P2 è chiuso con PASS WITH RESIDUAL RISKS dopo PR #425.

Il residuo documentale P0 A02 (report originale/advisory mapping non recuperato) resta dichiarato come gap di provenienza, ma non è il prossimo task operativo e non giustifica nuove scansioni o retest senza evidenza concreta.

---
## Stato e perimetro

STMAA è un framework sperimentale/alpha per ricerca quantitativa, PPO, backtesting, controlli del rischio e integrazione Alpaca Paper. Non è certificato, non ha dimostrato redditività robusta e non è autorizzato per il trading live. Il superamento di CI, test o audit circoscritti non costituisce una garanzia di sicurezza assoluta o di performance futura.

Il sistema ha raggiunto una base tecnica ampia: pipeline dati, contratti PPO, backtesting e benchmark, risk overlay, broker executor Paper-only, percorsi DAY/OPG, persistenza e riconciliazione, dashboard locale e raccolta shadow read-only. La presenza di questi componenti non significa che il prodotto sia completo o pronto per utenti esterni.

## Stato degli audit

| Audit | Stato | Valutazione | Residuo principale |
|---|---|---:|---|
| A01 — Software Engineering & Architecture | CLOSED — PASS WITH RESIDUAL RISKS | — | Report originale e mappa finding/remediation/retest non ancora recuperati nel dossier A08. |
| A02 — Security & Supply Chain | CLOSED — PARTIAL | 6,5/10 | `A02-DEP-01` soddisfa i criteri tecnici di chiusura: PR #411 + retest `pip-audit` Intel (job `142096135097`, run `46488992898`); resta non recuperato il report A02 originale e l'esatto mapping advisory. |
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

1. **Distribuzione del modello PPO:** la Release `ppo-v1.0.0` è pubblicata e l'installazione isolata è stata verificata; resta non testata l'installazione da un clone realmente pulito.
2. **A02-DEP-01 — PyTorch su macOS Intel:** PR #406 ha introdotto il percorso Conda con PyTorch 2.15.0; PR #407 ha aggiornato documentazione e timeout del test multiprocesso. PR #411 (merge `10a7d4d2c52e70da2de42c2ff7c8028a4540e7ec`) rende esplicito l'inventory di `pip-audit` nell'ambiente Intel e fallisce se `torch` manca o se sono rilevate vulnerabilità. Il log del job Intel `142096135097` (run `46488992898`, PR head `5e719959905dbc616e7356266858fb4d68f289e3`) conferma `torch==2.15.0` nell'inventory, `No known vulnerabilities found` e assert PASS; job success. **A02-DEP-01 soddisfa i criteri tecnici di chiusura.** A02 resta `CLOSED — PARTIAL` (6,5/10) perché il report A02 originale e l'esatto mapping agli advisory non sono stati recuperati; questa lacuna di provenienza non va confusa con un retest tecnico mancante.
3. **Gap documentali A08:** il dossier è chiuso sul piano documentale tramite PR #404, ma report A01/A02 e pacchetto artefatti del run A07 non sono ancora tutti collegati/recuperati. La chiusura non elimina tali lacune: devono restare esplicite finché non è disponibile la fonte primaria.
4. **Validazione quantitativa:** i risultati non dimostrano un edge robusto; il comparator exposure-matched multi-seed è inconclusivo. Holdout prospettico non attivo e non autorizzato.
5. **Limiti operativi A06:** coordinamento multi-host assente, nessun test fault-injection contro broker reale e nessun retest locale completo sul Mac Intel macOS 12.7.6.
6. **Runbook e operatività di prodotto:** procedure di distribuzione/aggiornamento del modello, gestione backup/restore e gestione incidenti devono essere definite prima di un impiego esterno affidabile. Non sono state validate come capacità complete dal presente riallineamento.

Questi gap sono ora ordinati nella Roadmap 2.2 qui sopra. L'ordine definisce priorità di prodotto, non autorizza automaticamente broker operations, modifiche a configurazioni protette o attività escluse.

## Prossime azioni approvate

La prossima attività documentale residua è recuperare il report A02 originale, se disponibile, per ricostruire il mapping advisory senza supposizioni. Il retest tecnico di `A02-DEP-01` è documentato e i relativi criteri tecnici sono soddisfatti; non ripeterlo in assenza di nuove evidenze materiali.

## Regole permanenti

- Ogni modifica passa da branch dedicato e PR; nessuna modifica diretta a `main`.
- Verificare diff e controlli CI richiesti prima del merge. Il merge richiede autorizzazione esplicita dell'utente.
- Non dichiarare CI, test, audit o verifiche superati se il relativo risultato non è stato osservato.
- Preservare `.env`, runtime, modelli, cap, configurazione protetta e holdout.
- Nessun Live Trading e nessuna mutazione broker senza autorizzazione esplicita per uno specifico test Alpaca Paper controllato.


---

## Aggiornamento continuità — 1 dicembre 2026 (PR #416)

**Baseline:** `main` al merge commit `0d54eeabe8b6764892ffc0f4afd210bd2e26d9d0`.

- PR [#414](https://github.com/iFabbro/STMAA/pull/414) e [#415](https://github.com/iFabbro/STMAA/pull/415) risultano merged: distribuzione PPO e relativo checkpoint documentale.
- PR [#416](https://github.com/iFabbro/STMAA/pull/416) risulta merged con commit `0d54eeabe8b6764892ffc0f4afd210bd2e26d9d0`. La modifica aggiunge controlli platform-aware in `doctor.py`: Linux/macOS Apple Silicon e macOS Intel con ambiente `stmaa-intel`; README aggiornato con le invocazioni specifiche. La PR riporta 10 test mirati passati e `git diff --check` passato. I check CI sono stati dichiarati verdi dall'utente; non sono stati rieseguiti in questo aggiornamento.
- PR aperte rilevate: #412 (documentazione A02-DEP-01), #403 (consolidamento A08) e #375 (evidenze PPO multi-seed). Nessuna riguarda l'onboarding; non interferire con esse.
- Il residuo P0 documentale A02 (recupero report originale/advisory mapping) rimane aperto e non viene dichiarato risolto. Su istruzione esplicita dell'utente, il focus operativo corrente è il workstream **P2 — First-run onboarding**.

### Prossimo task operativo

Proseguire la verifica end-to-end dell'onboarding da un clone realmente pulito, usando esclusivamente la procedura README e il percorso di installazione previsto per la piattaforma. Criterio di uscita P2: installazione da zero completata seguendo il README, senza interventi tecnici manuali non documentati. Riutilizzare i test mirati già verdi di PR #416; non ripeterli senza modifiche pertinenti. La verifica da clone pulito della distribuzione PPO resta prerequisito/residuo P1 e va integrata in questo percorso, senza modificare il modello o il runtime esistente.

**Esclusioni:** nessuna broker mutation o Live Trading; nessuna modifica a `.env`, configurazione protetta, caps, modelli, runtime, holdout o account Paper; nessun PPO tuning/retraining; nessun nuovo audit; nessun edit diretto su `main`.


---

## Aggiornamento continuità — 1 dicembre 2026 (clone pulito macOS Intel)

**Evidenza P1 — distribuzione PPO: PASS.** Dal clone separato `~/Projects/STMAA-onboarding-check` (baseline `eb8bfcfac6dbbb0b00a339c037845b3ac3a3f75b`) è stata eseguita l'installazione della Release `ppo-v1.0.0` in `/tmp/stmaa-ppo-install.LjJjBV`. Il modello content-addressed ha SHA-256 `fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318`, corrispondente al digest nel runtime manifest; `contract_version=7`; il controllo ZIP non ha rilevato errori.

Il caricamento è stato poi verificato attraverso il percorso applicativo `PPOAgent.load()`, che ha chiamato realmente `stable_baselines3.PPO.load()` sul buffer verificato e ha superato `_validate_loaded_model()`. Lifecycle osservato: `ppo_initialized=True`, `model_discovered=True`, `model_loaded=True`, `model_validated=True`, `inference_available=True`. La validazione ha controllato shape observation/action (43/7), bounds [-1, 1], timestep positivi e inferenza deterministica su osservazione zero con output valido e finito.

Ambiente: macOS 12.7.6 Intel x86_64, Conda `stmaa-intel`, Python 3.12.16, PyTorch 2.15.0, Stable-Baselines3 2.3.2. Nessun training, broker access/mutation, ordine o modifica a configurazioni/modelli protetti. Questa evidenza chiude il residuo P1 del test di distribuzione da clone pulito e caricamento checkpoint; non attesta performance o validazione end-to-end del trading.

**Stato P2 — First-run onboarding: PARTIAL, non chiuso.** Il prerequisito di distribuzione/caricamento PPO è soddisfatto. Resta da completare e registrare il flusso utente end-to-end previsto dal README, inclusi wizard first-run, diagnostica locale e verifiche previste di configurazione/feed/account. Il criterio di uscita resta: installazione da zero completata seguendo il README, senza interventi tecnici manuali non documentati.

**Prossimo passo operativo:** continuare sul clone isolato dal successivo step README non ancora verificato; riutilizzare la prova P1 appena completata e i test mirati PR #416 senza ripeterli. Nessun broker mutation/Live Trading, nessuna modifica a `.env`, configurazioni protette, caps, runtime, modelli o holdout. Dettagli e output nel [checkpoint onboarding 1 dicembre 2026](docs/STMAA_CHECKPOINT_2026-12-01.md).


---

## Aggiornamento continuità — 1 dicembre 2026 (PR #422 — ricostruzione documentale A02)

**Merge verificato:** [PR #422](https://github.com/iFabbro/STMAA/pull/422), merge commit `6e7038f1f3fe5a43c5e2c516f177272a65233220`.

- Aggiunto `docs/audit/A02_SECURITY_SUPPLY_CHAIN_RECONSTRUCTED.md`, esplicitamente identificato come **ricostruzione** basata su Roadmap, registro A08 e record del retest Intel A02.
- La ricostruzione registra `A02-DEP-01` come tecnicamente chiuso secondo le evidenze già disponibili di PR #411, run `46488992898`, job Intel `142096135097`; non sono stati ripetuti test o scansioni.
- **L'esito complessivo A02 non cambia:** `CLOSED — PARTIAL (6.5/10)`.
- Il report A02 originale non è stato recuperato e l'esatto mapping agli advisory resta sconosciuto. Il nuovo documento non è l'originale e non attribuisce al vecchio audit advisory non verificati.
- L'alert storico Gitleaks resta separato e non classificato: il rilevamento è documentato, ma una divulgazione effettiva di segreti non è dimostrata.

**Chiusura della specifica attività documentale:** la ricostruzione autorizzata del report A02 è completata e merged. Questo chiude il task di ricostruzione, **non** il gap di provenienza relativo al report originale e non trasforma A02 in PASS. Il precedente P0 di recupero dell'originale resta un gap documentale non risolto; non è un retest tecnico pendente e non richiede una nuova campagna di test.

**Continuità operativa:** resta valido il workstream P2 — First-run onboarding, già indicato nell'aggiornamento del 1 dicembre. Non riaprire A02 né A08 per effetto di questa ricostruzione. Nessuna modifica tecnica, alle dipendenze, al runtime, alla configurazione o allo stato broker è stata eseguita.


---

## Aggiornamento continuità — 1 dicembre 2026 (PR #425 — chiusura P2)

**Merge verificato:** [PR #425](https://github.com/iFabbro/STMAA/pull/425), squash merge commit `c93f2cda95ae6bdd73a887c2d6a25d5d71c8da9a`. Head PR `69e3a93730cc4b159f72efdda47110c01d315362`. I workflow CI, Security Baseline, Security Static Analysis e Secrets scan sono tutti `completed/success`.

La PR aggiorna esclusivamente `README.md`, documentando i comandi corretti per macOS Intel nell'ambiente Conda `stmaa-intel` per First-Run e Paper preflight. `git diff --check` era passato; nessun test applicativo aggiuntivo era pertinente alla modifica documentale.

**P2 — First-run onboarding: CLOSED — PASS WITH RESIDUAL RISKS.** Le verifiche del wizard, Doctor 12/12 e Paper preflight 5/5 sono registrate nel checkpoint del 1 dicembre. Il wizard è stato eseguito in una directory temporanea separata perché il clone aveva già un `.env`; il bootstrap Paper esistente è stato preservato. Nessuna broker mutation, ordine, scrittura locale o operazione Live. Non si dichiara un feed test indipendente, non documentato come comando separato nel README.

**Prossimo task approvato: P3 — Affidabilità operativa**, secondo gli scenari e i limiti già definiti in questa Roadmap. Non avviare workstream paralleli.

