# STMAA — AI Handoff & Continuity

**Aggiornato:** 1 dicembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline main:** `0d54eeabe8b6764892ffc0f4afd210bd2e26d9d0` (merge PR #416)

## Stato verificato

- PR #414 — distribuzione PPO: merged.
- PR #415 — documentazione release/installazione isolata: merged.
- PR #416 — diagnostica onboarding platform-aware: merged; merge commit `0d54eeabe8b6764892ffc0f4afd210bd2e26d9d0`.
- PR #416 modifica `doctor.py`, `src/tests/test_doctor.py` e `README.md`. Il body della PR riporta 10 test mirati passati e `git diff --check` passato. L'utente riferisce CI verde; non ripetere i controlli già superati.
- PR aperte rilevate: #412 (A02), #403 (A08), #375 (PPO multi-seed); nessuna è un task onboarding.

## Task attivo

**P2 — First-run onboarding.** Prossimo passo: validazione end-to-end da un clone realmente pulito, seguendo il README e il percorso platform-specific. Criterio di uscita: installazione da zero completata senza interventi tecnici manuali non documentati. La verifica da clone pulito del package PPO, residuo P1 della Roadmap, va coperta come prerequisito del flusso.

Il focus onboarding è la priorità operativa indicata dall'ultima istruzione esplicita dell'utente. Il residuo documentale P0 A02 (report originale e advisory mapping) resta aperto/deferito, non chiuso.

## Evidenze da non ripetere

- PR #416: 10 test mirati in `src/tests/test_doctor.py` e `git diff --check` riportati PASS nel body PR; CI dichiarata verde dall'utente.
- PR #414/#415: release PPO e installazione isolata già documentate. La prova da clone pulito non risulta eseguita.

## Vincoli

- Modifiche solo su branch dedicato e PR; mai modificare direttamente `main`.
- Paper-only, fail-closed; nessuna broker mutation, nessun Live Trading.
- Non modificare `.env`, runtime, modelli, caps, configurazione protetta, account Paper o holdout.
- Nessun PPO tuning/retraining e nessuna attivazione holdout.
- Un comando alla volta, output mirato; riutilizzare evidenze valide e non ripetere test senza trigger.
- Non dichiarare test, CI, merge o persistenza senza riscontro effettivo.

## Fonti

- [PR #414](https://github.com/iFabbro/STMAA/pull/414)
- [PR #415](https://github.com/iFabbro/STMAA/pull/415)
- [PR #416](https://github.com/iFabbro/STMAA/pull/416)
- [ROADMAP.md](../ROADMAP.md)
- [README.md](../README.md)
