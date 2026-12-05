# STMAA — AI Handoff & Continuity

**Aggiornato:** 5 dicembre 2026 — PR #457 merged; N1 PPO NextGen chiuso con rischi residui  
**Repository:** `iFabbro/STMAA`  
**Baseline main corrente:** `3b5896696baa29f3f39fa0da0bc97fd90f0a223e`  
**Ultima PR merged:** [#457 — complete N1 alignment and provenance foundations](https://github.com/iFabbro/STMAA/pull/457)  
**Roadmap corrente:** [ROADMAP.md](../ROADMAP.md)

## 1. Stato corrente

- P1 — PPO distribution/load da clone pulito: **PASS**, evidenza in `docs/STMAA_CHECKPOINT_2026-12-01.md`.
- P2 — First-run onboarding: **CLOSED — PASS WITH RESIDUAL RISKS**, registrato dalla PR #426.
- P3 — Affidabilità operativa: **CLOSED — P3.1–P3.4 COMPLETE** nei rispettivi perimetri documentati. P3.4 è stato integrato tramite PR #437; i limiti e i rischi residui restano espliciti nella Roadmap e nel runbook. La chiusura P3 non equivale a validazione Paper o autorizzazione broker.
- P4 — Validazione Paper controllata: **ACTIVE — P4.1 PASS; P4.2 BLOCKED**. Il tentativo BUY AAPL del 4 dicembre è stato arrestato prima della conferma di submission per quotazione/prezzo AAPL non valido. La posizione Paper FILLED del 3 dicembre è preesistente e resta separata.
- P5 — Ricerca quantitativa PPO: congelata; nessun training/tuning/retraining.
- PPO NextGen — workstream offline separato: **N1 CLOSED — PASS WITH RESIDUAL RISKS** tramite PR #457; N2 è il prossimo task approvato. Nessun provider concreto o copertura storica upstream è stato verificato; i relativi campi restano `UNKNOWN`.

### P4.1 — Paper Shadow Pilot (3 dicembre 2026)

- Run ID: `1c8605ff-30c4-4f51-8d5c-8d0de20197d8`; DB locale: `logs/p4_shadow_pilot_20261203.sqlite` (non versionato).
- Autorizzazione: 2 ore, intervallo 60 s, Alpaca Paper read-only, order submission disabled, nessun ordine/mutazione.
- Evidenza: 224 eventi; 111 heartbeat, 111 shadow observations e 111 inferenze PPO; gap massimo 67,95 s e nessun gap oltre 120 s; zero STOP/ERROR; health safe; esposizione e ordini zero; SQLite integrity `ok`.
- Durata dai timestamp: 7.199,432719 s; differenza di 0,567281 s rispetto ai 7.200 s nominali. Il run è terminato regolarmente e tutti i controlli previsti risultano superati. Esito complessivo P4.1: **PASS**.
- Nessun rerun automatico. Qualsiasi nuovo test Paper richiede una nuova autorizzazione esplicita. Report: [`docs/P4_1_PAPER_SHADOW_PILOT_2026-12-03.md`](P4_1_PAPER_SHADOW_PILOT_2026-12-03.md).

La PR #426 aveva chiuso P2. Successivamente, la PR #431 ha chiuso P3.1: merge squash del 2 dicembre 2026, commit `b831c7be904a9493e9bc00e162f876bfb8746913`. Sul PR head `b6894cb4df80140bd87e8ba97082a424d0990d5d` sono stati verificati quattro workflow completati con success: CI, Secrets scan, Security Baseline e Security Static Analysis.

## 2. Baseline repository

L'inventario GitHub sulla baseline main comprende 276 file tracciati, 76 file Python applicativi e 139 file Python di test.

Aree principali:
- entry point e onboarding: `first_run.py`, `doctor.py`, `paper_preflight.py`, `paper_state_bootstrap.py`, `trade.py`, `train.py`, `hub.py`;
- agenti/PPO e shadow pipeline;
- feed, contratti dati, feature engineering e dataset provenance;
- strategia, risk overlay ed execution DAY/OPG;
- broker state, SQLite, monitoring e Paper soak;
- dashboard locale read-only;
- backtest, benchmark, walk-forward e research governance.

## 3. P3 — Stato e task successivo

P3.1 — Backup & Restore è **CLOSED nel perimetro isolato** tramite [PR #431](https://github.com/iFabbro/STMAA/pull/431).

Deliverable P3.1:
- `src/utils/backup_restore.py`: modulo isolato di backup/restore.
- `src/tests/test_backup_restore.py`: 13 test mirati su fixture e directory temporanee; esito locale osservato: **13 passed**.
- `docs/P3_1_BACKUP_RESTORE_CONTRACT.md`: contratto, schema supportato, limiti e condizioni fail-closed.
- CI PR #431: 4 workflow completati con success sul PR head.

Limiti P3.1 da preservare:
- Nessun backup o restore è stato eseguito sui dati runtime reali.
- La quiescenza usa attestazione operatore e controllo best-effort dei processi noti; non prova una quiescenza globale né una snapshot atomica cross-file.
- Il restore non avvia il trading loop e non autorizza operazioni broker; eventuale ripresa richiede preflight/reconciliation read-only separati.
- Nessun broker access, ordine, mutazione Paper o Live Trading.

### P3.2 — Update & rollback del checkout applicativo — CLOSED

PR [#433](https://github.com/iFabbro/STMAA/pull/433) merged il 3 dicembre 2026. Merge commit: `1cd852b248c2a0ba9babc90500f5c0ef82e0f639`; PR head integrata: `67d572af151674f7c21b5133838a0da937147e56`. L'utente ha confermato che tutti i controlli richiesti erano verdi prima del merge; GitHub ha confermato la PR come merged.

Deliverable:
- `docs/P3_2_APPLICATION_UPDATE_ROLLBACK.md`: runbook applicativo.
- README aggiornato e collegato al runbook.
- ROADMAP e handoff aggiornati per la continuità.

Evidenza: clone temporaneo `/tmp/STMAA-P3.2-validation`, checkout iniziale `ccd49ef27d735b6fc7cd17decb734760ad743efc`, aggiornamento a `7d5edb69ef7abdf5870c54d71c945253c502c28a`, rollback al commit iniziale; verifica finale con HEAD sul commit iniziale e `git status --short` vuoto.

Limiti: nessuna installazione dipendenze e nessun update/rollback sul checkout reale; entrambi NOT TESTED. Nessuna modifica a `.env`, runtime, DB, log, modelli, configurazione o stato Paper/broker. Nessun auto-updater, nuova dipendenza o modifica al modello. Il rollback PPO del runtime manifest resta una prova distinta dal rollback Git applicativo.

**Esito P3.2:** PASS limitato alla procedura documentata e dimostrazione Git in clone isolato; non estendere il risultato a dipendenze o runtime reale.

### P3.3 — Recovery e failure handling già implementati — CLOSED — PASS WITH RESIDUAL RISKS

La matrice P3.3 è completa per i cinque scenari approvati. Nessun gap bloccante resta nel perimetro mock/offline/read-only. La Roadmap contiene la matrice dettagliata e i limiti.

Evidenze principali:
- Modello/manifest: `src/tests/test_ppo_agent.py` e `src/tests/test_ppo_artifact_distribution.py`.
- Dati stale/mancanti e timeout: `tests/test_alpaca_feed_retry.py`, `src/tests/test_broker_executor.py`, `src/tests/test_combined_risk_failure_scenarios.py`, `tests/test_paper_soak_production_provider.py`.
- Submission ambigua, partial fill e restart reconciliation: `src/tests/test_restart_order_reconciliation.py`, `src/tests/test_broker_executor.py`; nessuna fault injection contro Alpaca reale.
- Process identity/orphan recovery: `src/tests/test_run_lifecycle.py`, `tests/test_paper_soak_restart_recovery.py`.
- SQLite contention: PR [#435](https://github.com/iFabbro/STMAA/pull/435), merge `8f9c232b0e52cbcdb7067d66773d706e00554295`; test `test_db_connection_rolls_back_on_commit_lock_contention` su DB temporaneo. Quattro workflow CI sul PR head `bb8bb608b258b9327877659a76a407ffc1e69397` tutti `success`. Nessun pytest locale eseguito in questa verifica.
- Stop sticky/evidence persistence: `tests/test_paper_soak_stop_controller.py` e `tests/test_paper_soak_restart_recovery.py`; latch sticky e restore dal log coperti. Se la persistenza fallisce, il latch resta in memoria; la durabilità attraverso un successivo riavvio non è dimostrata.

Limiti residui: fault injection broker reale e persistenza dello stop attraverso un riavvio con DB indisponibile sono **NOT TESTED**. Non bloccano P3.3 nel perimetro approvato. Il runbook operativo unificato resta P3.4.

**Stato P3:** P3.1–P3.4 chiusi nei rispettivi perimetri documentati. Il task corrente è P4.2 — Operational Paper Validation; la preparazione tecnica è completata, ma l'autorizzazione e l'esecuzione restano pendenti.

### P3.4 — Incident Runbook — CLOSED

Deliverable: [`docs/P3_4_INCIDENT_RUNBOOK.md`](P3_4_INCIDENT_RUNBOOK.md), aggiunto e collegato dal README tramite [PR #437](https://github.com/iFabbro/STMAA/pull/437). PR #437 è stata squash-merged il 3 dicembre 2026; merge commit `a2223112d239c1db1868b91f9f981a5d770b34e6`.

Copertura: condizioni di stop/no-auto-resume; conservazione di log, SQLite e broker state; distinzione stato locale/broker; dati stale e timeout; submission ambigue e partial fill; modello/manifest non verificabile; errori SQLite e process lock; backup/restore isolato; escalation e condizioni per la ripresa.

CI sul PR head `139a46410295929d33a9b47cf473de1f095cb403`: CI, Secrets scan, Security Baseline e Security Static Analysis completati con `success`.

Evidenza restore riutilizzata: `test_backup_restore_preserves_safety_state_and_sqlite_rows` e gli altri test P3.1 in `src/tests/test_backup_restore.py`, eseguiti su fixture/directory temporanee. Nessun test locale è stato ripetuto per P3.4; nessun restore runtime reale, broker access o broker mutation è stato eseguito.

Limiti residui da preservare:
- fault injection contro Alpaca reale: **NOT TESTED**;
- durabilità dello stop attraverso restart quando la persistenza DB fallisce: **NOT TESTED**;
- backup/restore su dati runtime reali o snapshot globale cross-file: **NOT TESTED**;
- nessun alerting esterno, incident management distribuito o architettura multi-host.

**Esito P3:** P3.1–P3.4 chiusi nei rispettivi perimetri documentati. Questo non certifica STMAA, non dimostra readiness per Live Trading e non autorizza operazioni broker.
## 4. Evidenze da riutilizzare — non ripetere senza trigger

- P1: installazione da clone pulito e vero caricamento SB3 documentati in `docs/STMAA_CHECKPOINT_2026-12-01.md`.
- P2: First-Run, Doctor 12/12, Paper preflight 5/5 e limiti documentati in PR #426 e checkpoint 1 dicembre.
- PPO artifact: hash, manifest, contenuto verificato, lock, salvataggio atomico e rollback coperti da `src/tests/test_ppo_agent.py` e `src/tests/test_ppo_artifact_distribution.py`.
- Broker: unresolved submission, riconciliazione per client order ID, idempotenza e persistenza atomica coperti dai test execution/restart.
- SQLite/process: process identity, orphan recovery, transazioni e stop sticky coperti dai test logger/soak; contesa SQLite su commit coperta dalla regressione PR #435 e dai quattro workflow CI verdi.
- Feed: retry limitati, deadline, dati mancanti/stale e quote non valide coperti dai test feed/freshness.

La Roadmap registra due run A07 distinti: il report storico `6c538292-6ddf-497c-be8f-1a929b3f1911` fallì dopo circa 29h21; il run successivo `8b6f062e-472f-4e3b-88d9-b692763c61a5` raggiunse 48 ore ma il report automatico rimase INCOMPLETE per coverage. Non ripetere il soak automaticamente e non sovrascrivere il report storico.

## 5. Disallineamenti da ricordare

- La vecchia Roadmap aveva header alla baseline PR #425, benché main fosse già al merge #426; la sezione P1 era in conflitto con il checkpoint P1 PASS.
- `docs/STMAA_OPERATIONAL_CHECKPOINT_P2_2026-12-01.md` riporta ancora P2 PARTIAL: è storico e superato da PR #426.
- `docs/STMAA_RESIDUAL_WORK_REGISTER.md` è uno snapshot dell'8 novembre, non il registro operativo corrente.
- Il Project Audit Program Director del 29 novembre riporta A08 NOT STARTED, mentre il repository registra A08 CLOSED tramite PR #404. Non riaprire A08 per questo disallineamento; il documento Project-level va riallineato separatamente.
- PR aperte rilevate: #419 (checkpoint P2 superato), #412 (closeout A02 successivamente documentato), #403 (consolidamento A08 successivo alla chiusura), #375 (ricerca PPO multi-seed separata). Non sono prerequisiti P3.

GitHub riporta `main.protected=false` e nessun ruleset: rispettare comunque il processo PR-only. Il fatto che la protezione non sia configurata non autorizza commit diretti su main.

## 6. Vincoli permanenti

- No Live Trading, no broker mutation, no ordini.
- No accesso al broker durante P3.1.
- Non modificare `.env`, account Paper, runtime, modelli, caps, configurazioni protette o holdout.
- No PPO training/tuning/retraining e no holdout activation.
- No refactor generale BrokerExecutor, no multi-host/cloud.
- Test mock/offline e directory temporanee; un comando alla volta e output mirato.
- Modifiche solo su branch dedicato e PR; mai edit diretto su `main`.
- Non dichiarare test, CI, merge o persistenza senza evidenza osservata.

## 7. Continuità

Usare `ROADMAP.md` versione 4.1 come riferimento operativo del prodotto e questo handoff per la continuità. Il baseline GitHub corrente è il merge commit PR #454 `87c8722370f39ed2130ffd2bb8008349bf5566cd`.

**Stato corrente P4:** P4.1 — Paper Shadow Pilot è **PASS** e non va ripetuto. P4.2 — Operational Paper Validation è **BLOCKED** per quotazione/prezzo AAPL non valido durante il tentativo del 4 dicembre. L'autorizzazione singola è consumata: nessun retry, nuovo ordine, cancel, replace, SELL, close o liquidazione è autorizzato. La posizione Paper del 3 dicembre è separata e resta intatta. Nessun Live Trading o holdout activation.

Questo aggiornamento è documentale: non sono stati eseguiti nuovi test locali o controlli runtime. I dati P4.1 derivano dal monitor finale e dalla verifica read-only SQLite forniti per il run.


## 8. P4.2 — preparazione tecnica e successivo tentativo (3–4 dicembre 2026)

Le PR [#441](https://github.com/iFabbro/STMAA/pull/441), [#442](https://github.com/iFabbro/STMAA/pull/442), [#443](https://github.com/iFabbro/STMAA/pull/443) e [#444](https://github.com/iFabbro/STMAA/pull/444) risultano integrate in `main`.

- Entry point: `scripts/stmaa_paper_single_buy.py`; default dry-run/preflight read-only; submission solo con `--execute-paper-order`.
- Limiti: un BUY LIMIT DAY, simbolo supportato, notional massimo USD 10; nessun SELL, cancel, replace, close, retry o trading loop.
- PR #443 passa l'universo ticker validato al broker executor.
- PR #444 usa IEX real-time per execution risk marks e limit-price inputs; `delayed_sip` resta feed di monitoraggio. I gate di freshness/spread non sono stati allentati; quote IEX non valida/fresca = fail-closed.
- Riconciliazione: `scripts/alpaca_paper_state_readonly_reconcile.py`, read-only e senza scritture sullo stato persistito.
- Review statica effettuata sui file GitHub `main`; nessuna esecuzione del CLI, chiamata broker, submission, cancel o mutazione durante la preparazione.

**Esito aggiornato al 4 dicembre:** il tentativo autorizzato è stato avviato alle 08:25:56 CET per un solo BUY LIMIT DAY AAPL, massimo USD 10. Preflight 5/5 PASS; dopo la generazione del piano, il percorso ha rifiutato la quotazione AAPL per bid/ask non validi o timestamp mancante e ha interrotto il calcolo dell'esposizione per prezzo recente assente/non valido sulla posizione AAPL. L'arresto è avvenuto prima della conferma di submission. P4.2 è **BLOCKED**, non PASS.

**Provenienza preparazione:** PR #442–#444 risultano integrate; la preparazione tecnica statica non costituiva prova end-to-end. Il tentativo operativo e lo snapshot read-only del 4 dicembre sono registrati nel report P4.2 del 4 dicembre.

## 9. P4.2 — blocco operativo e posizione Paper preesistente (4 dicembre 2026)

- Tentativo: comando stmaa_paper_single_buy.py per AAPL BUY LIMIT DAY, massimo USD 10, avviato alle 08:25:56 CET.
- Preflight 5/5 PASS; piano BUY LIMIT DAY AAPL, massimo USD 10.
- Errore quote: Invalid latest quote for AAPL: quote has invalid bid/ask or missing timestamp; errore successivo: Cannot safely calculate exposure: missing or invalid recent price for held position AAPL. Il percorso si è fermato prima della conferma di submission.
- Snapshot Alpaca Paper read-only: ordine BUY LIMIT AAPL già FILLED il 3 dicembre alle 19:52:52 UTC; quantità 0.028889209, prezzo medio USD 346.102; posizione LONG ancora aperta, market value USD 10.005489. Questo ordine/posizione è preesistente e non è un risultato P4.2.
- Riconciliazione locale: helper read-only incompatibile con schema 2 del broker state (accetta solo schema 1); nessun workaround o modifica al file persistito. Le mappe submission locali risultavano vuote.
- Limite epistemico: non è stata eseguita una ricerca broker temporalmente filtrata per escludere in assoluto qualsiasi ordine del 4 dicembre. La registrazione attesta il blocco pre-submission osservato e lo snapshot disponibile, senza estendere la conclusione oltre le prove.
- Sicurezza: autorizzazione singola consumata. Nessun retry, ordine ulteriore, cancel, replace, SELL, close o liquidazione autorizzato. Un eventuale nuovo test richiede autorizzazione esplicita separata.
- Nessuna modifica a .env, configurazione, cap, modello, runtime o stato broker.

Report dettagliato: docs/P4_2_OPERATIONAL_PAPER_VALIDATION_2026-12-04.md.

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

## 10. PPO NextGen — N1 closeout (5 dicembre 2026)

PR [#457](https://github.com/iFabbro/STMAA/pull/457) è stata squash-merged su `main` con commit `3b5896696baa29f3f39fa0da0bc97fd90f0a223e`; PR head `49487ec847c97cc1c1a99e0112ee27efe30b228e`. CI run `47532059080`: Ruff, Ubuntu, macOS ARM e macOS Intel `success`; Secrets scan, Security Baseline e Security Static Analysis `success`.

N1 è **CLOSED — PASS WITH RESIDUAL RISKS**: contratto provider-neutral; modelli/validatori canonici; calendario NYSE e sequenza sessioni; allineamento multi-asset e missing-session esplicito fail-closed; filtri causali di disponibilità e corporate actions; split normalization causale senza alterare i raw execution bars; serializzazione canonica content-addressed e manifest v2 con lineage e versioni calendario/timezone.

**Limiti non chiusi da PR #457:** nessuna integrazione concreta di provider esterno; copertura storica point-in-time/delisted e completezza upstream delle corporate actions non verificate; raw payload row count e coperture non dimostrate restano `UNKNOWN`. Nessuna affermazione di dataset completo o assenza di survivorship bias.

**Prossimo task approvato:** N2 — feature OHLCV e pattern numerici causali. Restano esclusi training, tuning, broker/Paper access, holdout activation e modifiche al PPO legacy. P5 legacy rimane FROZEN/DEFERRED.
