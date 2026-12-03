# STMAA — Roadmap operativa

**Versione:** 3.5 — avvio P3.4 del 3 dicembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline documentale:** main dopo PR #436 — `79047be0790792b40de2832b6f1d269339f7974a`  
**Ultima PR merged:** [#436 — P3.3 recovery evidence matrix](https://github.com/iFabbro/STMAA/pull/436)  
**Documentazione tecnica primaria:** [README.md](README.md)  
**Handoff corrente:** [docs/STMAA_AI_HANDOFF_2026-12-02.md](docs/STMAA_AI_HANDOFF_2026-12-02.md)

Questa versione sostituisce la precedente roadmap operativa e i suoi aggiornamenti cumulativi. La cronologia precedente resta recuperabile tramite Git; non viene cancellata la storia delle decisioni o delle evidenze.

---

## 1. Baseline e stato effettivo

La baseline è stata ricostruita dal repository GitHub, non dedotta dalla data scritta nei vecchi documenti.

| Dato | Evidenza |
|---|---|
| Branch di riferimento | `main` |
| Commit main dopo PR #435 | `8f9c232b0e52cbcdb7067d66773d706e00554295` |
| Ultimo merge | PR #435, 3 dicembre 2026 |
| Head PR #431 | `b6894cb4df80140bd87e8ba97082a424d0990d5d` |
| CI/security PR #431 | 4 workflow completati con `success` sul PR head: CI, Secrets scan, Security Baseline e Security Static Analysis |
| File tracciati | 276 |
| File Python | 215: 76 applicativi e 139 file di test |

La PR #426 è documentale: registra la chiusura di P2 sulla base delle prove raccolte e imposta P3 come attività successiva. Non ha modificato codice applicativo, configurazione, runtime, modelli o stato broker.

### Stato delle fasi di prodotto

| Fase | Stato corrente | Evidenza / limite |
|---|---|---|
| P1 — Distribuzione e caricamento PPO | **CLOSED — PASS** | Checkpoint 1 dicembre: installazione da clone pulito, SHA-256 verificato, vero `PPOAgent.load()` / `stable_baselines3.PPO.load()`, validazione e inferenza deterministica. |
| P2 — First-run onboarding | **CLOSED — PASS WITH RESIDUAL RISKS** | PR #426; wizard, Doctor 12/12 e Paper preflight 5/5. Residui espliciti nel checkpoint: wizard isolato in root temporanea perché il clone conteneva già `.env`; nessun feed test indipendente dichiarato. |
| P3 — Affidabilità operativa | **ACTIVE — NEXT TASK: P3.4** | P3.1, P3.2 e P3.3 chiusi nei rispettivi perimetri; P3.3: PASS WITH RESIDUAL RISKS, evidenze consolidate sotto. Prossimo task: incident runbook P3.4. |
| P4 — Validazione Paper controllata | NOT STARTED | Solo dopo P3; mock/offline e preflight prima di qualsiasi test Paper autorizzato. |
| P5 — Ricerca quantitativa PPO | DEFERRED / FROZEN | Nessun training, tuning o retraining. Serve una decisione quantitativa motivata sulla base del protocollo e delle evidenze A04. |

P1 e P2 non devono essere riaperti né ripetuti senza una regressione, una modifica pertinente o evidenza che invalidi i risultati esistenti.

---

## 2. Architettura e perimetro del repository

L'inventario completo del tree GitHub sulla baseline indicata comprende 276 file. Le aree applicative sono:

- **Entry point e onboarding:** `first_run.py`, `doctor.py`, `paper_preflight.py`, `paper_state_bootstrap.py`, `trade.py`, `train.py`, `hub.py`.
- **Agenti e PPO:** ambiente di trading, caricamento/salvataggio del modello, shadow collector, ledger, snapshot, replay ed evaluator.
- **Dati:** Alpaca feed, contratti OHLCV, feature engineering, processing e provenance dei dataset.
- **Strategia e rischio:** interfaccia dei pesi, risk overlay e limiti di esposizione.
- **Execution:** BrokerExecutor, riconciliazione corporate actions, DAY/OPG, sizing, notional cap, preflight e recovery.
- **Persistenza e operatività:** SQLite logger, monitoring snapshot, Paper soak monitor/provider/runner/stop controller/report, metriche.
- **Dashboard:** provider locali read-only e viste Textual.
- **Ricerca e backtest:** benchmark, metriche, walk-forward e research protocol.
- **Qualità e sicurezza:** 139 file di test, workflow CI multipiattaforma, Ruff, Gitleaks, Bandit, Semgrep e dependency audit.

### Evidenze tecniche riutilizzabili

| Area | Stato del codice e dei test | Limite da non confondere |
|---|---|---|
| PPO artifact integrity | SHA-256, filename content-addressed, manifest, buffer verificato prima della deserializzazione, lock e pruning fail-closed; test estesi in `src/tests/test_ppo_agent.py`. | Non equivale a backup dell'intera applicazione. |
| PPO distribution | Installer Release verifica dimensioni e hash, pubblica la generazione e cambia atomicamente il manifest; tenta il rollback del manifest precedente se la pubblicazione fallisce. Test in `src/tests/test_ppo_artifact_distribution.py`. | Copre il modello, non un aggiornamento automatico del codice applicativo. |
| Market data | Retry limitati per errori di trasporto, timeout/deadline, controlli su sessione giornaliera, dati mancanti e quote stale/invalide. | I test mock non garantiscono disponibilità continua del provider esterno. |
| Broker execution | Intent persistiti, client order ID, riconciliazione read-only e verifica di identità/quantità/lato/tipo/stato; esito ambiguo o non verificabile resta bloccato. | Nessuna campagna completa di fault injection contro un broker reale. |
| Broker state persistence | Schema/versione, revision check, scrittura temporanea, fsync, atomic replace e directory fsync; stato corrotto o incoerente blocca l'esecuzione. | La persistenza atomica non crea una copia di backup ripristinabile. |
| SQLite/process lifecycle | Transazioni con rollback anche su interrupt; PID + process start token; le run vengono marcate failed solo se il proprietario è provatamente terminato. | Non esiste un backup/restore applicativo del database; il recovery di una run non equivale a riprendere la stessa sessione. |
| Dashboard | Provider locali read-only; dati mancanti/incoerenti sono rappresentati come UNKNOWN/INVALID/STALE. | Le scritture del lifecycle di sessione in `hub.py` sono distinte dai provider read-only. |
| Dataset provenance | Snapshot immutabili e manifest con hash. | Sono snapshot di lineage/dataset, non backup di broker state, SQLite e runtime. |

Il modulo `src/execution/broker_executor.py` è esteso e concentra molte responsabilità. A06 è già chiuso con rischi residui: non avviare un refactor generale o riaprire A06 per ragioni di manutenibilità senza un blocker concreto.

---

## 3. P3 — Affidabilità operativa: matrice aggiornata

P3 mantiene esattamente gli scenari già approvati nella roadmap precedente. La nuova analisi distingue ciò che è già coperto da ciò che manca, evitando di trasformare ogni scenario in una nuova campagna di test.

| Scenario P3 | Valutazione | Evidenza / gap residuo |
|---|---|---|
| Backup e ripristino | **P3.1 CLOSED — ISOLATED SCOPE** | Modulo e contratto dedicati, con test su fixture/directory temporanee; PR #431 merged. Non dimostra backup/restore sui dati runtime reali né una snapshot globale atomica. |
| Aggiornamento e rollback | **P3.2 CLOSED — DOCUMENTED / ISOLATED GIT DEMO** | Runbook `docs/P3_2_APPLICATION_UPDATE_ROLLBACK.md`, collegamento README e dimostrazione checkout/rollback in clone temporaneo; PR #433 merged. Installazione dipendenze e checkout reale NOT TESTED. Nessun auto-updater. |
| Modello mancante/corrotto | **COVERED IN TEST** | I test PPO verificano manifest, digest, path, symlink, deserializzazione del buffer verificato, salvataggio interrotto e caricamento. Riutilizzare queste prove. |
| Dati mancanti/obsoleti | **COVERED IN TEST** | Feed e contratti dati applicano controlli su simboli mancanti, sessioni stale, quote non valide e timeout; riutilizzare i test pertinenti. |
| Timeout e risultati broker ambigui | **COVERED IN MOCK/READ-ONLY SCOPE** | Intent persistiti e riconciliazione idempotente sono coperti da regressioni. Rimane il limite dichiarato: nessuna fault injection completa contro Alpaca reale. |
| Database/processi bloccati | **COVERED IN ISOLATED TESTS / CI** | Process identity e orphan recovery coperti dai test lifecycle/restart; contesa SQLite e rollback su commit verificati da test aggiunto con PR #435 e CI verde. Harness separato su DB temporaneo ha riprodotto anche la contesa su `BEGIN IMMEDIATE`. Nessun DB runtime coinvolto. |
| Gestione incidenti | **GAP** | Non è presente un runbook operativo unico con arresto, conservazione delle prove, verifica dello stato, riconciliazione, escalation e condizioni per la ripresa. |

### P3.1 — Backup e restore isolati — CLOSED

P3.1 è stato implementato e chiuso tramite [PR #431](https://github.com/iFabbro/STMAA/pull/431), merged il 2 dicembre 2026 con merge commit `b831c7be904a9493e9bc00e162f876bfb8746913`.

Deliverable:
- `src/utils/backup_restore.py`: modulo isolato di backup/restore.
- `src/tests/test_backup_restore.py`: 13 test mirati, eseguiti su fixture e directory temporanee; risultato locale osservato: **13 passed**.
- `docs/P3_1_BACKUP_RESTORE_CONTRACT.md`: contratto operativo e limiti.

Verifiche PR: 4 workflow completati con `success` sul PR head `b6894cb4df80140bd87e8ba97082a424d0990d5d` (CI, Secrets scan, Security Baseline, Security Static Analysis). Merge squash verificato.

Limiti espliciti:
- La verifica riguarda esclusivamente fixture e directory temporanee; non è stato eseguito un backup/restore dei dati reali.
- La quiescenza è basata su attestazione operatore e controllo best-effort dei processi noti; non equivale a una garanzia globale o a una snapshot atomica cross-file.
- Il restore non autorizza il riavvio del trading loop né azioni broker; prima di un eventuale riavvio servono preflight/reconciliation read-only separati.
- Nessun broker access, ordine, mutazione Paper o Live Trading è stato eseguito.

**Uscita P3.1:** soddisfatta nel perimetro isolato e documentato dal contratto; non estendere il risultato a runtime reale o a garanzia di snapshot globale.

### P3.2 — Aggiornamento e rollback — CLOSED

**Chiusura:** PR [#433](https://github.com/iFabbro/STMAA/pull/433) merged il 3 dicembre 2026. Merge commit: `1cd852b248c2a0ba9babc90500f5c0ef82e0f639`; PR head integrata: `67d572af151674f7c21b5133838a0da937147e56`. L'utente ha confermato che tutti i controlli richiesti della PR erano verdi prima del merge; GitHub ha confermato `merged=true`.

- Runbook aggiunto: `docs/P3_2_APPLICATION_UPDATE_ROLLBACK.md`; README aggiornato e collegato.
- Riutilizzati, senza riscriverli o ripeterli, installer PPO e test esistenti di rollback del runtime manifest.
- Dimostrazione Git in clone temporaneo: `ccd49ef27d735b6fc7cd17decb734760ad743efc` → `7d5edb69ef7abdf5870c54d71c945253c502c28a` → rollback a `ccd49ef27d735b6fc7cd17decb734760ad743efc`; verifica finale con HEAD sul commit iniziale e `git status --short` vuoto.
- Nessun aggiornamento/rollback sul checkout reale e nessuna installazione dipendenze; entrambi restano NOT TESTED. Nessuna modifica a `.env`, runtime, DB, log, modelli, configurazione o stato broker.
- Nessuna nuova dipendenza, auto-updater o modifica al modello.

**Esito P3.2:** PASS nel perimetro approvato di procedura documentata e dimostrazione Git isolata; non estendere il risultato all'installazione delle dipendenze o al checkout/runtime reale.

### P3.3 — Recovery e failure handling già implementati — CLOSED — PASS WITH RESIDUAL RISKS

**Esito:** i cinque scenari P3.3 sono mappati a evidenze esistenti o a una regressione mirata. Non restano gap bloccanti nel perimetro mock/offline/read-only approvato. Le limitazioni e i controlli non eseguiti restano espliciti.

| Scenario | Comportamento fail-closed atteso | Evidenza riutilizzata | Esito / limite |
|---|---|---|---|
| Modello assente/corrotto e manifest non valido | Rifiuto di manifest, path, symlink o digest non verificabili; verifica hash prima della deserializzazione. | `src/tests/test_ppo_agent.py`; `src/tests/test_ppo_artifact_distribution.py`. | **COVERED** — test su manifest/digest/path/symlink e bytes verificati prima del load. |
| Dati assenti/stale e timeout market-data | Retry limitati; deadline rispettata; dati/quote mancanti o stale impediscono inferenza/esecuzione. | `tests/test_alpaca_feed_retry.py`; `src/tests/test_broker_executor.py`; `src/tests/test_combined_risk_failure_scenarios.py`; `tests/test_paper_soak_production_provider.py`. | **COVERED** — test mock su retry, timeout, deadline, quote non valide e dati insufficienti. Disponibilità del provider esterno non garantita. |
| Submission broker ambigua, partial fill e riconciliazione dopo restart | Intent irrisolti restano bloccati; partial fill riserva la quantità residua; lookup non riuscito non genera un nuovo invio. | `src/tests/test_restart_order_reconciliation.py`; `src/tests/test_broker_executor.py`. | **COVERED IN MOCK/READ-ONLY SCOPE** — nessuna fault injection completa contro Alpaca reale; non eseguita per i vincoli P3.3. |
| Process lock, process identity, orphan recovery e contesa SQLite | Identità non verificabile non viene trattata come processo terminato; recovery solo dopo terminazione provata; scrittura SQLite fallita non lascia righe parziali. | `src/tests/test_run_lifecycle.py`; `tests/test_paper_soak_restart_recovery.py`; `src/tests/test_sqlite_logger.py`; PR [#435](https://github.com/iFabbro/STMAA/pull/435), merge `8f9c232b0e52cbcdb7067d66773d706e00554295`. | **COVERED** — PR #435 aggiunge `test_db_connection_rolls_back_on_commit_lock_contention` su DB temporaneo; verifica nessuna riga parziale e scrittura riuscita dopo rilascio lock. CI PR-head `bb8bb608b258b9327877659a76a407ffc1e69397`: CI, Security Static Analysis, Secrets scan e Security Baseline tutti `success`. Harness isolato aggiuntivo ha verificato contesa su `BEGIN IMMEDIATE` e rollback. Nessun test locale pytest eseguito in questa verifica. |
| Stop sticky e persistenza delle evidenze | Stop non revocato da snapshot sani successivi; evento ripristinato dal log dopo ricreazione del controller; in caso di errore di persistenza il latch resta attivo in memoria. | `tests/test_paper_soak_stop_controller.py`; `tests/test_paper_soak_restart_recovery.py`; `tests/test_paper_soak_production_provider.py`. | **COVERED WITH RESIDUAL RISK** — persistenza/ripristino testati quando SQLite è disponibile; se la scrittura dell'evento fallisce, il latch resta in memoria ma la sua durabilità attraverso un successivo riavvio non è dimostrata. |

**Valutazione dei gap residui**
- Nessun gap bloccante rispetto ai cinque scenari P3.3 nel perimetro approvato.
- Fault injection contro Alpaca reale: **NOT TESTED**, esclusa dal perimetro mock/offline/read-only e non necessaria per chiudere P3.3.
- Durabilità dello stop attraverso un riavvio quando il database non riesce a persistere l'evento: **NOT TESTED**; resta rischio esplicito, non si presume una persistenza che il DB indisponibile non può garantire.
- Procedura operatore unificata di gestione incidenti: resta il deliverable separato **P3.4**, non un gap da aggiungere retroattivamente a P3.3.

**Uscita P3.3:** soddisfatta — **CLOSED — PASS WITH RESIDUAL RISKS**. Nessuna broker mutation, nessun accesso operativo al broker e nessuna modifica a runtime/DB/configurazione. La chiusura P3.3 non chiude l'intera fase P3: il prossimo task approvato è P3.4 — Incident runbook.

### P3.4 — Incident runbook

Documentare almeno:
- condizioni che impongono stop e divieto di ripresa automatica;
- come preservare log, SQLite e broker state prima di intervenire;
- come distinguere stato locale da stato broker e come richiedere riconciliazione;
- come gestire modello o manifest non verificabile;
- quando usare restore e quando reinstallare un artefatto;
- escalation e condizioni esplicite per autorizzare la ripresa.

Nessun servizio di alert esterno, multi-host o sistema di incident management distribuito è richiesto da questa fase.

**Deliverable avviato:** [P3.4 — Incident Runbook](docs/P3_4_INCIDENT_RUNBOOK.md), collegato anche dal README. Copre stop/no-auto-resume, preservazione delle prove, distinzione stato locale/broker, dati stale, submission ambigue/partial fill, modello/manifest non verificabile, SQLite/process lock, backup/restore, escalation e condizioni di ripresa.

**Evidenza di restore riutilizzata:** `test_backup_restore_preserves_safety_state_and_sqlite_rows` in `src/tests/test_backup_restore.py` esercita il round-trip su fixture e directory temporanee. Altri test P3.1 coprono tampering, traversal, symlink, destinazione non vuota, manifest PPO e fallimenti di pubblicazione. Nessun restore del runtime reale è stato eseguito o autorizzato.

**Validazione di questo aggiornamento:** documentazione soltanto; nessun test locale, accesso broker, modifica runtime, DB, modello o configurazione. CI PR-head resta il gate di repository.

**Uscita P3:** procedure riproducibili per tutti gli scenari approvati e restore dimostrato in ambiente isolato, senza estendere l'evidenza ai dati runtime reali.

---

## 4. Fasi successive

### P4 — Validazione Paper controllata

Avviare solo dopo il completamento P3:

1. regressioni mock/offline strettamente pertinenti;
2. preflight read-only;
3. eventuale test Paper soltanto dopo autorizzazione esplicita, con obiettivo, durata, operazioni ammesse e criteri di stop definiti.

Non ripetere automaticamente il soak di 48 ore. A07 è chiuso con rischi residui; il run successivo documentato ha raggiunto la durata ma il report automatico è rimasto INCOMPLETE per il predicato coverage.

### P5 — Ricerca quantitativa PPO

Resta congelata. Nessun training, tuning, hyperparameter search o attivazione holdout. I risultati A04 mostrano sensibilità al seed e non dimostrano un edge economico robusto. Qualsiasi esperimento futuro richiede ipotesi, benchmark, costi, protocollo e criteri statistici definiti prima dell'esecuzione.

---

## 5. Stato audit e rischi residui

| Audit | Stato riportato | Residuo che resta esplicito |
|---|---|---|
| A01 — Software Engineering & Architecture | CLOSED — PASS WITH RESIDUAL RISKS | Report originale e tracciabilità finding/remediation/retest incompleti nel dossier. |
| A02 — Security & Supply Chain | CLOSED — PARTIAL (6,5/10) | A02-DEP-01 soddisfa i criteri tecnici sul retest Intel PR #411; report originale e mapping advisory non recuperati. |
| A03 — AI Governance & Model Risk | CLOSED — PASS WITH RESIDUAL RISKS (8/10) | Holdout PRE-FREEZE / NOT ACTIVE / COLLECTION NOT AUTHORIZED. |
| A04 — Quantitative & Statistical Validation | CLOSED — PASS WITH RESIDUAL RISKS (7/10) | Sensibilità al seed; nessun vantaggio economico robusto dimostrato; comparator exposure-matched multi-seed INCONCLUSIVE. |
| A05 — Data Integrity & Data Governance | CLOSED — PASS WITH RESIDUAL RISKS (7,5/10) | Provenienza persistita ma non centralizzata; i metadati non dimostrano da soli la verità della fonte upstream. |
| A06 — Risk Controls & Execution Safety | CLOSED — PASS WITH RESIDUAL RISKS (8/10) | Lock host-local, race guard-to-SDK, OPG senza catch-up automatico; nessun fault-injection broker reale o retest locale completo su macOS 12.7.6. |
| A07 — Operational Resilience & Reliability | CLOSED — PASS WITH RESIDUAL RISKS (8/10) | Run successivo di 48 ore registrato dalla Roadmap; report automatico INCOMPLETE per coverage e gap heartbeat massimo di 165,285 secondi. |
| A08 — Audit Readiness & Evidence Dossier | CLOSED — DOCUMENTARY CONSOLIDATION WITH DECLARED GAPS | Chiusura documentale, non PASS generale; alcuni report originali e artefatti primari restano mancanti. |

### Distinzione necessaria sui run A07

I due run non vanno confusi né sovrascritti:

- Il report storico `docs/audit/A07_OPERATIONAL_RESILIENCE_REPORT.md` descrive il run `6c538292-6ddf-497c-be8f-1a929b3f1911`, fallito dopo circa 29h21.
- La Roadmap registra un run successivo `8b6f062e-472f-4e3b-88d9-b692763c61a5`, con 2.641 heartbeat e 2.641 shadow observations su 48 ore; il report automatico resta INCOMPLETE per coverage.

La seconda evidenza è riportata nella Roadmap e non equivale al recupero di tutti gli artefatti grezzi. Il report storico del primo run resta intatto.

---

## 6. Disallineamenti documentali da non ripetere

| Documento/area | Problema rilevato | Disposizione |
|---|---|---|
| Vecchia `ROADMAP.md` | Header ancora alla baseline PR #425; sezioni P1/P2 e blocchi di continuità in conflitto. | Sostituita da questa versione 3.0; la storia resta in Git. |
| `docs/STMAA_OPERATIONAL_CHECKPOINT_P2_2026-12-01.md` | Riporta P2 PARTIAL, superato dalla chiusura registrata in PR #426. | Documento storico, non usare come stato corrente. |
| `docs/STMAA_AI_HANDOFF_2026-12-01.md` | Baseline e task non aggiornati al merge #426. | Sostituito come handoff corrente dal file 2 dicembre. |
| `docs/STMAA_RESIDUAL_WORK_REGISTER.md` | Snapshot 8 novembre, con attività e stati storici. | Registro storico; non governa il task corrente. |
| Audit Program Director Project file del 29 novembre | Riporta A08 NOT STARTED, mentre il repository registra A08 CLOSED tramite PR #404. | Disallineamento Project-level da riallineare; non riaprire A08 per questo motivo. |

### PR ancora aperte al momento del rebaseline

| PR | Stato | Trattamento |
|---|---|---|
| #419 — checkpoint P2 | OPEN | Superata dalla PR #426; non è il task operativo corrente. |
| #412 — evidenza A02-DEP-01 | OPEN | Contenuto da considerare rispetto alle successive PR #422/#423; non duplicare il closeout. |
| #403 — consolidamento A04–A07 in A08 | OPEN | A08 è stato successivamente chiuso/documentato; non integrare senza confronto. |
| #375 — evidenza PPO multi-seed | OPEN | Workstream di ricerca separato; non blocca P3 e resta deferito. |

Queste PR non autorizzano workstream paralleli. La loro chiusura o eventuale aggiornamento è una successiva attività di igiene del repository, non un prerequisito per P3.

---

## 7. Vincoli permanenti

- STMAA resta sperimentale/alpha, Paper-only e non dimostrato profittevole.
- Nessun Live Trading.
- Nessuna broker mutation o ordine durante P3.
- Nessuna modifica a `.env`, account Paper, runtime, modelli, caps, configurazioni protette o holdout.
- Nessun PPO training, tuning, retraining o attivazione holdout.
- Nessuna architettura multi-host/cloud e nessun refactor generale di BrokerExecutor.
- Nessun nuovo audit numerato o riapertura di audit chiusi senza trigger materiale.
- Riutilizzare test/evidenze validi; test mirati, mock/offline e un comando alla volta.
- Modifiche al repository solo su branch dedicato e PR; mai edit diretto su `main`.
- La protezione GitHub di `main` risulta disabilitata e non risultano ruleset: il processo PR-only resta quindi una regola operativa da rispettare, non un vincolo attualmente imposto dalle branch rules.
- Il merge richiede i controlli CI applicabili e l'autorizzazione prevista; non dichiarare un test, CI, merge o retest senza evidenza osservata.

**Prossima azione unica:** completare la review documentale P3.4, verificare README/Roadmap/handoff e sottoporre il runbook a PR con i controlli CI richiesti; non ripetere i test P3.1/P3.3 già validi.
