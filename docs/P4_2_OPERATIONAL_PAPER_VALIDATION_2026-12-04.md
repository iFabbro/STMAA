# P4.2 — Operational Paper Validation: esito del tentativo del 4 dicembre 2026

**Stato:** BLOCKED — quotazione/prezzo AAPL non valido  
**Data/ora tentativo:** 4 dicembre 2026, 08:25:56 CET  
**Repository osservato:** `iFabbro/STMAA`  
**Commit osservato prima della documentazione:** `835db19d07b5e2639c3e33e6f9b4e0fce63cbbe5`  
**Ambiente:** Alpaca Paper; nessuna operazione Live

## 1. Esito P4.2

Il comando autorizzato per un singolo BUY Paper limitato a USD 10 è stato avviato:

```bash
uv run --locked python scripts/stmaa_paper_single_buy.py --symbol AAPL --notional-usd 10 --execute-paper-order
```

- Preflight: **PASS 5/5**.
- Piano: AAPL BUY LIMIT DAY, notional massimo USD 10.
- Il percorso di esecuzione ha poi rifiutato la quotazione AAPL: `Invalid latest quote for AAPL: quote has invalid bid/ask or missing timestamp`.
- Il calcolo dell'esposizione si è interrotto con `Cannot safely calculate exposure: missing or invalid recent price for held position AAPL`.

Il blocco è avvenuto durante la validazione del prezzo e il calcolo preventivo dell'esposizione, prima di una conferma di submission da parte dello script. **P4.2 non ha ottenuto un esito BUY confermato ed è classificato BLOCKED.** Le evidenze disponibili sono coerenti con un arresto fail-closed pre-submission; non si formula una dichiarazione assoluta sull'assenza di qualunque ordine senza una ricerca broker temporalmente filtrata.

## 2. Posizione Paper preesistente — evento separato

Uno snapshot Alpaca Paper read-only ha restituito un ordine AAPL già completato il 3 dicembre 2026 alle 19:52:52 UTC:

| Campo | Valore |
|---|---|
| Broker order ID | `e9ce9c0f-bd0b-44a3-93fd-744a2c65e9a0` |
| Client order ID | `stmaa-paper-aapl-20261203-195246-iex` |
| Lato / tipo | BUY / LIMIT |
| Stato | FILLED |
| Quantità | `0.028889209` |
| Prezzo limite | USD 346.15 |
| Prezzo medio di fill | USD 346.102 |
| Fill timestamp | 2026-12-03 19:52:52.243696 UTC |

Lo snapshot mostrava inoltre la posizione AAPL LONG ancora aperta, quantità `0.028889209`, prezzo medio USD 346.102, prezzo corrente USD 346.34 e market value USD 10.005489.

Questa posizione precede il tentativo P4.2 del 4 dicembre e **non costituisce un risultato di P4.2**. La provenienza del client order ID preesistente non è attribuita al tentativo del 4 dicembre. La posizione è mantenuta intatta: nessuna chiusura, vendita, cancellazione, sostituzione o liquidazione è stata eseguita o autorizzata.

## 3. Riconciliazione e limiti dell'evidenza

- Lo snapshot broker era read-only e riportava un ordine AAPL e il relativo fill, entrambi del 3 dicembre.
- Il file locale `logs/execution/broker_state.json` usa schema 2; le mappe `order_submission_unresolved`, `order_submission_confirmed`, `emergency_liquidation_pending` ed `emergency_liquidation_unresolved` risultavano vuote.
- Lo script `scripts/alpaca_paper_state_readonly_reconcile.py` non ha completato la riconciliazione perché accetta solo schema 1. Non è stato modificato né aggirato; nessun dato persistito è stato alterato.
- Non è stata eseguita una ricerca broker con filtro temporale esplicito per dimostrare in modo indipendente l'assenza di ogni eventuale ordine del 4 dicembre. Pertanto la conclusione resta limitata all'errore pre-submission osservato e allo snapshot read-only disponibile.

## 4. Sicurezza e decisione

- L'unica autorizzazione BUY P4.2 è stata consumata dal tentativo del 4 dicembre.
- **Nessun retry, nuovo ordine, cancel, replace, SELL, close o liquidazione è autorizzato.**
- Nessuna modifica a `.env`, configurazione, cap, modello, runtime o stato broker.
- P4.1 resta PASS; P5 resta congelata.
- P4.2 rimane **BLOCKED**. Un eventuale nuovo tentativo richiede una nuova autorizzazione esplicita e separata; non è implicito nella presente registrazione.

