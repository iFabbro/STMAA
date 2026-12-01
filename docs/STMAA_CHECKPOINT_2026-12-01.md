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

## Stato P2 — First-run onboarding utente

**PARTIAL — non chiuso.**

La prova sopra completa il prerequisito P1 della distribuzione PPO da clone pulito e verifica il caricamento del checkpoint nel percorso Intel. Non dimostra ancora il completamento end-to-end dell'installazione utente.

Il criterio P2 resta quello della Roadmap: installazione da zero seguendo il README, senza interventi tecnici manuali non documentati. Nel perimetro di questa sessione non sono stati registrati come completati l'intero wizard `first_run.py`, il ciclo completo `doctor.py` sul clone pulito e tutte le verifiche di configurazione/feed/account previste dal flusso. Non inferire PASS da verifiche svolte in checkout o sessioni precedenti.

## Prossimo passo

Riprendere il flusso P2 dal punto successivo del README sullo stesso clone isolato, verificando solo gli step ancora non coperti e senza ripetere l'installazione PPO o i test già PASS. Mantenere il perimetro read-only/mock-first; qualsiasi accesso autenticato all'account Paper resta subordinato alle autorizzazioni già definite.

## Vincoli

- Nessun Live Trading e nessuna broker mutation.
- Nessun PPO training, tuning o retraining.
- Non modificare `.env`, configurazioni protette, caps, runtime, modelli o holdout.
- Nessun edit diretto su `main`; documentazione tramite branch e PR.
- Un comando alla volta, output mirato, nessuna ripetizione di test validi.
