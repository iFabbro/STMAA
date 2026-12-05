# PPO Next Generation — Roadmap di ricerca e sviluppo

**Stato:** N1 CLOSED — PASS WITH RESIDUAL RISKS; N2 NEXT — NOT STARTED  
**Baseline main verificata:** `3b5896696baa29f3f39fa0da0bc97fd90f0a223e` (merge PR #457)  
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
**Stato: CLOSED — PASS WITH RESIDUAL RISKS**

Specifica canonica dettagliata: [`N1_MARKET_DATA_CONTRACT.md`](N1_MARKET_DATA_CONTRACT.md), contract `1.0.0-draft`. La sezione seguente mantiene le decisioni sintetiche e i gate operativi.

#### N1.1 — Modello canonico dei dati

Il contratto v1 usa una struttura normalizzata e indipendente dal provider. Ogni barra è identificata da `(instrument_id, session_date, timeframe)` e contiene:
- `open`, `high`, `low`, `close`: prezzi osservati non rettificati (*as-traded*), in valuta dello strumento;
- `volume`: volume della sessione espresso in unità negoziate secondo la definizione del provider;
- `bar_start_at`, `bar_end_at`, `available_at`: timestamp timezone-aware in UTC; `session_date` resta la data di negoziazione nel fuso dell'exchange;
- `instrument_id`, ticker valido in quella data, MIC/exchange, currency e timeframe;
- metadati di acquisizione: provider, feed, endpoint/prodotto dati, adjustment mode, retrieved_at, versione dello schema, hash del payload originale e identificativo del batch.

OHLCV grezzo e payload originale sono immutabili dopo l'acquisizione. Correzioni del provider producono una nuova versione del batch, non una riscrittura silenziosa della provenienza precedente.

#### N1.2 — Prezzi, adjustment e corporate actions

**Decisione D-001:** conservare come fonte canonica OHLCV *unadjusted/as-traded*. Non usare una serie provider-adjusted come prezzo di fill o come unica fonte storica.

- Le feature del nuovo PPO partono dai dati grezzi e applicano trasformazioni causali esplicite.
- Split/reverse split sono eventi datati: al momento efficace aggiornano quantità detenute e riferimento di costo del ledger; non si applica retroattivamente al passato un fattore derivato da eventi futuri.
- Dividendi cash sono accrediti/addebiti del ledger alla data/evento previsto dal contratto; il movimento ex-dividend resta visibile nella serie di mercato.
- Spin-off, merger, symbol change, delisting e altre azioni non rappresentabili con regole certe mettono lo strumento in stato non negoziabile/UNKNOWN finché il relativo evento non è modellato.
- Si possono derivare serie normalizzate per analisi/feature, ma devono essere distinte dai dati canonici, versionate e riproducibili a partire da OHLCV + eventi. Nessuna serie derivata può diventare prezzo di esecuzione.

**Motivazione:** evita che prezzi rettificati con conoscenza di eventi futuri contaminino il replay storico e mantiene separati osservazione, accounting ed esecuzione. I dettagli contabili degli eventi saranno implementati e testati nel ledger N3/N5.

#### N1.3 — Tempo, calendario e disponibilità

**Decisione D-002:**
- Prima versione: barre daily per strumenti azionari USA, calendario ufficiale della relativa sessione regolare; extended-hours escluse.
- I timestamp sono timezone-aware; UTC per ordinamento e join, timezone dell'exchange per session date e calendario. Vietato convertire timestamp in indici naive.
- `available_at` è il primo istante in cui la barra completa può essere consumata dalla policy: non prima della chiusura della sessione e della disponibilità del dato secondo la regola di ingestione documentata.
- Una decisione basata sulla barra t avviene solo dopo `available_at(t)`; l'esecuzione simulata più precoce è nella successiva sessione negoziabile. Il fill price preciso è definito in N5, non dal contratto dati.
- Il calendario distingue festività/chiusure ufficiali da barre attese ma mancanti. Una sessione chiusa non è un dato mancante.
- Nessun forward-fill OHLCV, volume o barra sintetica per rendere negoziabile una sessione assente.

#### N1.4 — Allineamento multi-asset e universo storico

- Ogni strumento mantiene i propri timestamp di disponibilità. L'allineamento usa la sequenza completa delle sessioni NYSE nell'intervallo e produce un pannello date-major con una cella esplicita per ogni strumento/sessione.
- `InstrumentCoverage` registra le date effettive inclusive di listing e delisting. Le celle fuori dall'intervallo attivo sono `pre_listing` o `post_delisting`; una barra che contraddice tali date viene rifiutata.
- Gli stati ammessi nel pannello sono `tradable`, `non_tradable`, `halted_no_trade`, `pre_listing`, `post_delisting` e `provider_missing`. `halted_no_trade` richiede fonte e SHA-256 dell'evidenza; un'omissione provider non può essere interpretata come halt.
- Una sessione attesa di uno strumento attivo senza barra valida né evidenza esplicita è `provider_missing`, quality failure e causa il blocco fail-closed predefinito. Il risultato diagnostico conserva tutte le celle; non contiene barre riempite o sintetiche.
- Date di calendario mancanti nella sequenza attesa, barre fuori intervallo o fuori dalle date attive, duplicati e record corrotti sono rifiutati.
- **Decisione D-003:** l'universo deve essere point-in-time, includendo strumenti successivamente delistati e cambi di simbolo quando i dati verificabili esistono. Non è consentito ricostruire il passato usando soltanto i ticker sopravvissuti oggi.
- Se la copertura point-in-time o gli eventi di delisting non sono disponibili/verificabili, il dataset e il manifest devono dichiarare `UNKNOWN`; non si può affermare che l'esperimento sia libero da survivorship bias.

#### N1.5 — Quality gates

Per ogni batch e barra:
- schema, tipi, valori finiti, prezzi strettamente positivi e volume non negativo;
- `high >= max(open, close, low)` e `low <= min(open, close, high)`;
- chiave strumento/sessione/timeframe univoca, ordinamento crescente e nessun duplicato;
- calendario NYSE completo, sessioni festive/early-close e timezone/DST coerenti;
- timestamp UTC causali e disponibilità non anteriore alla chiusura della sessione;
- corporate actions collegate a strumento, tipo, effective date, fonte e hash;
- allineamento multi-asset con listing/delisting differenti, halt documentati, omissioni provider e nessun forward-fill;
- raw snapshot immutabile, canonical JSONL deterministico, row count/byte size/hash e manifest verificabile;
- versioni calendario/timezone registrate; valori non disponibili esplicitamente `UNKNOWN`.

Dati invalidi, ambigui o mancanti non vengono corretti per supposizione: il batch fallisce o viene isolato con stato esplicito. Nessuna barra o prezzo sintetico è ammesso.

#### N1.6 — Perimetro v1 e uscita

- Timeframe daily; azioni USA; sessione regolare; OHLCV unadjusted; corporate actions esplicite.
- Provider dietro adapter: la semantica canonica non deve dipendere dal formato proprietario. La scelta del provider concreto e la verifica della copertura storica/licenza sono prerequisiti per il dataset, non assunzioni del contratto.
- Multi-timeframe, intraday, extended-hours e strumenti non azionari sono fuori dal primo incremento.

**Uscita N1 — VERIFICATA:** schema dati versionato, adapter/provider contract, calendario/session resolver, validator, allineamento multi-asset e fixture offline. I quality gates coprono OHLC invalidi, duplicati, sequenza NYSE/festività/early-close/DST, timestamp e disponibilità causale, corporate actions causali, listing/delisting, halt documentati, omissioni provider, persistenza canonica e manifest di provenienza. CI PR #457: Ruff, Ubuntu, macOS ARM, macOS Intel, Secrets scan, Security Baseline e Security Static Analysis tutti `completed/success`. Nessun accesso broker, Paper o training.

**Rischi residui N1:** nessuna integrazione concreta di un provider esterno né verifica indipendente della copertura storica. Copertura point-in-time dell'universo/delisted, corporate actions upstream e raw payload row count restano `UNKNOWN`; non dichiarare il dataset completo o privo di survivorship bias.

### N2 — Feature OHLCV e pattern numerici
**Stato: NOT STARTED — prossimo task approvato dopo la chiusura N1**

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
| CP-001 | 2026-12-02 | DESIGN COMPLETE | Specifica `N1_MARKET_DATA_CONTRACT.md` (commit `c9d4b02d88526492af9727bb9bcf86e32949cda7`): raw as-traded OHLCV, corporate actions esplicite e causali, timestamp UTC con `available_at`, calendario exchange, universo point-in-time e quality gates fail-closed. Implementazione e verifica copertura provider ancora pending. |
| CP-002 | 2026-12-05 | PARTIAL IMPLEMENTATION | PR #428 merged in `main` at `b867685332e8506ade33957699bdb8c5857963ce`: canonical bar/corporate-action models, NYSE session resolver, fail-closed validators and focused offline tests. PR #456 subsequently added provider-neutral daily-bars/corporate-actions request contracts and immutable raw response metadata. No concrete provider integration, historical coverage claim, broker access or training. |
| CP-003 | 2026-12-05 | IMPLEMENTATION COMPLETE | PR #457 head `49487ec847c97cc1c1a99e0112ee27efe30b228e` integrated by squash merge `3b5896696baa29f3f39fa0da0bc97fd90f0a223e`. Implements date-major multi-asset alignment, explicit listing/delisting and sourced halt/no-trade/provider-missing states, complete NYSE session validation, causal availability/action filters, causal split feature normalization with immutable raw execution bars, canonical content-addressed JSONL artifacts, corporate-action raw/canonical lineage, deterministic manifest v2 and calendar/timezone-version metadata. CI run `47532059080`: Ruff, Ubuntu, macOS ARM and macOS Intel all success; Secrets scan, Security Baseline and Security Static Analysis success. External provider integration and historical point-in-time/corporate-action coverage remain unverified/`UNKNOWN`; raw payload row count remains `UNKNOWN`. No broker, Paper or training. |

## 6. Registro decisioni aperte

| ID | Decisione | Stato |
|---|---|---|
| D-001 | Policy di adjustment e coerenza prezzi osservati/esecuzione | DECIDED — canonical unadjusted/as-traded OHLCV; corporate actions explicit and causal |
| D-002 | Calendario, timezone e disponibilità temporale delle barre | DECIDED — daily regular US sessions; timezone-aware UTC timestamps plus exchange session date and available_at |
| D-003 | Universo storico point-in-time e trattamento delisting | DECIDED — required where verifiable; actual provider/history coverage remains a dataset gate |
| D-004 | Definizioni esatte e finestre dei pattern numerici | OPEN — N2 |
| D-005 | Unità, segni e campi completi dello stato portafoglio | OPEN — N3 |
| D-006 | Limiti long/short, borrow e margine | OPEN — N4 |
| D-007 | Fill, spread, slippage, liquidità e ordini parziali | OPEN — N5 |
| D-008 | Formula reward e criteri statistici OOS | OPEN — N6 |

---

**Regola di manutenzione:** aggiornare questo file nello stesso branch a ogni checkpoint approvato. Non sovrascrivere decisioni storiche: registrare la modifica, la motivazione e l'evidenza. La roadmap non autorizza da sola training, Paper o modifiche al PPO esistente.
