# STMAA — AI Handoff & Continuity

**Aggiornato:** 3 dicembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline main dopo PR #432:** `7d5edb69ef7abdf5870c54d71c945253c502c28a`  
**Ultima PR merged:** [#432 — P3.1 closeout e P3.2 next task](https://github.com/iFabbro/STMAA/pull/432)  
**Roadmap corrente:** [ROADMAP.md](../ROADMAP.md)

## 1. Stato corrente

- P1 — PPO distribution/load da clone pulito: **PASS**, evidenza in `docs/STMAA_CHECKPOINT_2026-12-01.md`.
- P2 — First-run onboarding: **CLOSED — PASS WITH RESIDUAL RISKS**, registrato dalla PR #426.
- P3 — Affidabilità operativa: **ACTIVE — P3.2 implementato su branch dedicato; PR/CI pending**.
- P4 — Validazione Paper controllata: non iniziata.
- P5 — Ricerca quantitativa PPO: congelata; nessun training/tuning/retraining.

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

## 3. Task attivo: P3.2 — Aggiornamento e rollback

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

### P3.2 — Update & rollback del checkout applicativo: evidenza raccolta

Perimetro:
- Riutilizzare l'installer PPO e i test di rollback del manifest esistenti; non riscriverli.
- Documentare aggiornamento/rollback del codice applicativo con commit noto, branch/checkout separato e installazione dipendenze dal lock file.
- Dimostrare la procedura in un clone temporaneo.
- Preservare `.env`, runtime, modelli e configurazione del checkout reale.
- Nessun auto-updater, nuova dipendenza o modifica al modello.

Criterio di uscita: procedura riproducibile, con identificazione del commit precedente e verifica del ripristino in clone isolato.

**Evidenza P3.2 del 3 dicembre 2026:** aggiunto il runbook `docs/P3_2_APPLICATION_UPDATE_ROLLBACK.md` e collegato dal README. L'utente ha dimostrato il checkout iniziale `ccd49ef27d735b6fc7cd17decb734760ad743efc`, l'aggiornamento a `7d5edb69ef7abdf5870c54d71c945253c502c28a` e il rollback al commit iniziale nel clone temporaneo `/tmp/STMAA-P3.2-validation`; la verifica finale ha restituito il commit iniziale e nessun output da `git status --short`.

La dimostrazione copre Git checkout update/rollback isolato. Non sono state installate dipendenze e non sono stati aggiornati/testati il checkout reale o il runtime. Nessuna modifica a `.env`, config, DB, logs, models, stato Paper o broker. La procedura documenta il riallineamento dipendenze dai lock file per le piattaforme supportate. I test PPO di rollback del manifest restano evidenza distinta e riutilizzata, non equivalgono al rollback del codice applicativo.

Branch: `p3-2-update-rollback-20261203`. Modifiche documentali: nuovo runbook P3.2, README, ROADMAP e questo handoff. PR #433 aperta: https://github.com/iFabbro/STMAA/pull/433. Head corrente al momento dell'apertura: `e1d42e43eba82f705bd6005da0daad934fc3313d`. Quattro workflow avviati e non ancora conclusi: CI, Security Baseline, Security Static Analysis e Secrets scan.

**Unica prossima azione:** verificare gli esiti dei quattro workflow sulla head corrente della PR #433. Non effettuare merge prima del completamento dei controlli richiesti e dell'autorizzazione prevista.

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

Usare `ROADMAP.md` versione 3.2 come riferimento operativo del prodotto e questo handoff per la continuità. Il vecchio handoff del 1 dicembre resta storico. Nessun test o controllo locale è stato eseguito durante questo rebaseline; sono state analizzate fonti GitHub, codice, test, documentazione e check CI già disponibili.
