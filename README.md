# STMAA — Structural Trading Multi-Agent Architecture

<p align="center">
  <img src="./Logo.png" alt="Logo STMAA" width="160" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-blue?logo=python&style=for-the-badge" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/Stato-Alpha-orange?style=for-the-badge" alt="Stato alpha" />
  <img src="https://img.shields.io/badge/Trading-Solo%20Paper-blue?style=for-the-badge" alt="Solo Paper Trading" />
  <a href="https://github.com/iFabbro/STMAA/actions/workflows/ci.yml"><img src="https://github.com/iFabbro/STMAA/actions/workflows/ci.yml/badge.svg" alt="Stato CI" /></a>
  <img src="https://img.shields.io/badge/Licenza-MIT-green?style=for-the-badge" alt="Licenza MIT" />
</p>

STMAA è un framework modulare e sperimentale per la ricerca sul trading sistematico, la generazione dei pesi di portafoglio, il backtesting, i controlli del rischio e l'integrazione con il broker.

L'architettura separa la validazione dei dati di mercato, l'elaborazione delle variabili, la generazione delle strategie, i filtri di rischio, l'esecuzione, la persistenza dello stato e il monitoraggio operativo.

**STMAA è un progetto sperimentale/alpha. Il perimetro operativo documentato è Alpaca Paper Trading. Non è certificato, non è dichiarato production-ready o live-trading-ready e non è dimostrato che sia profittevole.**

Il superamento di test, audit interni o benchmark storici non garantisce risultati futuri, non elimina i rischi di esecuzione e non costituisce una validazione indipendente per l'impiego di capitale reale.

---

## Indice

- [Funzionalità](#funzionalità)
- [Architettura](#architettura)
- [Dashboard](#dashboard)
- [Sicurezza e limiti operativi](#sicurezza-e-limiti-operativi)
- [Requisiti e piattaforme](#requisiti-e-piattaforme)
- [Installazione](#installazione)
- [Aggiornamento e rollback applicativo](#aggiornamento-e-rollback-applicativo)
- [Gestione incidenti](#gestione-incidenti)
- [Configurazione iniziale](#configurazione-iniziale)
- [Verifiche e preflight](#verifiche-e-preflight)
- [Avvio operativo Paper](#avvio-operativo-paper)
- [Modello PPO](#modello-ppo)
- [Walk-forward e benchmark](#walk-forward-e-benchmark)
- [Stato degli audit](#stato-degli-audit)
- [Soak Paper di 48 ore](#soak-paper-di-48-ore)
- [Paper Shadow Pilot P4.1](#paper-shadow-pilot-p41)
- [P4.2 — Operational Paper Validation](#p42--operational-paper-validation)
- [Limiti e rischi residui](#limiti-e-rischi-residui)
- [Analisi statica di sicurezza](#analisi-statica-di-sicurezza)
- [Struttura del repository](#struttura-del-repository)
- [Contribuire](#contribuire)
- [Licenza](#licenza)

---

## Funzionalità

- **Strategie basate sui pesi:** le strategie esprimono le allocazioni obiettivo attraverso pesi di portafoglio.
- **Dati di mercato:** accesso a barre storiche e quotazioni tramite Alpaca, con controlli per dati mancanti, malformati, incompleti, incoerenti o obsoleti.
- **Modello PPO:** agente di reinforcement learning per la generazione dei pesi di portafoglio, con contratti versionati per osservazioni, azioni ed esecuzione.
- **Controlli del rischio:** limiti sull'esposizione complessiva e sulle singole posizioni, controlli relativi al drawdown e overlay del rischio.
- **Protezione dell'esecuzione:** verifiche sull'account, sulle posizioni, sugli ordini aperti e pendenti e sui dati necessari a stimare l'esposizione.
- **Riconciliazione:** gestione di submission, riempimenti parziali, ordini pendenti e stati non risolti.
- **Persistenza:** stato locale con scritture atomiche, controlli di revisione e lock per evitare processi concorrenti sullo stesso host.
- **Backtesting e benchmark:** strumenti per validazione cronologica, walk-forward e confronto con benchmark passivi.
- **Monitoraggio:** registrazione di eventi e sessioni tramite SQLite e dashboard Textual da terminale.
- **Test automatici:** test di regressione per strategie, dati, esecuzione, rischio e scenari di errore.

Queste funzionalità descrivono componenti presenti nel progetto. Non dimostrano che ogni possibile errore di mercato, broker, rete o processo sia coperto.

## Architettura

```mermaid
flowchart LR
  MD[Dati di mercato] --> DV[Validazione dati]
  DV --> FE[Feature engineering]
  FE --> ST[Strategia / PPO]
  ST --> PW[Pesi di portafoglio]
  PW --> RO[Overlay del rischio]
  RO --> EX[Motore di esecuzione]
  EX <--> BR[API Alpaca Paper]
  EX --> PS[Stato di esecuzione persistito]
  EX --> LG[Log SQLite]
  LG --> HUB[Hub di monitoraggio]
  HUB --> UI[Dashboard Textual]
```

Il repository contiene codice per l'addestramento e l'inferenza PPO. La presenza di un agente o di un artefatto locale non dimostra, da sola, che un nuovo checkout disponga di un modello pre-addestrato installabile e verificato.

## Dashboard

La dashboard Textual offre quattro aree operative:

- **Overview:** riepilogo dello stato e degli snapshot disponibili.
- **System:** disponibilità delle fonti locali, metadati delle run ed eventi recenti.
- **Portfolio:** visualizzazione delle posizioni contenute nello snapshot persistito.
- **Orders & Executions:** visualizzazione delle evidenze persistite relative a submission, ordini, batch OPG e liquidazioni.

La dashboard utilizza provider locali read-only in `src/dashboard/local_providers.py`. Non interroga direttamente il broker e non invia, cancella o modifica ordini.

I dati mancanti, non validi, incoerenti o non verificabili devono essere rappresentati come `UNKNOWN`, `MISSING`, `INVALID` o `STALE` secondo il caso. Non devono essere convertiti automaticamente in valori apparentemente validi o in collezioni vuote.

Portfolio mostra uno snapshot persistito: non garantisce che le posizioni rappresentate siano quelle attuali presso il broker.

Orders & Executions legge lo stato locale, incluso `logs/execution/broker_state.json` o il percorso configurato tramite `STMAA_BROKER_STATE_FILE`. Tale file è una registrazione persistita locale, non un registro live del broker.

**La dashboard non è un processo zero-write.** Le scritture di audit della sessione sono centralizzate in `hub.py` tramite il lifecycle SQLite (`start_run()`, `log_event()`, `end_run()`). L'inizializzazione del database e il recupero delle sessioni orfane possono comportare scritture locali. Queste operazioni sono separate dai provider: lettura, refresh e rendering dei provider non devono modificare i dati.

La dashboard non costituisce un'interfaccia di trading e non deve eseguire broker calls.

## Sicurezza e limiti operativi

### Modalità Paper

- La configurazione di riferimento usa l'endpoint Alpaca Paper.
- `trade.py` è il punto di ingresso del ciclo operativo Paper.
- Non configurare il progetto per un account broker live.
- Non utilizzare STMAA per negoziare fondi reali basandosi su questo README o sui risultati degli audit interni.

### Safety cap operativo

Il limite operativo documentato è **1.000 USD di esposizione nozionale lorda aggregata**, condiviso tra gli ordini DAY e OPG.

Il calcolo considera:

- valore lordo delle posizioni aperte;
- riserve degli ordini BUY attivi;
- ordini BUY parzialmente eseguiti;
- nuove esposizioni che verrebbero introdotte dalla decisione.

Le SELL di riduzione sono consentite. Le SELL pendenti non vengono conteggiate come nuova esposizione BUY.

Se prezzi, posizioni, ordini, lato o stato non sono determinabili in modo affidabile, il sistema deve bloccare fail-closed le nuove esposizioni.

Il limite operativo di 1.000 USD è indipendente dal capitale strategico di riferimento, storicamente configurato a 100.000 USD.

### Parametri strategici di riferimento

I valori documentati nel contesto di audit sono:

| Parametro | Valore |
|---|---:|
| Capitale strategico di riferimento | 100.000 USD |
| Max position | 0,20 |
| Max gross exposure | 0,50 |
| Transaction cost | 0,001 |
| Slippage | 0,0005 |
| Polling | 300 secondi |
| Max drawdown | 0,15 |
| Liquidation on drawdown | `False` |
| Safety cap operativo DAY + OPG | 1.000 USD |

Questi sono valori di riferimento documentati, non una verifica live della configurazione presente in ogni checkout. Non modificarli senza una decisione esplicita e una revisione dedicata.

### OPG

Il percorso OPG documentato utilizza ordini MOO, quantità in azioni intere e cutoff operativo delle 09:25 ET. I batch OPG saltati o parziali non dispongono di catch-up automatico completo e possono richiedere riconciliazione manuale.

### Fail-closed

Il sistema deve bloccare le nuove esposizioni quando le condizioni necessarie non sono note o non sono coerenti. I controlli mock e offline verificano comportamenti specifici, ma non equivalgono a una campagna completa di fault injection contro il broker reale.

### Execution lock

Il lock di esecuzione utilizza un meccanismo filesystem host-local (`fcntl.flock`). I processi STMAA cooperanti sullo stesso host devono utilizzare lo stesso percorso di stato e un filesystem compatibile con i lock advisory.

Il meccanismo non è un lock distribuito. Il modello operativo documentato è **Livello A, single-host**: non assumere che sia supportata l'esecuzione coordinata su più host.

---

## Requisiti e piattaforme

- Python `>=3.12,<3.13`.
- Git.
- `uv` per la gestione delle dipendenze sulle piattaforme supportate tramite PyPI.
- Conda/Mamba per il percorso specifico macOS Intel.
- Credenziali Alpaca Paper per le funzionalità che richiedono dati autenticati o accesso al broker.

### Percorsi di installazione

| Piattaforma | Gestione dipendenze | PyTorch |
|---|---|---|
| Linux | `uv` + `uv.lock` | 2.13.0 |
| macOS Apple Silicon | `uv` + `uv.lock` | 2.13.0 |
| macOS Intel x86_64 | Conda-forge + dipendenze bloccate | 2.15.0 |
 
Il percorso Intel è separato perché le wheel PyTorch disponibili per macOS Intel hanno vincoli di compatibilità differenti. La configurazione dedicata utilizza il manifest `environment-intel.yml` e PyTorch 2.15.0 da conda-forge.

La risoluzione delle dipendenze deve rispettare i marker e il lock file del repository. Non sostituire arbitrariamente le versioni di PyTorch o Stable-Baselines3.

## Installazione

### Linux e macOS Apple Silicon

Clonare il repository:

```bash
git clone https://github.com/iFabbro/STMAA.git
cd STMAA
```

Installare le dipendenze runtime:

```bash
uv sync --locked
```

Per installare anche le dipendenze di sviluppo e test:

```bash
uv sync --locked --group dev
```

Verificare la coerenza dell'ambiente:

```bash
uv pip check
```

### macOS Intel x86_64

Su macOS Intel utilizzare il manifest Conda dedicato. Non utilizzare il normale percorso `uv sync` come se fosse identico a Linux o Apple Silicon.

Creare l'ambiente:

```bash
conda env create -f environment-intel.yml
```

Attivarlo:

```bash
conda activate stmaa-intel
```

Il manifest installa i componenti principali da conda-forge, inclusi:

- Python 3.12;
- PyTorch 2.15.0;
- Gymnasium 0.29.1;
- NumPy 1.26.4;
- pandas 2.3.3;
- Matplotlib 3.11.2.

Le restanti dipendenze devono essere installate rispettando le versioni e gli hash esportati dal lock file `uv.lock`, escludendo i pacchetti già gestiti da Conda. Stable-Baselines3 per questo percorso è `2.3.2` e va installato senza sostituire la versione Conda di PyTorch.

Esempio del principio di installazione delle dipendenze aggiuntive:

```bash
uv export --locked --no-dev --no-emit-project --format requirements-txt -o /tmp/stmaa-intel-requirements.txt
```

```bash
python -m pip install --require-hashes --no-deps -r /tmp/stmaa-intel-requirements.txt
```

Installare Stable-Baselines3 senza risolvere nuovamente le sue dipendenze:

```bash
python -m pip install --no-deps stable-baselines3==2.3.2
```

Verificare l'ambiente:

```bash
python -m pip check
```

Se l'export contiene pacchetti già forniti da Conda, questi devono essere esclusi dall'installazione pip secondo il percorso Intel adottato dal repository. Non forzare l'installazione di una seconda versione di PyTorch.

Il percorso Intel è stato sottoposto a verifiche mirate in un ambiente pulito. Queste verifiche locali non equivalgono a una verifica CI completa o alla chiusura del finding di sicurezza A02.

---

## Aggiornamento e rollback applicativo

La procedura per aggiornare il checkout a un commit noto e ripristinare il commit precedente, riallineando le dipendenze dal lock file, è descritta nel runbook [P3.2 — Application Update & Rollback](docs/P3_2_APPLICATION_UPDATE_ROLLBACK.md).

Prima di ogni aggiornamento: fermare i processi STMAA, verificare un working tree pulito, annotare lo SHA completo precedente e revisionare il commit target. Non usare reset/clean per forzare un aggiornamento. Il rollback Git non ripristina database, stato broker, log, configurazioni o modelli. Non sovrascrivere .env, runtime, logs/ o models/ e non aggiornare dipendenze senza il lock file della versione selezionata.

## Gestione incidenti

Il runbook [P3.4 — Incident Runbook](docs/P3_4_INCIDENT_RUNBOOK.md) definisce le azioni dell'operatore in caso di dati mancanti/stale, submission broker ambigue, modello o manifest non verificabile, problemi SQLite/persistenza e processi o lock non risolvibili.

Regola primaria: mantenere il sistema fail-closed, non ripetere submission ambigue, non cancellare lock o database e non riprendere automaticamente. Preservare log, SQLite e broker state prima di intervenire. Lo stato locale non equivale allo stato corrente del broker; backup/restore non riconcilia il broker e non autorizza il riavvio del trading loop.

Il restore P3.1 deve essere validato in una destinazione isolata. Nessuna procedura P3 autorizza broker mutation o Live Trading.

## Configurazione iniziale

Creare il file locale `.env` a partire dal modello:

```bash
cp .env.example .env
```

Inserire esclusivamente credenziali Alpaca Paper.

Non committare `.env`, API key, secret, token o altri dati sensibili. Non sovrascrivere un `.env` già presente.

### First-Run Setup

Per una nuova installazione è disponibile il wizard:

```bash
# Linux / macOS Apple Silicon
uv run python first_run.py

# macOS Intel, dopo conda activate stmaa-intel
python first_run.py
```

Il wizard è progettato per:

- richiedere le credenziali con input mascherato;
- creare `.env` solo se non esiste già;
- utilizzare permessi restrittivi sul file;
- non stampare le credenziali;
- non autenticarsi presso Alpaca;
- non inviare, cancellare o modificare ordini.

Se `.env` esiste già, il wizard non deve sovrascriverlo.

### Doctor

Eseguire la diagnostica locale:

- **Linux e macOS Apple Silicon:** `uv run python doctor.py`
- **macOS Intel:** attivare prima l'ambiente `stmaa-intel`, quindi eseguire `python doctor.py`.

```bash
# Linux / macOS Apple Silicon
uv run python doctor.py

# macOS Intel, dopo conda activate stmaa-intel
python doctor.py
```

Doctor verifica la configurazione localmente. Non è un broker preflight e non dimostra che le credenziali siano valide presso Alpaca.

Le variabili d'ambiente esportate nella shell possono avere precedenza sui valori di `.env`. Un endpoint o una modalità non Paper devono essere considerati una configurazione non valida per il perimetro operativo documentato.

---

## Verifiche e preflight

### Test automatici

Per eseguire la suite di test:

```bash
uv run --locked pytest src/tests tests -q
```

Per controllare la compatibilità delle dipendenze:

```bash
uv pip check
```

Non è necessario eseguire l'intera suite dopo ogni modifica: scegliere i test pertinenti alla modifica e utilizzare la CI richiesta dal repository.

### Bootstrap iniziale dello stato Paper

Dopo aver completato First-Run Setup e Doctor, inizializzare lo stato locale una sola volta:

```bash
# Linux / macOS Apple Silicon
uv run python paper_state_bootstrap.py

# macOS Intel, dopo conda activate stmaa-intel
python paper_state_bootstrap.py
```

Il comando valida la configurazione Paper e, solo se il file di stato non esiste già, esegue tramite `BrokerExecutor.get_account_status()` una lettura dell'account Alpaca (con retry limitati per errori di trasporto). Richiede account attivo, trading non bloccato, snapshot fresco e ID account verificato; quindi persiste atomicamente lo stato locale in `logs/execution/broker_state.json` o nel percorso esplicitamente configurato.

**Questa procedura effettua una scrittura locale** e può creare file di lock e log. Non legge posizioni o ordini, non invia/cancella/sostituisce/chiude ordini e non avvia il ciclo di trading. Non è un preflight completo.

Il comando rifiuta di sovrascrivere uno stato già presente. Se il file esiste, non cancellarlo per ripetere il bootstrap: passare direttamente al Paper preflight e investigare separatamente eventuali errori di riconciliazione.

Dopo un bootstrap completato, eseguire il Paper preflight seguente.

### Paper preflight

Il comando:

```bash
# Linux / macOS Apple Silicon
uv run python paper_preflight.py

# macOS Intel, dopo conda activate stmaa-intel
python paper_preflight.py
```

è una diagnostica separata dal ciclo di trading. Verifica in modalità read-only l'accesso all'account Paper, le posizioni, gli ordini aperti e la riconciliazione dello stato locale.

Il preflight verifica, tra le altre cose:

1. autenticazione e identità dell'account Paper;
2. disponibilità dell'account e dati finanziari restituiti;
3. integrità dello snapshot delle posizioni;
4. ordini aperti ed esposizione nozionale lorda aggregata;
5. coerenza tra stato persistito locale e ordini restituiti dal broker.

Stati mancanti, malformati, non prezzabili, incoerenti, irrisolti o oltre il limite vengono trattati come condizioni di blocco.

Il preflight non invia, cancella, sostituisce o chiude ordini. Non avvia il ciclo operativo e non costituisce autorizzazione a eseguire ordini Paper.

### Preflight di `trade.py`

È disponibile anche:

```bash
uv run --locked python trade.py --preflight-only
```

Questa modalità esegue controlli di configurazione e snapshot read-only di account, posizioni e ordini. Può riconciliare metadati e stato locale persistito: read-only si riferisce alle mutazioni broker, non all'assenza assoluta di scritture locali.

Il risultato è una fotografia diagnostica del momento. Gli endpoint del broker non costituiscono necessariamente uno snapshot atomico e lo stato può cambiare dopo il controllo.

Un preflight senza blocchi non dimostra la redditività della strategia e non autorizza automaticamente un test con ordini.

---

## Avvio operativo Paper

Dopo aver configurato l'ambiente e verificato la configurazione:

```bash
uv run --locked python trade.py
```

Per avviare l'hub di monitoraggio in un terminale separato:

```bash
uv run --locked python hub.py
```

La modalità operativa documentata resta Paper. Non modificare endpoint, credenziali, configurazioni o safety cap per aggirare un blocco.

L'avvio corretto del processo non dimostra che la strategia sia profittevole o che ogni scenario di esecuzione sia stato validato.

---

## Modello PPO

### Contratto del modello

Il modello PPO documentato utilizza:

| Elemento | Contratto |
|---|---|
| Model contract | Versione 7 |
| State dimension | 43 |
| Action semantics | Long-only capped target weights, zero floor |
| Execution semantics | Close signal / next-bar open fill |
| Observation features | `dimensionless_ohlc_features_v1` |
| Transaction cost | 0,001 |
| Slippage | 0,0005 |
| Max position | 0,20 |
| Max gross exposure | 0,50 |

Le osservazioni includono feature OHLC normalizzate/dimensionless e informazioni relative a liquidità e pesi correnti. Il modello produce pesi obiettivo soggetti ai vincoli di strategia ed esecuzione.

### Artefatti e manifest

Gli artefatti PPO vengono salvati con un nome content-addressed basato sullo SHA-256, accompagnati da un manifest che descrive il contratto e i metadati rilevanti.

Il caricamento verifica la compatibilità del contratto, del nome dell'artefatto e dell'hash prima della deserializzazione.

Lo SHA-256 verifica l'integrità dei byte rispetto all'hash atteso. **Non dimostra che un artefatto sia sicuro, affidabile o proveniente da una fonte attendibile.** Non caricare modelli non fidati.

I file di modello e runtime non vengono committati nel repository. La distribuzione del modello pre-addestrato avviene tramite la GitHub Release versionata descritta in [PPO artifact distribution](docs/PPO_ARTIFACT_DISTRIBUTION.md).

### Disponibilità del modello

Il modello PPO pre-addestrato è pubblicato nella GitHub Release [STMAA PPO `ppo-v1.0.0`](https://github.com/iFabbro/STMAA/releases/tag/ppo-v1.0.0). La Release contiene il distribution manifest, l'archivio content-addressed e il runtime manifest invariato. Pesi e metadati runtime non sono committati nel repository.

Per installare il modello nel checkout target, seguire il runbook [PPO artifact distribution](docs/PPO_ARTIFACT_DISTRIBUTION.md). Esempio:

```bash
python3 scripts/ppo_artifact_distribution.py install \
  --manifest-url "https://github.com/iFabbro/STMAA/releases/download/ppo-v1.0.0/ppo-distribution-manifest.json" \
  --models-dir models
```

L'installer verifica manifest, dimensioni e SHA-256 degli asset, quindi pubblica il runtime manifest in modo atomico. Non deserializza il modello e non accede al broker. Non eseguire l'installazione mentre un processo STMAA è attivo; il lock è host-local, non distribuito.

**Verifica 30 novembre–1 dicembre 2026:** installazione isolata e successiva prova da clone pulito macOS Intel completate con esito PASS. Il file installato e il riferimento nel runtime manifest hanno SHA-256 `fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318`; `contract_version=7`. Dal clone `~/Projects/STMAA-onboarding-check`, `PPOAgent.load()` ha eseguito la deserializzazione reale tramite `stable_baselines3.PPO.load()` e la validazione applicativa, inclusa inferenza deterministica: `model_loaded=True`, `model_validated=True`, `inference_available=True`. Ambiente testato: macOS 12.7.6 Intel x86_64, Python 3.12.16, PyTorch 2.15.0, Stable-Baselines3 2.3.2. I file modello del checkout principale non sono stati modificati. La prova non dimostra performance o validazione operativa end-to-end. Dettagli: [checkpoint onboarding 1 dicembre 2026](docs/STMAA_CHECKPOINT_2026-12-01.md).

### Training

Il training PPO è un'attività di ricerca separata dal normale ciclo Paper.

Esempio di comando:

```bash
uv run --locked python train.py \
  --start-date 2018-01-01 \
  --end-date 2026-01-01 \
  --total-timesteps 50000 \
  --validation-fraction 0.2 \
  --max-position-size 0.20 \
  --max-gross-exposure 0.50 \
  --transaction-cost 0.001 \
  --slippage 0.0005 \
  --learning-rate 0.0003 \
  --n-steps 2048 \
  --batch-size 64 \
  --n-epochs 10 \
  --gamma 0.99 \
  --seed 42 \
  --include-timeseries
```

`--end-date` è esclusiva. Il percorso di output e i metadati dell'artefatto devono essere gestiti secondo il contratto documentato nel repository.

Il training utilizza dati storici autenticati Alpaca SIP. Non equivale al ciclo di trading Paper e non deve essere avviato automaticamente da `trade.py`.

Non eseguire PPO tuning, optimization o retraining sulla base dei risultati storici senza una decisione esplicita e senza rispettare i gate del programma.

---

## Walk-forward e benchmark

### Walk-forward

Il progetto dispone di strumenti per la validazione expanding-window:

```bash
uv run --locked python walk_forward.py \
  --start-date 2018-01-01 \
  --end-date 2026-01-01 \
  --min-train-observations 756 \
  --test-observations 126 \
  --total-timesteps 50000 \
  --seed 42
```

Ogni fold addestra un agente sul periodo precedente e lo valuta sul successivo intervallo non sovrapposto.

I fold partono da capitale indipendente in liquidità. I risultati sono quindi diagnostici per fold e non devono essere concatenati o interpretati come una curva patrimoniale continua.

### Multi-seed

La validazione multi-seed permette di osservare la sensibilità dei risultati all'inizializzazione PPO. Le statistiche per seed e fold devono essere mantenute distinguibili.

Le medie descrittive di run indipendenti non sono rendimenti composti e non dimostrano automaticamente significatività statistica.

### Benchmark comparativo completato

L'audit A04 ha esaminato i seguenti report:

- `reports/ppo_benchmark_multiseed_20261110_42_7_21.json`
- `reports/ppo_benchmark_comparison_matched_20261110.json`

La valutazione documentata comprende 11 fold, 3 seed PPO (42, 7, 21) e 33 esecuzioni PPO.

Risultati medi per fold riportati:

| Strategia | Rendimento medio | Volatilità annualizzata | Sharpe | Sortino | Max drawdown medio | Costi medi per fold |
|---|---:|---:|---:|---:|---:|---:|
| PPO seed 42 | 5,644% | 14,295% | 0,976 | 1,524 | -8,639% | 2.354,74 USD |
| PPO seed 7 | 2,998% | 13,683% | 0,675 | 1,147 | -10,198% | 2.380,71 USD |
| PPO seed 21 | 2,019% | 14,454% | 0,419 | 0,624 | -9,600% | 2.315,40 USD |
| Equal-weight statico | 5,664% | 14,082% | 0,945 | 1,469 | -9,151% | 75,00 USD |
| Equal-weight exposure-matched | 5,377% | 12,627% | 1,091 | 1,714 | -8,066% | 645,92 USD |
| SPY 50% | 3,501% | 7,896% | 1,123 | 1,688 | -5,087% | 75,00 USD |
| SPY 100% | 6,998% | 15,891% | 1,156 | 1,745 | -9,966% | 150,00 USD |

Le medie sono descrittive di simulazioni indipendenti all-cash. Non rappresentano rendimenti concatenati o composti.

Il confronto exposure-matched riportato riguarda il seed 42. Non deve essere esteso automaticamente a tutti i seed.

### Interpretazione dei risultati

- I risultati PPO mostrano sensibilità al seed.
- Il rendimento medio del PPO seed 42 è vicino a quello dell'equal-weight statico.
- I costi medi per fold del PPO seed 42 sono molto superiori a quelli dell'equal-weight statico.
- Rispetto all'equal-weight exposure-matched, il PPO seed 42 presenta rendimento medio leggermente superiore, ma volatilità e drawdown peggiori e Sharpe/Sortino inferiori.
- SPY 100% presenta rendimento medio e Sharpe superiori nel confronto riportato, con rischio maggiore.
- Non sono riportati test formali sufficienti di significatività statistica o intervalli di confidenza.

**Conclusione dell'audit A04:** il vantaggio economico robusto del PPO rispetto ai benchmark non è dimostrato. I risultati non provano redditività futura e non autorizzano automaticamente tuning, ottimizzazione o retraining.

---

## Stato degli audit

**Aggiornamento del programma: 30 novembre 2026.**

La sequenza ufficiale degli audit è:

| Audit | Area | Stato | Esito / score riportato |
|---|---|---|---|
| A07 | Operational Resilience & Reliability | `CLOSED` | PASS WITH RESIDUAL RISKS — 8/10 |
| A01 | Software Engineering & Architecture | `CLOSED` | PASS WITH RESIDUAL RISKS |
| A02 | Security & Supply Chain | `CLOSED` | PARTIAL — 6,5/10 |
| A05 | Data Integrity & Data Governance | `CLOSED` | PASS WITH RESIDUAL RISKS — 7,5/10 |
| A06 | Risk Controls & Execution Safety | `CLOSED` | PASS WITH RESIDUAL RISKS — 8/10 |
| A03 | AI Governance & Model Risk | `CLOSED` | PASS WITH RESIDUAL RISKS — 8/10 |
| A04 | Quantitative & Statistical Validation | `CLOSED` | PASS WITH RESIDUAL RISKS — 7/10 |
| A08 | Audit Readiness & Evidence Dossier | `CLOSED` | Consolidamento documentale completato con gap dichiarati; nessun PASS generale implicito |

Gli stati sintetici non sostituiscono i report originali, i finding e le relative evidenze.

### Aggiornamenti recenti — 30 novembre 2026

| PR | Modifica integrata | Evidenza |
|---|---|---|
| [#404](https://github.com/iFabbro/STMAA/pull/404) | Chiusura documentale A08 con gap espliciti | Merged; nessun PASS generale dichiarato |
| [#405](https://github.com/iFabbro/STMAA/pull/405) | Gestione dell'errore di export metriche nel percorso normale; test di regressione | Merged; CI 9/9 |
| [#406](https://github.com/iFabbro/STMAA/pull/406) | Packaging PyTorch 2.15.0 su macOS Intel tramite Conda e CI dedicata | Merged; CI 9/9 |
| [#407](https://github.com/iFabbro/STMAA/pull/407) | Aggiornamento stato A02 e timeout del test multiprocesso su macOS Intel | Merged; CI 9/9 |
| [#411](https://github.com/iFabbro/STMAA/pull/411) | Inventory `pip-audit` Intel e assert su `torch`/vulnerabilità | Merged; retest Intel documentato |
| [#414](https://github.com/iFabbro/STMAA/pull/414) | Distribuzione PPO content-addressed e installer atomico | Merged; CI/security checks PASS |
| [Release `ppo-v1.0.0`](https://github.com/iFabbro/STMAA/releases/tag/ppo-v1.0.0) | Pubblicazione dei tre asset PPO verificati | Asset e hash verificati; installazione isolata PASS |

### A01 — Software Engineering & Architecture

Audit chiuso con esito `PASS WITH RESIDUAL RISKS`.

Il risultato è riferito al perimetro e alle evidenze documentate nel relativo report. Non implica assenza di problemi architetturali o di manutenibilità.

### A02 — Security & Supply Chain

Audit chiuso con esito `PARTIAL`, score `6,5/10`.

Finding residuo:

- **A02-DEP-01:** rischio relativo alla dipendenza PyTorch nel percorso macOS Intel.

Remediation tecnica integrata tramite [PR #406](https://github.com/iFabbro/STMAA/pull/406), merged il 30 novembre 2026. La PR introduce un percorso Conda dedicato a macOS Intel con PyTorch 2.15.0 e una CI Intel specifica. Tutti i 9 check GitHub sul PR head sono terminati con esito `success`. Le verifiche locali documentate comprendono:

- ambiente Intel creato da manifest Conda dedicato;
- PyTorch 2.15.0;
- Stable-Baselines3 2.3.2;
- controllo dipendenze con `pip check`;
- test PPO mirati: 87 passati;
- inizializzazione dell'agente PPO e caricamento del modello locale verificati nell'ambiente di prova.

Il test mirato nell'ambiente pulito basato sul manifest ha riportato 87 test passati e un warning relativo al supporto Metal 2.0 dell'Intel Iris Graphics 6000.

La PR merged e la CI verde verificano il percorso di packaging e i test CI, ma non costituiscono da sole un retest conclusivo del finding originale. `A02-DEP-01` resta aperto finché non sono recuperati il mapping advisory del report A02 originale e un retest specifico rispetto ai criteri dell'audit. A02 mantiene quindi lo stato `CLOSED — PARTIAL` (6,5/10).

### A05 — Data Integrity & Data Governance

Audit chiuso con esito `PASS WITH RESIDUAL RISKS`, score `7,5/10`.

La remediation A05-F01 è stata integrata tramite PR #384, riportata merged.

La soluzione introduce snapshot raw e processed content-addressed e manifest di provenienza con hash, schema, dimensioni, timestamp e riferimenti al codice.

Rischi residui:

- manifest e snapshot rimangono locali e non centralizzati;
- l'hash prova l'integrità dei byte archiviati, non la veridicità della fonte upstream;
- le acquisizioni storiche precedenti alla remediation non vengono ricostruite retroattivamente.

### A06 — Risk Controls & Execution Safety

Audit chiuso con esito `PASS WITH RESIDUAL RISKS`, score `8/10`.

Baseline `main` riportata nel report:

`82a24d4a9a56cb77f154674409ea975edbd9e91e`

Le remediation A06-F01, A06-F02 e A06-F03 sono state integrate tramite PR #386, #387 e #388. La Roadmap riporta test mock/offline e CI multipiattaforma e controlli di sicurezza superati sul PR head.

Rischi residui:

- finestra tra ultima guardia locale e invocazione SDK;
- lock `fcntl.flock` host-local, non distribuito;
- batch OPG saltati o parziali senza catch-up automatico;
- assenza di fault injection contro il broker reale;
- nessun retest locale completo sull'iMac con macOS 12.7.6.

La chiusura riguarda source review e test mock/offline. Non costituisce prova di comportamento in ogni condizione reale del broker.

### A03 — AI Governance & Model Risk

Audit chiuso con esito `PASS WITH RESIDUAL RISKS`, score `8/10`.

La chiusura è riportata nella Roadmap e nel relativo handoff. I gate del prospective holdout restano separati: il fatto che A03 sia chiuso non autorizza l'attivazione della raccolta holdout.

### A04 — Quantitative & Statistical Validation

Audit chiuso con esito `PASS WITH RESIDUAL RISKS`, score `7/10`.

Finding registrati:

- **A04-F01 — Medium:** sensibilità significativa al seed.
- **A04-F02 — Medium:** vantaggio economico robusto rispetto ai benchmark non dimostrato.
- **A04-F03 — Medium:** costi di negoziazione elevati rispetto all'equal-weight statico.
- **A04-F04 — Low:** evidenza statistica descrittiva, senza test formali di significatività o intervalli di confidenza riportati.

Il benchmark comparativo è stato completato. Non autorizza automaticamente tuning, optimization o retraining.

### A07 — Operational Resilience & Reliability

Audit chiuso con esito `PASS WITH RESIDUAL RISKS`, score `8/10`.

Il soak Paper read-only di 48 ore è terminato con stato `completed` e motivo `duration_elapsed`. I dettagli sono riportati nella sezione seguente.

Il report automatico originario resta `INCOMPLETE` per il criterio di coverage. La chiusura dell'audit non modifica il risultato originale del report.

### A08 — Audit Readiness & Evidence Dossier

A08 è `CLOSED — DOCUMENTARY CONSOLIDATION WITH DECLARED GAPS`. La chiusura è amministrativa/documentale: non rappresenta un PASS complessivo, una certificazione indipendente o una dichiarazione di readiness.

Il dossier consolida la tracciabilità:

`controllo/requisito → evidenza/test → finding → remediation → retest → stato`

Sono stati inventariati gli audit e le evidenze recuperabili; i report originali A01/A02 e parte del pacchetto artefatti A07 non sono stati tutti recuperati. I gap sono dichiarati nel [registro A08](docs/audit/A08_EVIDENCE_DOSSIER_REGISTER.md) e non devono essere colmati per supposizione.

La chiusura A08 non autorizza automaticamente nuove verifiche tecniche, broker operations, attivazione holdout o modifiche al modello. Le attività ulteriori sui gap richiedono una decisione separata e circoscritta.
---

## Soak Paper di 48 ore

**Esito A07: chiuso con rischi residui.**

Dati del run documentato:

| Campo | Valore |
|---|---|
| Run ID | `8b6f062e-472f-4e3b-88d9-b692763c61a5` |
| Commit | `001a66cddf134ea7c5344ff292a1c08d0458c198` |
| Branch | `main` |
| Modalità | `paper_soak_read_only` |
| Provider | `stmaa_paper_trading_bot_ppo` |
| Broker access | `read_only` |
| Order submission | `disabled` |
| Durata configurata | 172.800 secondi |
| Durata monotona registrata | 172.800,005 secondi |
| Heartbeat | 2.641 |
| Shadow observations | 2.641 |

### Risultati tecnici

- Stato terminale `completed`, motivo `duration_elapsed`.
- Conteggi heartbeat e shadow observation coerenti: 2.641 ciascuno.
- Due eventi `market_data_retry_recovered` classificati WARNING.
- Nessun evento ERROR, `monitor_error`, `shadow_runner_error`, `session_failed` o `stop_triggered` registrato nel run.
- Integrità SQLite: `PRAGMA integrity_check = ok`.
- Nessun ordine inviato: accesso broker read-only e order submission disabilitato.

### Limite del report automatico

Il report automatico ha mantenuto:

- `overall_status=INCOMPLETE`;
- `soak_status=INCOMPLETE`;
- exit code `2`.

L'unica condizione falsa riportata è `heartbeat_and_observation_coverage_sufficient`.

Il controllo automatico si aspettava `ceil(172800 / 60) = 2880` campioni. Il loop documentato esegue l'osservazione e successivamente attende 60 secondi: il tempo di elaborazione si somma quindi all'attesa.

Sono stati raccolti 2.641 campioni, con intervallo medio di circa 65,431 secondi. Questo dato non dimostra da solo che siano stati persi 239 campioni: è coerente con la semantica sleep-after-work del loop.

Il report originario resta comunque `INCOMPLETE`. Non viene reinterpretato come PASS e il criterio automatico non viene modificato retroattivamente.

### Rischi residui A07

- **A07-01 — Low:** criterio automatico di coverage non allineato alla semantica del loop sleep-after-work.
- **A07-02 — Low:** gap massimo heartbeat di 165,285 secondi, temporalmente associato ai retry market-data recuperati.

La chiusura A07 non certifica una cadenza heartbeat garantita a 60 secondi e non trasforma lo snapshot broker successivo al run in una prova retrospettiva completa di ogni istante delle 48 ore.

Non è richiesto un nuovo soak in assenza di nuove evidenze materiali o di una richiesta esplicita.

---

## Paper Shadow Pilot P4.1

**Esito complessivo: PASS.** Il pilot ha completato regolarmente la sessione operativa di due ore, con tutti i controlli funzionali e di sicurezza superati. La differenza di 0,567281 secondi tra i timestamp persistiti è riportata per trasparenza e non costituisce un'anomalia operativa.

| Campo | Valore |
|---|---|
| Run ID | `1c8605ff-30c4-4f51-8d5c-8d0de20197d8` |
| Data | 3 dicembre 2026 |
| Modalità | `paper_soak_read_only` / provider `production_read_only` |
| Broker access | `read_only` |
| Order submission | `disabled` |
| Durata registrata | 7.199,432719 s su 7.200 s richiesti |
| Eventi / heartbeat | 224 / 111 |
| Shadow observations / PPO inferences | 111 / 111 |
| Gap heartbeat massimo | 67,95 s; nessuno oltre 120 s |
| Eventi STOP / ERROR | 0 / 0 |
| Esposizione / ordini | zero / zero |
| SQLite integrity | `ok` |

Il pilot ha prodotto evidenze positive per inferenza PPO, osservazioni persistite, health e comportamento read-only. Il run è terminato regolarmente, senza errori o stop, e il risultato complessivo è **PASS**. Lo scarto inferiore al secondo tra timestamp non ha avuto impatto sul funzionamento osservato. Nessun ordine o broker mutation è stato eseguito.

Dettagli e matrice dei criteri: [P4.1 — Paper Shadow Pilot result](docs/P4_1_PAPER_SHADOW_PILOT_2026-12-03.md). Il database locale del run non è versionato.

## P4.2 — Operational Paper Validation

**Stato: preparazione tecnica completata; esecuzione NOT STARTED; autorizzazione specifica in attesa.** Definizione, gate di sicurezza e criteri di accettazione sono descritti in [P4.2 — Operational Paper Validation](docs/P4_2_OPERATIONAL_PAPER_VALIDATION.md).

La preparazione tecnica è completata: le PR [#442](https://github.com/iFabbro/STMAA/pull/442), [#443](https://github.com/iFabbro/STMAA/pull/443) e [#444](https://github.com/iFabbro/STMAA/pull/444) sono integrate. [`scripts/stmaa_paper_single_buy.py`](scripts/stmaa_paper_single_buy.py) esegue per default un preflight read-only; la submission richiede `--execute-paper-order` e resta limitata a un BUY LIMIT DAY, simbolo supportato e notional massimo USD 10. PR #443 passa l'universo ticker validato al broker executor. PR #444 usa quote IEX real-time per i prezzi di esecuzione, mantenendo i gate esistenti; se la quote non è valida/fresca, l'esecuzione resta bloccata. La riconciliazione successiva usa [`scripts/alpaca_paper_state_readonly_reconcile.py`](scripts/alpaca_paper_state_readonly_reconcile.py), in sola lettura.

La preparazione tecnica è stata verificata staticamente sui file presenti in `main`; il CLI non è stato eseguito e non sono state effettuate chiamate o mutazioni broker. La definizione P4.2 non autorizza operazioni broker: la submission resta bloccata fino a un'autorizzazione esplicita con parametri circoscritti. Nessun retry o cancellazione implicita. P4.1 resta PASS e non viene ripetuto.

---

---

## Limiti e rischi residui

I principali limiti documentati del progetto sono:

1. **Redditività non dimostrata:** il benchmark A04 non dimostra un vantaggio economico robusto del PPO.
2. **Sensibilità al seed:** i risultati dei tre seed PPO differiscono in modo rilevante.
3. **Costi di esecuzione simulati:** i costi medi del PPO sono elevati rispetto al benchmark equal-weight statico.
4. **Distribuzione modello:** Release `ppo-v1.0.0`, installazione da clone pulito macOS Intel e caricamento/inferenza deterministica SB3 verificati PASS; runbook completo di aggiornamento/rollback operativo resta da validare.
5. **Provenienza dati:** la persistenza dei manifest migliora la tracciabilità, ma non prova la veridicità indipendente della fonte upstream.
6. **Lock single-host:** il lock di esecuzione non è distribuito.
7. **Race guard-to-SDK:** rimane una finestra tra il controllo locale finale e l'invocazione dell'SDK.
8. **Recovery OPG:** i batch saltati o parziali possono richiedere riconciliazione manuale.
9. **Fault injection broker:** gli audit documentati non equivalgono a una campagna completa di fault injection contro Alpaca reale.
10. **macOS Intel:** la compatibilità è verificata nel perimetro dei test documentati, ma non equivale a una certificazione generale di tutte le combinazioni hardware/software.

Questi limiti devono rimanere visibili nella valutazione del progetto. Non devono essere nascosti da badge, punteggi o risultati di singoli test.

---

## Review supplementare del 29 novembre 2026

Il 29 novembre è stata documentata una review supplementare selettiva del codice sorgente. Non è un audit numerato e non modifica la sequenza ufficiale.

Osservazioni:

| ID | Severità | Osservazione | Stato |
|---|---|---|---|
| SR-F01 | P2 | `broker_executor.py` concentra numerose responsabilità di esecuzione | Osservazione di manutenibilità |
| SR-F02 | P2 | Export del JSON delle metriche nel percorso normale non gestito uniformemente rispetto ai percorsi di reporting/error handling | Remediation integrata con PR #405; test di regressione e CI 9/9 verdi; nessuna chiusura formale di audit implicita |
| SR-F03 | P2 | Execution lock host-local, non distribuito | Limite operativo documentato |
| SR-F04 | P3 | Percorsi di recovery e riconciliazione complessi | Osservazione di chiarezza |

La review ha riguardato percorsi selezionati, non una revisione riga per riga dell'intero repository. Non sono stati eseguiti test o benchmark in quella review.

La remediation SR-F02 è stata integrata tramite [PR #405](https://github.com/iFabbro/STMAA/pull/405): l'errore di export delle metriche nel percorso normale viene intercettato e restituito senza nascondere l'esito degli ordini; è stato aggiunto un test mock per `OSError`. I 9 controlli CI sul commit della PR sono terminati con esito `success`. Questa evidenza documenta la correzione tecnica; non equivale a una certificazione generale del percorso di esecuzione.

---

## Analisi statica di sicurezza

Il repository include controlli statici automatizzati, tra cui:

- **Bandit:** analisi statica del codice Python per individuare pattern potenzialmente rischiosi.
- **Semgrep:** regole mirate per pattern ad alta confidenza, tra cui subprocess con `shell=True`, `os.system`/`os.popen`, esecuzione dinamica e deserializzazione pickle.
- **Gitleaks:** ricerca di segreti e credenziali accidentalmente introdotti nel repository.
- **Dependency audit:** controllo delle dipendenze secondo il workflow configurato.

Un risultato pulito non dimostra l'assenza di vulnerabilità. Le scansioni statiche sono controlli euristici e devono essere interpretate insieme a code review, test, audit delle dipendenze e verifiche operative.

Non caricare artefatti PPO non fidati. Un hash corretto non garantisce che il contenuto sia sicuro da deserializzare.

---

## Contribuire

Le modifiche al repository devono seguire queste regole:

1. Creare un branch dedicato.
2. Mantenere ogni modifica circoscritta a un obiettivo.
3. Non modificare direttamente `main`.
4. Aggiungere test di regressione per i cambiamenti comportamentali.
5. Eseguire i controlli pertinenti senza ripetere inutilmente test già validi.
6. Aprire una Pull Request.
7. Verificare i risultati CI richiesti prima del merge.
8. Verificare commit e stato effettivo dopo il merge.

La matrice CI applicabile comprende Ruff, test Ubuntu, macOS Intel e macOS ARM, oltre ai controlli di sicurezza previsti dai workflow.

Non includere nel repository:

- `.env`;
- API key e secret;
- token o credenziali;
- dati personali non necessari;
- database e runtime locali;
- modelli e artefatti locali non destinati alla distribuzione.

Le directory `logs/` e `models/` devono restare fuori dal versionamento secondo le regole `.gitignore` del progetto.

## Licenza

STMAA è distribuito con licenza MIT. Consultare il file [`LICENSE`](LICENSE) per i dettagli.

---

## Stato documentale

Questo README è la documentazione tecnica primaria del repository.

**Riferimento dello stato progetto:** [Roadmap & Status](ROADMAP.md), versione 3.7, aggiornata al 3 dicembre 2026.  
**Checkpoint operativo precedente:** [STMAA Checkpoint — 30 novembre 2026](docs/STMAA_CHECKPOINT_2026-11-30.md).  
**Checkpoint onboarding corrente:** [STMAA Checkpoint — 1 dicembre 2026](docs/STMAA_CHECKPOINT_2026-12-01.md).  
**Handoff corrente:** [AI Handoff & Continuity — 2 dicembre 2026](docs/STMAA_AI_HANDOFF_2026-12-02.md).  
**Evidenza P4.1:** [Paper Shadow Pilot — 3 dicembre 2026](docs/P4_1_PAPER_SHADOW_PILOT_2026-12-03.md).

Le informazioni su commit, branch, PR, CI e stato del repository riportate nei documenti di audit sono evidenze storiche datate. Non devono essere interpretate come una verifica live del repository o di GitHub.

Per lo stato operativo corrente fanno fede le fonti di progetto aggiornate e, per i fatti tecnici, il repository, i report e le evidenze primarie effettivamente verificati.

STMAA rimane un progetto sperimentale/alpha. Nessuna certificazione indipendente, dichiarazione di live-trading readiness o garanzia di redditività è implicita in questo documento.
