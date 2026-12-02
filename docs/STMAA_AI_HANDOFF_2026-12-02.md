# STMAA — AI Handoff & Continuity

**Aggiornato:** 2 dicembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline main verificata:** `8c9b8c82fa9d8e80a7be0886271ef29e48c511dc`  
**Ultima PR merged:** [#426](https://github.com/iFabbro/STMAA/pull/426)  
**Roadmap corrente:** [ROADMAP.md](../ROADMAP.md)

## 1. Stato corrente

- P1 — PPO distribution/load da clone pulito: **PASS**, evidenza in `docs/STMAA_CHECKPOINT_2026-12-01.md`.
- P2 — First-run onboarding: **CLOSED — PASS WITH RESIDUAL RISKS**, registrato dalla PR #426.
- P3 — Affidabilità operativa: **ACTIVE — NEXT TASK**.
- P4 — Validazione Paper controllata: non iniziata.
- P5 — Ricerca quantitativa PPO: congelata; nessun training/tuning/retraining.

La PR #426 è stata merged il 1 dicembre 2026 con merge commit `8c9b8c82fa9d8e80a7be0886271ef29e48c511dc`. Sul PR head `7f03c499b0658049366ea5093ee34013c13a53d6` sono stati verificati nove check completati con success: test Ubuntu, macOS Intel e macOS ARM, Ruff, Gitleaks, dependency audit, Bandit e Semgrep. La modifica è documentale.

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

## 3. Task attivo: P3.1 — Backup & Restore

La nuova Roadmap 3.0 ha classificato gli scenari P3:

| Scenario | Stato |
|---|---|
| Backup/restore applicativo | **GAP — prossimo lavoro** |
| Update/rollback | PARTIAL: modello PPO coperto; procedura codice applicativo da documentare |
| Modello mancante/corrotto | Coperto da codice e test esistenti |
| Dati mancanti/stale | Coperto da codice e test mock |
| Timeout/risultati broker ambigui | Coperto nel perimetro mock/read-only; nessuna fault injection completa contro broker reale |
| Database/processi bloccati | PARTIAL: execution lock e recovery run orfane presenti; contesa SQLite e procedura operatore da verificare/documentare |
| Incident management | GAP: manca un runbook operativo unico |

### P3.1 — obiettivo

Dimostrare backup → restore in una directory temporanea, con manifest e hash, senza account Paper, broker calls o scritture sul runtime reale.

Elementi da valutare nel perimetro:
- broker state JSON, preservando unresolved/pending intents, liquidazioni e batch OPG;
- SQLite con copia coerente compatibile con transazioni/WAL;
- monitoring snapshot;
- manifest PPO attivo e generazione content-addressed, oppure reinstallazione verificabile dalla Release.

Escludere sempre `.env`, credenziali, token, lock file e temporanei. Non sovrascrivere destinazioni esistenti. Restore fallito o hash/schema non valido deve fallire senza lasciare un ripristino parziale utilizzabile.

**Unica prossima azione:** definire l'inventario preciso dei file di stato da preservare e il contratto backup/restore; poi implementazione minima e test su directory temporanee.

## 4. Evidenze da riutilizzare — non ripetere senza trigger

- P1: installazione da clone pulito e vero caricamento SB3 documentati in `docs/STMAA_CHECKPOINT_2026-12-01.md`.
- P2: First-Run, Doctor 12/12, Paper preflight 5/5 e limiti documentati in PR #426 e checkpoint 1 dicembre.
- PPO artifact: hash, manifest, contenuto verificato, lock, salvataggio atomico e rollback coperti da `src/tests/test_ppo_agent.py` e `src/tests/test_ppo_artifact_distribution.py`.
- Broker: unresolved submission, riconciliazione per client order ID, idempotenza e persistenza atomica coperti dai test execution/restart.
- SQLite/process: process identity, orphan recovery, transazioni e stop sticky coperti dai test logger/soak.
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

Usare `ROADMAP.md` versione 3.0 come riferimento operativo del prodotto e questo handoff per la continuità. Il vecchio handoff del 1 dicembre resta storico. Nessun test o controllo locale è stato eseguito durante questo rebaseline; sono state analizzate fonti GitHub, codice, test, documentazione e check CI già disponibili.
