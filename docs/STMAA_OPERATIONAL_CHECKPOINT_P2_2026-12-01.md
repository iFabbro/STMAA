# STMAA — Checkpoint operativo: onboarding utente

**Data:** 1 dicembre 2026  
**Task attivo:** P2 — First-run onboarding (PARTIAL / IN PROGRESS)  
**P1:** distribuzione PPO da clone pulito e caricamento applicativo — PASS, chiuso.

## Stato decisionale

- P1 è chiuso: installazione della release `ppo-v1.0.0` dal clone isolato e caricamento reale tramite `PPOAgent.load()` / `stable_baselines3.PPO.load()`, validazione e inferenza deterministica documentate nel checkpoint `docs/STMAA_CHECKPOINT_2026-12-01.md`.
- P2 resta **PARTIAL**. Non è stato registrato il completamento end-to-end del wizard `first_run.py`, del ciclo completo `doctor.py` e delle verifiche di configurazione/feed/account nel flusso README.
- Criterio di uscita P2: completare l'installazione da zero seguendo il README senza interventi tecnici manuali non documentati.
- Il checkpoint di P1 è evidenza riutilizzabile: non ripetere installazione, caricamento PPO o test già PASS senza un trigger concreto.

## Prossima azione approvata

Riprendere sul clone isolato `~/Projects/STMAA-onboarding-check` il flusso utente dal README, identificando e verificando esclusivamente gli step P2 non ancora coperti. Proseguire con una singola azione/comando per volta e output mirato.

## Perimetro e restrizioni

- Read-only/mock-first; qualsiasi accesso autenticato all'account Paper rimane soggetto alle autorizzazioni già definite.
- Nessuna broker mutation, ordine, Live Trading o holdout.
- Nessun PPO training, tuning o retraining.
- Non modificare `.env`, runtime, modelli, cap, configurazione protetta o holdout.
- Non ripetere verifiche valide e non estendere il task ad audit o refactoring non necessari.
- Modifiche al repository solo via branch e PR, mai direttamente su `main`.

## Sequenza dopo P2

Dopo il soddisfacimento del criterio P2, procedere al P3 — affidabilità operativa — seguendo la roadmap già approvata. Non aprire workstream paralleli.

## Fonti

- `docs/STMAA_CHECKPOINT_2026-12-01.md` — evidenza P1 e stato P2.
- `docs/STMAA_AI_HANDOFF_2026-12-01.md` — handoff operativo.
- `ROADMAP.md` — roadmap e criteri P2/P3.
