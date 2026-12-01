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


## Aggiornamento evidenze — 1 dicembre 2026 (P2 clean-clone)

**Esiti verificati sul clone isolato** `~/Projects/STMAA-onboarding-check`, baseline `eb8bfcfac6dbbb0b00a339c037845b3ac3a3f75b`:

- **Wizard first-run: PASS.** `uv run python first_run.py` ha creato il nuovo `.env` con input credenziali mascherato e permessi restrittivi; il wizard non ha contattato Alpaca.
- **Doctor: PASS 12/12.** Eseguito nell'ambiente Conda `stmaa-intel`; zero warning e zero failure. La procedura di attivazione Conda è documentata nel README per macOS Intel.
- **Account Paper e riconciliazione: PASS 5/5.** Dopo il primo preflight 4/5 (unico blocco: file locale `logs/execution/broker_state.json` assente), è stata eseguita l'inizializzazione controllata tramite `BrokerExecutor.get_account_status()`: account `active`, identità verificata e stato locale creato. Il successivo `paper_preflight.py` ha superato tutti i cinque controlli: autenticazione/identità, disponibilità account, snapshot posizioni, ordini aperti/cap di 1.000 USD e riconciliazione locale.
- Snapshot broker osservato: equity/cash 100.000 USD; zero posizioni, zero ordini aperti, gross exposure 0 USD; cap conforme.
- La chiamata di inizializzazione ha eseguito una lettura account Paper e una scrittura locale dello stato. Il preflight finale ha riportato `broker_mutations=0` e `local_writes=0`. Nessun ordine o ciclo di trading avviato.

**P2 resta PARTIAL, non chiuso.** Le verifiche wizard, doctor e account/preflight sono PASS. Non è ancora stata eseguita una richiesta effettiva di market data tramite `AlpacaFeed`; la sola inizializzazione del client non dimostra la raggiungibilità o validità del feed. Il prossimo passo circoscritto è identificare ed eseguire un controllo market-data read-only, limitato e documentato, senza ordini né modifiche a configurazioni protette. Solo dopo si rivaluta il criterio P2 end-to-end.

**Vincoli mantenuti:** nessun Live Trading, ordine o altra broker mutation; nessun PPO training/tuning; nessuna modifica al checkout principale, a modelli, runtime, cap o holdout. PR #419 resta aperta e non viene integrata senza autorizzazione esplicita.


### Integrazione evidenze — market-data feed (1 dicembre 2026)

**AlpacaFeed: PASS.** Sul clone pulito, con `.env` locale e senza variabili shell `ALPACA_*`, `STMAA_*` o `TRADING_*` esportate, è stata eseguita una richiesta storica read-only per `AAPL` tramite `AlpacaFeed.get_bars(["AAPL"], days=1)`. Risultato: una barra restituita (ultima sessione 2026-11-30), valori numerici finiti, `market_data_contract` presente e `market_data_fingerprint` presente. Nessun ordine o ciclo operativo avviato.

**Valutazione P2 aggiornata: PARTIAL.** I controlli funzionali del wizard, Doctor 12/12, Paper preflight 5/5 e market-data feed sono PASS. Resta non soddisfatto il criterio di uscita “senza interventi tecnici manuali non documentati”: per creare il primo `broker_state.json` è stato necessario invocare direttamente `BrokerExecutor.get_account_status()` con uno snippet Python ad hoc, non descritto come passaggio first-run nel README. Non trasformare questo gap in autorizzazione a eseguire `trade.py`, avviare il loop o inviare ordini. Prossimo passo: definire e documentare un bootstrap locale esplicito, fail-closed e senza ordini, oppure dimostrare un percorso già esistente che soddisfi lo stesso requisito. Nessuna modifica runtime è autorizzata da questa evidenza.
