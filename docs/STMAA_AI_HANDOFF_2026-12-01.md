# STMAA — AI Handoff & Continuity

**Aggiornato:** 1 dicembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline main di partenza per questo checkpoint:** `eb8bfcfac6dbbb0b00a339c037845b3ac3a3f75b` (dopo PR #417; PR #416 è inclusa nella storia precedente)

## Stato verificato

- PR #414 — distribuzione PPO: merged.
- PR #415 — documentazione release/installazione isolata: merged.
- PR #416 — diagnostica onboarding platform-aware: merged; merge commit `0d54eeabe8b6764892ffc0f4afd210bd2e26d9d0`.
- PR #416 modifica `doctor.py`, `src/tests/test_doctor.py` e `README.md`. Il body della PR riporta 10 test mirati passati e `git diff --check` passato. L'utente riferisce CI verde; non ripetere i controlli già superati.
- PR aperte rilevate: #412 (A02), #403 (A08), #375 (PPO multi-seed); nessuna è un task onboarding.

## Task attivo

**P2 — First-run onboarding: IN PROGRESS / PARTIAL.** Il clone pulito macOS Intel ha completato l'installazione della Release PPO e il caricamento SB3 attraverso `PPOAgent.load()`; lifecycle `model_loaded`, `model_validated` e `inference_available` tutti `True`. Questo chiude il residuo P1 della prova da clone pulito. Il criterio P2 resta: installazione da zero seguendo il README senza interventi tecnici manuali non documentati. Il flusso utente end-to-end (wizard, doctor e verifiche di configurazione/feed/account) non è ancora documentato come completato.

Il focus onboarding è la priorità operativa indicata dall'ultima istruzione esplicita dell'utente. Il residuo documentale P0 A02 (report originale e advisory mapping) resta aperto/deferito, non chiuso.

## Evidenze da non ripetere

- PR #416: 10 test mirati in `src/tests/test_doctor.py` e `git diff --check` riportati PASS nel body PR; CI dichiarata verde dall'utente.
- PR #414/#415: release PPO e installazione isolata.
- 1 dicembre 2026: installazione da clone pulito e caricamento effettivo SB3 PASS; dettagli in `docs/STMAA_CHECKPOINT_2026-12-01.md`. Non ripetere installazione o load senza modifica pertinente.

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


## Aggiornamento evidenze — 1 dicembre 2026

- Clone isolato: `~/Projects/STMAA-onboarding-check`, baseline `eb8bfcfac6dbbb0b00a339c037845b3ac3a3f75b`.
- macOS 12.7.6 Intel x86_64; Conda `stmaa-intel`; Python 3.12.16; PyTorch 2.15.0; SB3 2.3.2.
- Release PPO `ppo-v1.0.0` installata in `/tmp/stmaa-ppo-install.LjJjBV`; SHA-256 modello `fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318`; ZIP integrity PASS.
- Costruttore `PPOAgent(..., load_existing_model=True)` ha eseguito `PPOAgent.load()` → `PPO.load()` e validazione/inferenza deterministica: tutti i cinque flag lifecycle True.
- Nessun training, broker access/mutation, ordine o modifica a configurazioni/modelli protetti.
- P1 clean-clone distribution/load: PASS. P2 first-run onboarding: PARTIAL; continuare dal README senza ripetere i controlli PPO già superati.
- Checkpoint: [`docs/STMAA_CHECKPOINT_2026-12-01.md`](STMAA_CHECKPOINT_2026-12-01.md).
