# STMAA — Checkpoint onboarding e distribuzione PPO

**Data:** 1 dicembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline di partenza:** `main` — `eb8bfcfac6dbbb0b00a339c037845b3ac3a3f75b` (dopo PR #417)  
**Ambiente di verifica:** clone separato `~/Projects/STMAA-onboarding-check`, macOS 12.7.6 Intel x86_64; Conda env `stmaa-intel`; Python 3.12.16; PyTorch 2.15.0; Stable-Baselines3 2.3.2.

## Esito della verifica — P1 distribuzione PPO

**PASS — installazione da clone pulito e caricamento SB3 effettivo.**

La Release ufficiale `ppo-v1.0.0` è stata installata tramite `scripts/ppo_artifact_distribution.py install` in una directory temporanea, senza usare o modificare i modelli protetti del checkout principale.

- Directory temporanea: `/tmp/stmaa-ppo-install.LjJjBV`.
- Artefatto installato: `ppo_trading_model.fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318.zip`.
- SHA-256 dell'archivio: `fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318`, coincidente con `model_sha256` del runtime manifest.
- `artifact_file` coerente con il nome content-addressed; `contract_version=7`; `unzip -t` senza errori.
- La chiamata al costruttore `PPOAgent(..., model_path="/tmp/stmaa-ppo-install.LjJjBV/ppo_trading_model.zip", load_existing_model=True)` ha eseguito il vero percorso applicativo `PPOAgent.load()` e `stable_baselines3.PPO.load()`.

Output osservato:

```text
LIFECYCLE: {
  'ppo_initialized': True,
  'model_discovered': True,
  'model_loaded': True,
  'model_validated': True,
  'inference_available': True
}
```

La validazione applicativa ha controllato le shape attese per 7 ticker (osservazione 43, azione 7), i limiti azione [-1, 1], timestep di training positivi e una chiamata `predict(deterministic=True)` su osservazione zero con output finito e di shape corretta.

**Perimetro:** nessun training/retraining, nessuna connessione o mutazione broker, nessun ordine, nessuna modifica a `.env`, configurazioni protette, caps, runtime o modelli del checkout principale. La prova dimostra caricamento e inferenza deterministica di base; non dimostra prestazioni, robustezza su dati di mercato o readiness operativa.

## Stato P2 — First-run onboarding

**CLOSED — PASS WITH RESIDUAL RISKS (1 dicembre 2026, PR #425).**

Criterio di uscita: installazione da zero seguendo il README senza interventi tecnici manuali non documentati.

Evidenze:
- First-run wizard eseguito in root temporanea con `python first_run.py --root /tmp/stmaa-first-run.3BrmEZ`: creato `.env` con permessi `600`; nessun valore credenziale mostrato; il secondo avvio ha rifiutato di sovrascrivere il file esistente.
- Doctor sul clone isolato macOS Intel: `PASS 12/12`, zero warning, zero failure; Conda `stmaa-intel`, Python 3.12.16, configurazione Paper e dipendenze rilevate.
- Paper preflight: `PASS 5/5`, read-only; autenticazione Paper, snapshot account/posizioni e assenza ordini aperti verificati; `broker_mutations=0`, `local_writes=0`.
- Il bootstrap Paper non è stato ripetuto perché il relativo file di stato era già presente; il README prescrive di saltarlo in tale condizione.
- PR #425 aggiunge al README i comandi Intel corretti per First-Run e Paper preflight. I quattro workflow CI/security sono terminati tutti in success; merge commit `c93f2cda95ae6bdd73a887c2d6a25d5d71c8da9a`.

**Residui:** il clone conteneva già `.env`, quindi il wizard è stato testato separatamente in una root temporanea, mentre Doctor e Paper preflight sono stati verificati sul clone. Non viene dichiarato un feed test indipendente, poiché il README non definisce un comando separato per tale verifica in questo flusso. Nessuna broker mutation, ordine, scrittura locale o operazione Live.

## Prossimo passo

P2 è chiuso. Il prossimo task approvato è P3 — Affidabilità operativa, secondo la Roadmap. Non ripetere l'installazione PPO, il wizard, Doctor o Paper preflight senza un trigger concreto. Mantenere il perimetro read-only/mock-first; qualsiasi accesso autenticato all'account Paper resta subordinato alle autorizzazioni già definite.

## Vincoli

- Nessun Live Trading e nessuna broker mutation.
- Nessun PPO training, tuning o retraining.
- Non modificare `.env`, configurazioni protette, caps, runtime, modelli o holdout.
- Nessun edit diretto su `main`; documentazione tramite branch e PR.
- Un comando alla volta, output mirato, nessuna ripetizione di test validi.
