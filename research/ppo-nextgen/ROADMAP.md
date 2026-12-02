# PPO Next Generation — Roadmap di ricerca e sviluppo

**Stato:** ACTIVE — progettazione delle fondamenta  
**Branch:** `research/ppo-nextgen-foundations`  
**Baseline:** `main` al commit `ccd49ef27d735b6fc7cd17decb734760ad743efc`  
**Scopo:** sviluppare una nuova linea PPO isolata, senza modificare o sovrascrivere il modello PPO attuale.

Questa roadmap appartiene esclusivamente al nuovo PPO. È il registro operativo vivo del progetto: aggiornarla a ogni checkpoint significativo, mantenendo cronologia, decisioni, evidenze, rischi e stato. Non sostituisce la Roadmap generale STMAA.

---

## 1. Mandato e confini

Costruire un agente PPO che apprenda da:
1. dati di mercato OHLCV completi, coerenti e temporalmente corretti;
2. stato osservabile e completo del portafoglio;
3. un simulatore di trading realistico, deterministico nei test e privo di look-ahead;
4. pattern di mercato rappresentati inizialmente con feature numeriche causali.

Il PPO attuale resta congelato e immutato come baseline di confronto. Nuovi modelli, dataset, esperimenti e metriche devono avere percorsi e identificativi distinti.

**In questa fase:** progettazione, contratti, implementazione isolata e test mock/offline delle fondamenta. Nessun addestramento, tuning, accesso al broker o operazione Paper fino al superamento dei gate indicati qui e alla definizione/approvazione del protocollo sperimentale.

**Esclusioni:** modifiche a `.env`, account Paper, runtime e modelli esistenti, caps/configurazioni protette, holdout STMAA e pipeline operative del PPO attuale. Nessuna modifica diretta a `main`.

## 2. Architettura target

```text
Market data (OHLCV + provenance)
          |
          v
Canonical data contract + quality gates
          |
          v
Causal feature pipeline
  - price/volume features
  - numerical pattern features
  - rolling market context
          |
          +------------------------------+
                                         |
Portfolio ledger/state -----------------+
  - cash, equity, holdings, exposure     |
  - PnL, costs, orders, constraints      |
                                         v
                              Observation builder
                                         |
                                         v
                              PPO feature extractor
                                         |
                                         v
                              Target portfolio actions
                                         |
                                         v
                              Risk / feasibility layer
                                         |
                                         v
                              Trading simulator
  - next-bar execution, fills, costs, corporate actions
  - cash/positions/margin/borrow accounting
                                         |
                                         v
                              Reward + audit trail
```

Componenti separati e testabili: data contract, feature/pattern pipeline, portfolio state, action contract, execution simulator, reward, episode/split manager e PPO adapter. Il modello non deve contenere logica nascosta di accounting o execution.

## 3. Workstream e checkpoint

### N0 — Baseline e isolamento
**Stato: IN PROGRESS**

- Branch dedicato dalla baseline main verificata.
- Preservare il PPO esistente, i suoi artefatti, protocollo e risultati.
- Inventariare solo i moduli PPO/data/simulator necessari alla nuova linea.
- Definire naming/versioning separato per dataset, observation schema, action schema, simulator e model artifacts.

**Uscita:** branch isolato e roadmap presente; nessuna modifica al PPO legacy.

### N1 — Contratto dati OHLCV
**Stato: NOT STARTED**

Dati canonici per ogni simbolo e barra:
- timestamp con timezone/sessione esplicita e ordinamento strettamente crescente;
- Open, High, Low, Close, Volume obbligatori, numerici e validati;
- controlli OHLC coerenti (High >= Open/Close/Low; Low <= Open/Close/High), prezzi positivi e volume non negativo;
- provider, feed, timeframe, adjustment policy, retrieval time, simbolo e hash/provenance;
- gestione esplicita di sessioni, festività, dati mancanti, duplicati e corporate actions;
- nessun forward-fill dei prezzi o del volume per creare barre negoziabili;
- allineamento multi-asset senza usare dati futuri: una barra è disponibile solo dopo la sua chiusura e il suo timestamp di disponibilità;
- separazione rigorosa tra prezzi/feature usati per osservare e prezzi usati per eseguire.

La prima versione mantiene il timeframe daily e la convenzione di esecuzione dichiarata dal simulatore. Multi-timeframe e fonti aggiuntive sono fuori dal primo incremento.

**Decisioni da fissare prima dell'implementazione:** policy di adjustment coerente per feature, valorizzazione del portafoglio ed execution; calendario/sessioni; comportamento per simboli non ancora quotati o delistati; regole di disponibilità temporale dei dati.

**Uscita:** schema versionato, validatori, dataset fixture e test per dati invalidi/mancanti/duplicati, timestamp e allineamento.

### N2 — Feature OHLCV e pattern numerici
**Stato: NOT STARTED**

Conservare OHLCV grezzo nel dataset; costruire feature causali e versionate. Prima famiglia:
- rendimenti e gap su più finestre;
- body, range, upper/lower wick e rapporti normalizzati;
- range expansion/compression e volatilità realizzata;
- trend/momentum e distanza da massimi/minimi rolling;
- breakout/breakdown rispetto a finestre passate;
- volume relativo rispetto alla propria storia, dollar volume e variazioni di volume;
- relazioni prezzo-volume e indicatori tecnici solo se aggiungono informazione non duplicata.

Pattern iniziali da codificare numericamente: engulfing, doji, hammer/shooting-star-like, inside/outside bar, breakout, pullback, range compression/expansion e sequenze di massimi/minimi crescenti o decrescenti. Le definizioni devono essere algoritmiche, parametrizzate e documentate; non etichette soggettive.

Regole:
- ogni feature al tempo t usa esclusivamente dati disponibili fino a t;
- finestre rolling senza centratura e senza leakage;
- normalizzazione fit solo sul training split e poi congelata per validation/test;
- valori mancanti espliciti e gestione fail-closed, mai riempimenti che introducano futuro;
- pattern come descrittori, non come segnali predittivi presunti;
- test di causalità: alterare dati futuri non deve cambiare feature passate.

**Uscita:** feature registry/versione, definizioni/formule, test causali e report di copertura; nessuna affermazione di alpha senza OOS.

### N3 — Stato del portafoglio
**Stato: NOT STARTED**

L'osservazione deve rappresentare lo stato necessario a prendere decisioni senza ricostruzioni implicite. Campi minimi:
- cash, equity/net liquidation value, buying power e cash disponibile;
- quantità per simbolo, prezzo medio/costo base, valore di mercato e peso corrente;
- PnL realizzato e non realizzato, rendimento della posizione e durata/age;
- gross/net exposure, esposizione long e short, leva e concentrazione;
- peak equity e drawdown corrente;
- ordini aperti, quantità residua, stato e intent pendenti/non risolti;
- commissioni, slippage e altri costi accumulati;
- per posizioni short: quantità presa a prestito, disponibilità borrow, costo borrow maturato, requisiti di margine e liquidazione.

Tutti i campi devono avere unità, segno, precisione, timestamp e regole per UNKNOWN/non disponibile. Lo stato osservato deve corrispondere al ledger del simulatore e riconciliarsi dopo ogni fill, costo, corporate action e chiusura barra.

**Uscita:** schema di stato versionato, invarianti contabili e test di riconciliazione dopo acquisti, vendite, short, coperture, costi e variazioni di prezzo.

### N4 — Action space e vincoli
**Stato: NOT STARTED**

Separare l'azione grezza della policy dall'ordine eseguibile. L'interfaccia target è un vettore di pesi target per simbolo; il contratto deve poter rappresentare esposizione long e short, senza clipping silenzioso dei valori negativi.

Prima di abilitare short:
- definire limiti long/short, gross/net exposure e leva;
- modellare disponibilità e costo borrow, margin requirement, short-sale restrictions e forced buy-in/liquidation;
- rifiutare o ridurre in modo deterministico azioni non fattibili, registrando il motivo;
- confrontare esplicitamente baseline long-only e configurazione long/short.

Il simulatore non deve consentire posizioni short solo perché lo spazio azioni le rappresenta: l'abilitazione richiede accounting e vincoli completi.

**Uscita:** action schema versionato, trasformazione deterministica, test su azioni estreme, vincoli e assenza di clipping asimmetrico nascosto.

### N5 — Simulatore di trading
**Stato: NOT STARTED**

Il simulatore è la fonte di verità per cash, posizioni, equity, fills e reward. Deve includere:
- decisione dopo la chiusura della barra t ed esecuzione non prima della barra successiva secondo una regola esplicita;
- fill price, spread/slippage e commissioni modellati separatamente;
- impatto/limiti di liquidità e partecipazione al volume, se supportati dai dati;
- quantità intere o frazionarie secondo una policy esplicita;
- corporate actions e coerenza tra serie adjusted e prezzi di esecuzione;
- accounting long e short, borrow, margine e liquidazioni se short è attivo;
- ordini parziali/non eseguiti e stato pending, senza fill retroattivi;
- stop/termination, insolvenza e condizioni di mercato non negoziabile;
- log deterministico di decisioni, ordini simulati, fill, costi, equity e motivazioni.

Con sole barre daily OHLCV non è possibile ricostruire il percorso intraday né l'ordine degli eventi dentro la candela. Non simulare stop/limit intrabar con precisione fittizia: usare regole conservative dichiarate o rimandare tali ordini.

**Uscita:** test unitari del ledger e del ciclo ordine-fill-costi, test di casi limite e replay deterministico su fixture sintetiche.

### N6 — Reward, episodi e split temporali
**Stato: NOT STARTED**

- Reward primario trasparente basato sul rendimento netto del portafoglio dopo tutti i costi contabilizzati.
- Penalità per rischio/drawdown solo se motivate, formalizzate e confrontate con reward baseline; evitare doppi conteggi e reward hacking.
- Episodi e finestre di training definiti senza mescolare casualmente il tempo.
- Split cronologici train/validation/test; test OOS intatto e non usato per scegliere feature o iperparametri.
- Normalizzatori e trasformazioni stimati esclusivamente sul training.
- Nessun dato del periodo di validazione/test deve influenzare osservazioni, feature, reward o stato precedente.
- Valutazione multi-seed e benchmark comparabili con esposizione, costi e vincoli coerenti.

**Uscita:** protocollo sperimentale preregistrato con ipotesi, benchmark, costi, metriche, criteri statistici e regole di stop prima di qualsiasi training.

### N7 — Integrazione PPO e training controllato
**Stato: BLOCKED — dipende da N1–N6 e da autorizzazione del protocollo**

- Nuovo adapter PPO e feature extractor senza cambiare il PPO legacy.
- Artifact path, manifest, observation/action schema e metadata distinti.
- Training riproducibile con seed, config immutabile, dataset hash e codice identificato.
- Checkpoint con metriche train/validation e tracciabilità completa.
- Nessun accesso al broker; training offline su dataset versionati.

**Uscita:** primo training ammesso solo dopo review delle fondamenta, protocollo approvato e gate esplicito.

### N8 — Valutazione OOS e decisione
**Stato: NOT STARTED**

Valutare rendimento netto, drawdown, volatilità, turnover, esposizione, costi, stabilità multi-seed, sensibilità ai regimi e confronto con benchmark semplici. Riportare intervalli/incertezza e risultati per fold; niente promozione del modello sulla base di un singolo seed o di una singola metrica.

**Uscita:** decisione documentata: scartare, iterare tramite nuovo protocollo o mantenere il modello sperimentale. Nessuna promozione automatica al runtime STMAA.

## 4. Criteri trasversali di qualità

- Nessun look-ahead o leakage tra split.
- Accounting conservativo e riconciliabile.
- Costi applicati una sola volta e al momento corretto.
- Stesse regole di simulazione per PPO e benchmark comparabili.
- Riproducibilità da dataset/config/codice/seed identificati.
- Fail-closed su dati, stato o parametri non validi.
- Test mock/offline; nessun broker access.
- Compatibilità e dipendenze del PPO legacy non alterate senza motivazione.
- Ogni modifica sostanziale aggiorna questa roadmap con checkpoint, evidenza, decisione e rischio residuo.

## 5. Registro checkpoint

| ID | Data | Esito | Evidenza / decisione |
|---|---|---|---|
| CP-000 | 2026-12-02 | BRANCH CREATED | Branch dedicato creato dalla baseline main `ccd49ef27d735b6fc7cd17decb734760ad743efc`. |
| CP-001 | — | PENDING | Approvazione/implementazione del contratto dati N1. |

## 6. Registro decisioni aperte

| ID | Decisione | Stato |
|---|---|---|
| D-001 | Policy di adjustment e coerenza prezzi osservati/esecuzione | OPEN — N1 |
| D-002 | Calendario, timezone e disponibilità temporale delle barre | OPEN — N1 |
| D-003 | Universo storico point-in-time e trattamento delisting | OPEN — N1 |
| D-004 | Definizioni esatte e finestre dei pattern numerici | OPEN — N2 |
| D-005 | Unità, segni e campi completi dello stato portafoglio | OPEN — N3 |
| D-006 | Limiti long/short, borrow e margine | OPEN — N4 |
| D-007 | Fill, spread, slippage, liquidità e ordini parziali | OPEN — N5 |
| D-008 | Formula reward e criteri statistici OOS | OPEN — N6 |

---

**Regola di manutenzione:** aggiornare questo file nello stesso branch a ogni checkpoint approvato. Non sovrascrivere decisioni storiche: registrare la modifica, la motivazione e l'evidenza. La roadmap non autorizza da sola training, Paper o modifiche al PPO esistente.
