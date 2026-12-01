# STMAA — Checkpoint operativo P2 First-Run Onboarding

**Data:** 1 dicembre 2026  
**Repository:** `iFabbro/STMAA`  
**Ultima milestone integrata:** PR #418, squash merge `fb0fac4464746fcc75ee2971a5c4d9bc9aac603d`  
**Clone operativo:** `~/Projects/STMAA-onboarding-check`  
**Piattaforma:** macOS 12.7.6 Intel x86_64; Conda `stmaa-intel`; Python 3.12.16; PyTorch 2.15.0; Stable-Baselines3 2.3.2.

## Stato

- **P1 — distribuzione PPO da clone pulito e caricamento checkpoint: PASS.** Release `ppo-v1.0.0` installata e verificata; `PPOAgent.load()` ha eseguito `stable_baselines3.PPO.load()`; lifecycle `ppo_initialized`, `model_discovered`, `model_loaded`, `model_validated`, `inference_available` tutti `True`. SHA-256 modello: `fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318`. Non ripetere installazione, load o inferenza senza modifica pertinente.
- **P2 — First-run onboarding: IN PROGRESS / PARTIAL.** Non risulta ancora completato l'intero percorso utente del README sul clone pulito.
- PR #418 è stata integrata con 9/9 controlli CI success; il merge è verificato sul commit sopra indicato.

## Obiettivo ed exit criterion P2

Completare una nuova installazione seguendo il percorso documentato nel README, senza interventi tecnici manuali non documentati. Verificare wizard `first_run.py`, diagnostica `doctor.py`, configurazione, feed e account nei limiti read-only previsti.

## Sequenza di ripresa

1. Verificare sul clone isolato branch, commit e working tree; non usare il checkout principale.
2. Seguire la sezione README **First-Run Setup**: eseguire `first_run.py` solo dopo aver verificato in sicurezza la presenza/assenza di `.env`. Non sovrascrivere un `.env` esistente e non stampare credenziali.
3. Eseguire `doctor.py` nel Conda env `stmaa-intel`, usando la procedura README. Riutilizzare i test mirati PR #416 già passati; non ripeterli.
4. Verificare configurazione e feed con controlli locali/read-only. L'eventuale accesso autenticato all'account Paper e i comandi `paper_preflight.py` / `trade.py --preflight-only` vanno trattati come attività separate: nessuna chiamata broker finché non è stata verificata la necessità e il perimetro di sola lettura.
5. Registrare risultati e residui; chiudere P2 solo se il criterio sopra è dimostrato.

## Vincoli non negoziabili

- Nessun Live Trading, ordine o altra broker mutation.
- Nessuna modifica a `.env` esistente, configurazioni protette, caps, runtime, modelli, account Paper o holdout.
- Nessun PPO training, tuning o retraining; nessuna ripetizione del test PPO già PASS.
- Nessun nuovo audit o ampliamento di scope.
- Modifiche documentali/codice solo su branch dedicato e PR; mai edit diretto su `main`.
- Un comando per volta, output mirato (30 righe preferite, 40 massimo).

## Stato al checkpoint

Il checkpoint registra la baseline e il prossimo passo, non dichiara P2 completato. Il primo controllo operativo richiesto è confermare che il clone isolato esista e che il suo working tree sia pulito, senza eseguire modifiche o comandi broker.
