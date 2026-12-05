# STMAA — Roadmap operativa

**Versione:** 4.2 — checkpoint PPO NextGen N1 dopo PR #457 (5 dicembre 2026)  
**Repository:** `iFabbro/STMAA`  
**Baseline main aggiornata:** `3b5896696baa29f3f39fa0da0bc97fd90f0a223e` (merge PR #457)  
**Ultime PR merged rilevanti:** [#457 — PPO NextGen N1](https://github.com/iFabbro/STMAA/pull/457); sequenza precedente [#445–#454](https://github.com/iFabbro/STMAA/pulls?q=is%3Apr+is%3Amerged+445..454)  
**Documentazione tecnica primaria:** [README.md](README.md)  
**Handoff corrente:** [docs/STMAA_AI_HANDOFF_2026-12-02.md](docs/STMAA_AI_HANDOFF_2026-12-02.md)

Questa versione sostituisce la precedente roadmap operativa e i suoi aggiornamenti cumulativi. La cronologia precedente resta recuperabile tramite Git; non viene cancellata la storia delle decisioni o delle evidenze.

---

## 1. Baseline e stato effettivo

La baseline è stata ricostruita dal repository GitHub, non dedotta dalla data scritta nei vecchi documenti.

| Dato | Evidenza |
|---|---|
| Branch di riferimento | `main` |
| Commit main dopo PR #454 | `87c8722370f39ed2130ffd2bb8008349bf5566cd` |
| Ultimo merge rilevante | PR #454, 4 dicembre 2026 |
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
| P3 — Affidabilità operativa | **CLOSED — P3.1–P3.4 COMPLETE** | P3.4 runbook documentale merged tramite PR #437; limiti e rischi residui espliciti sotto. Nessuna validazione Paper implicata. |
| P4 — Validazione Paper controllata | **ACTIVE — P4.1 PASS; P4.2 BLOCKED** | Tentativo BUY AAPL del 4 dicembre interrotto fail-closed per quotazione/prezzo non valido prima della conferma di submission. La posizione Paper FILLED del 3 dicembre è preesistente e separata. Dettagli in `docs/P4_2_OPERATIONAL_PAPER_VALIDATION_2026-12-04.md`. |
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
| Gestione incidenti | **CLOSED — DOCUMENTED** | Runbook `docs/P3_4_INCIDENT_RUNBOOK.md` aggiunto e collegato al README tramite PR #437; copre stop/no-auto-resume, preservazione prove, stato locale/broker, failure mode, backup/restore, escalation e gate di ripresa. Nessuna verifica runtime reale implicata. |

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

### P3.4 — Incident runbook — CLOSED

**Deliverable:** [P3.4 — Incident Runbook](docs/P3_4_INCIDENT_RUNBOOK.md), aggiunto e collegato dal README tramite [PR #437](https://github.com/iFabbro/STMAA/pull/437). PR #437 è stata squash-merged il 3 dicembre 2026; merge commit `a2223112d239c1db1868b91f9f981a5d770b34e6`.

Copertura: condizioni di stop e divieto di ripresa automatica; preservazione di log, SQLite e broker state; distinzione tra stato locale e stato broker; dati stale/timeout; submission ambigue e partial fill; modello/manifest non verificabile; errori SQLite e process lock; backup/restore isolato; escalation e condizioni esplicite per la ripresa. Nessun alerting esterno, incident management distribuito o architettura multi-host è stato introdotto.

**CI PR #437:** quattro workflow completati con `success` sul PR head `139a46410295929d33a9b47cf473de1f095cb403`: CI, Secrets scan, Security Baseline e Security Static Analysis.

**Evidenza di restore riutilizzata:** `test_backup_restore_preserves_safety_state_and_sqlite_rows` in `src/tests/test_backup_restore.py` e gli altri test P3.1 su fixture/directory temporanee. Nessun restore del runtime reale è stato eseguito o autorizzato.

**Limiti:** nessun test locale ripetuto per P3.4; nessun accesso o mutazione broker; nessuna modifica a runtime, DB, modelli o configurazione. Restano non testati fault injection contro Alpaca reale, durabilità dello stop attraverso restart quando la persistenza DB fallisce e backup/restore su dati runtime reali/snapshot globale.

**Uscita P3:** P3.1–P3.4 chiusi nei rispettivi perimetri documentati. P3.4 è una chiusura documentale/operativa e non dimostra readiness per Live Trading o validazione Paper. P4 resta separata e non iniziata.
---

## 4. Fasi successive

### P4 — Validazione Paper controllata

P3 è chiusa. I gate mock/offline e il preflight read-only erano stati completati prima del pilot. Il primo test Paper controllato autorizzato, P4.1 — Paper Shadow Pilot, è stato eseguito il 3 dicembre 2026.

**P4.1 — Paper Shadow Pilot: PASS.** Il run `1c8605ff-30c4-4f51-8d5c-8d0de20197d8` è terminato regolarmente (`run.status=completed`) dopo la sessione operativa prevista di due ore. Sono state registrate 111 heartbeat, 111 shadow observations e 111 inferenze PPO, zero eventi STOP/ERROR, zero esposizione/ordini e SQLite integrity `ok`. I timestamp persistiti indicano 7.199,432719 secondi (0,567281 secondi sotto 7.200); lo scarto sub-secondo è riportato come dettaglio di misurazione, senza impatto sui controlli operativi superati. Dettagli: [P4.1 — Paper Shadow Pilot result](docs/P4_1_PAPER_SHADOW_PILOT_2026-12-03.md).

Non è autorizzato un rerun automatico. Un eventuale nuovo test Paper richiede una nuova autorizzazione esplicita con obiettivo, durata, operazioni ammesse e criteri di stop. Restano vietati Live Trading e broker mutations.

### P5 — Ricerca quantitativa PPO

Resta congelata. Nessun training, tuning, hyperparameter search o attivazione holdout. I risultati A04 mostrano sensibilità al seed e non dimostrano un edge economico robusto. Qualsiasi esperimento futuro richiede ipotesi, benchmark, costi, protocollo e criteri statistici definiti prima dell'esecuzione.

### PPO NextGen — workstream offline separato dal P5 legacy

**N1 — CLOSED — PASS WITH RESIDUAL RISKS**, tramite PR [#457](https://github.com/iFabbro/STMAA/pull/457), squash merge `3b5896696baa29f3f39fa0da0bc97fd90f0a223e`. CI PR-head `49487ec847c97cc1c1a99e0112ee27efe30b228e`: Ruff, Ubuntu, macOS ARM, macOS Intel, Secrets scan, Security Baseline e Security Static Analysis tutti `success`.

Il perimetro N1 comprende contratto provider-neutral, modelli e validatori canonici, calendario NYSE, disponibilità causale, allineamento multi-asset con stati espliciti e fail-closed, corporate actions causali, split normalization separata dai raw execution bars, artefatti canonici content-addressed e manifest di provenienza con versioni calendario/timezone.

**Limiti:** nessun provider esterno concreto integrato o verificato; copertura storica point-in-time, universo delisted e copertura upstream delle corporate actions restano `UNKNOWN`. Il completamento N1 non dimostra copertura/completeness del dataset, edge economico o redditività.

**Prossimo checkpoint approvato:** N2 — feature OHLCV e pattern numerici causali, senza training, broker/Paper access, holdout o modifiche al PPO legacy. P5 legacy resta FROZEN/DEFERRED e non viene riaperto.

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

**Prossima azione unica:** mantenere P4.2 in BLOCKED. Non eseguire preflight, accessi o operazioni broker. Un eventuale futuro test Paper potrà essere considerato solo dopo una nuova autorizzazione esplicita, separata e specifica dell'utente; la precedente autorizzazione one-shot è consumata. P4.1 resta PASS e non va ripetuto.


## P4.2 — Operational Paper Validation

**Stato:** BLOCKED — tentativo del 4 dicembre 2026 fermato dal controllo di quotazione/prezzo AAPL non valido; nessun BUY P4.2 confermato.

La definizione e i gate restano in `docs/P4_2_OPERATIONAL_PAPER_VALIDATION.md`. P4.2 non valuta redditività, qualità predittiva PPO, performance OOS o idoneità al Live Trading. Non autorizza Live Trading, training/tuning/retraining, modifiche ai limiti di rischio o una campagna multi-ordine.

### Preparazione tecnica completata — 3 dicembre 2026

Le PR [#441](https://github.com/iFabbro/STMAA/pull/441), [#442](https://github.com/iFabbro/STMAA/pull/442), [#443](https://github.com/iFabbro/STMAA/pull/443) e [#444](https://github.com/iFabbro/STMAA/pull/444) risultano integrate in `main`.

- `scripts/stmaa_paper_single_buy.py`: entry point P4.2; default dry-run con preflight read-only; submission solo con `--execute-paper-order`; un solo BUY LIMIT DAY, simbolo supportato, notional massimo USD 10.
- `BrokerExecutor.execute_single_buy()`: usa il normale percorso DAY, execution lock, Paper mutation guard, intent persistito e controlli di rischio esistenti; ordini aperti preesistenti e submission non risolte bloccano il percorso.
- PR #443: passa al broker executor l'universo ticker validato dalla configurazione effettiva, senza indebolire il gate corporate-action.
- PR #444: mantiene `delayed_sip` per il monitoraggio e usa quote IEX real-time per execution risk marks e limit-price inputs. Le soglie esistenti di freshness (300 s), tolleranza timestamp futuro (30 s) e spread restano invariate; quote IEX assente, invalida o non sufficientemente fresca = esecuzione bloccata.
- `scripts/alpaca_paper_state_readonly_reconcile.py`: percorso separato di riconciliazione read-only; non invia, cancella, sostituisce o chiude ordini e non modifica il file di stato.

La review statica dei percorsi e dei file su `main` è stata completata. Il CLI non è stato eseguito in questa preparazione; nessuna chiamata broker, submission, cancellazione o mutazione è stata effettuata. Le PR non modificano cap, sizing, soglie di rischio, configurazione protetta, modello, runtime o holdout.

### Esito del tentativo — 4 dicembre 2026

Il comando one-shot è stato avviato alle 08:25:56 CET con autorizzazione limitata a un BUY LIMIT DAY AAPL, massimo USD 10. Il preflight ha superato 5/5 controlli e il piano è stato prodotto; successivamente il percorso ha rifiutato la quotazione AAPL per bid/ask non validi o timestamp mancante e ha interrotto il calcolo dell'esposizione per prezzo recente assente/non valido sulla posizione AAPL. L'arresto è avvenuto prima della conferma di submission. P4.2 è quindi **BLOCKED**, non PASS e non BUY eseguito.

Lo snapshot Alpaca Paper read-only ha mostrato una posizione AAPL LONG derivante da un ordine BUY LIMIT già `FILLED` il 3 dicembre 2026 alle 19:52:52 UTC (quantità `0.028889209`, prezzo medio USD 346.102). È un evento preesistente e separato, non attribuito a P4.2. La posizione resta intatta.

La riconciliazione locale dedicata non è stata completata: lo script read-only disponibile accetta schema 1, mentre `logs/execution/broker_state.json` usa schema 2. Nessun workaround o modifica al file di stato è stato applicato. Le evidenze non includono una ricerca broker temporalmente filtrata per escludere in assoluto ogni ordine del 4 dicembre; si registra quindi l'arresto pre-submission osservato e lo snapshot disponibile, senza affermazioni più ampie.

**Decisione e vincoli:** l'autorizzazione singola P4.2 è consumata. Nessun retry, nuovo ordine, cancel, replace, SELL, close o liquidazione è autorizzato. Un eventuale test futuro richiede una nuova autorizzazione esplicita, separata e specifica. P4.1 resta PASS; P5 resta congelata. Report: [`docs/P4_2_OPERATIONAL_PAPER_VALIDATION_2026-12-04.md`](docs/P4_2_OPERATIONAL_PAPER_VALIDATION_2026-12-04.md).

### Sequenza tecnica PR #445–#454 — verificata su GitHub (3–4 dicembre 2026)

Tutte le PR #445–#454 risultano merged su `main`. Per ciascun PR head GitHub espone quattro workflow completati con `success`: **CI**, **Secrets scan**, **Security Baseline** e **Security Static Analysis** (40/40 workflow complessivi).

| PR | Modifica registrata |
|---|---|
| [#445](https://github.com/iFabbro/STMAA/pull/445) | Documenta il completamento della preparazione tecnica P4.2 e il successivo stato operativo BLOCKED. |
| [#446](https://github.com/iFabbro/STMAA/pull/446) | Stabilizza l'harness del test di concorrenza macOS Intel e registra il blocco P4.2, distinguendo la posizione FILLED del 3 dicembre dal tentativo del 4 dicembre. |
| [#447](https://github.com/iFabbro/STMAA/pull/447) | Migliora diagnosi e propagazione dei motivi di quote AAPL assenti/non valide; mantiene fail-closed e nessun fallback. |
| [#448](https://github.com/iFabbro/STMAA/pull/448) | Parametrizza i test di validazione quote e di eleggibilità execution sull'universo di sette simboli configurati. |
| [#449](https://github.com/iFabbro/STMAA/pull/449) | Verifica l'isolamento multi-symbol: quote mancanti o bid invalidi non contaminano gli altri simboli. |
| [#450](https://github.com/iFabbro/STMAA/pull/450) | Verifica che il feed execution richiesto sia esplicitamente IEX per tutti e sette i simboli. |
| [#451](https://github.com/iFabbro/STMAA/pull/451) | Accetta il drift di prezzo su una nuova quote IEX valida e aggiorna il quantity sizing prima della submission, mantenendo i gate esistenti. |
| [#452](https://github.com/iFabbro/STMAA/pull/452) | Supporta schema broker-state v1 e v2 nella riconciliazione read-only; versioni non valide restano fail-closed. |
| [#453](https://github.com/iFabbro/STMAA/pull/453) | Normalizza i prezzi BUY LIMIT agli incrementi Alpaca e ricalcola la quantità; non introduce retry o altre operazioni broker. |
| [#454](https://github.com/iFabbro/STMAA/pull/454) | Classifica i rifiuti HTTP 422 solo dopo riconciliazione per client_order_id; gli esiti ambigui mantengono l'intent irrisolto. |

Merge finale della sequenza: PR #454, commit `87c8722370f39ed2130ffd2bb8008349bf5566cd`. Nessuna di queste evidenze CI equivale a un test Paper end-to-end o a una nuova autorizzazione broker.

**Confini invariati:** P4.2 resta **BLOCKED** e l'autorizzazione one-shot è consumata. Nessun nuovo ordine, retry, cancel, replace, SELL, close, liquidazione, preflight o altra broker operation è autorizzato. Ogni futura operazione Paper richiede una nuova autorizzazione esplicita, separata e specifica. P4.1 resta PASS; P5 resta FROZEN/DEFERRED; A08 resta chiuso nel perimetro documentale con gap dichiarati.
