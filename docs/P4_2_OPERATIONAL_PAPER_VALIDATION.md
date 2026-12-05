# P4.2 — Operational Paper Validation

**Stato:** TECHNICAL PREPARATION COMPLETE — AUTHORIZATION PENDING; NOT EXECUTED  
**Data definizione:** 3 dicembre 2026  
**Repository:** `iFabbro/STMAA`  
**Fase precedente:** P4.1 — Paper Shadow Pilot, PASS  
**Perimetro:** Alpaca Paper esclusivamente; una singola submission controllata, subordinata ad autorizzazione esplicita separata.

## 1. Obiettivo

Verificare, in un singolo ciclo controllato, che il percorso di execution STMAA già esistente possa gestire un ordine Paper autorizzato, mantenendo i controlli di rischio, la tracciabilità dell'intent e la coerenza tra stato broker e stato locale.

P4.2 non valuta redditività, qualità predittiva PPO, performance OOS o idoneità al Live Trading. Non autorizza Live Trading, training/tuning/retraining, modifiche ai limiti di rischio o una campagna multi-ordine.

P4.1 resta una prova distinta: ha verificato il percorso Shadow read-only e l'inferenza PPO, non submission, fill o cancellazioni. Non deve essere ripetuto per avviare P4.2.

## 2. Vincoli non negoziabili

- Account Alpaca Paper identificato positivamente prima di qualsiasi azione.
- Nessuna chiamata a endpoint Live e nessuna credenziale Live.
- Nessuna modifica a `.env`, configurazione protetta, capitale, cap, sizing, modello, runtime o holdout.
- Nessun avvio del trading loop o della strategia autonoma; nessun ordine aggiuntivo.
- Una sola submission autorizzata, tramite il percorso STMAA esistente che sarà identificato nella preparazione tecnica.
- Nessun retry automatico dopo timeout, errore di trasporto o risposta ambigua. Prima riconciliare in sola lettura.
- Nessuna liquidazione, chiusura o sostituzione automatica. Un fill inatteso comporta STOP e valutazione separata.
- Cancellazione consentita solo se inclusa esplicitamente nell'autorizzazione e solo per l'ordine identificato.
- Nessuna attività sul broker durante le fasi di definizione e preparazione tecnica.

## 3. Scenari

| ID | Scenario | Attività | Perimetro |
|---|---|---|---|
| S0 | Identità e preflight | Confermare account Paper, stato account, buying power, cap e condizioni di sicurezza. | Read-only; gate obbligatorio immediatamente prima della submission. |
| S1 | Stato iniziale | Acquisire posizioni, ordini aperti, esposizione e stato locale pertinente; verificare coerenza e assenza di ordini preesistenti che rendano ambiguo il test. | Read-only. |
| S2 | Submission singola | Inviare un solo ordine con parametri esattamente corrispondenti all'autorizzazione, usando il percorso STMAA esistente. | Mutazione Paper esplicitamente autorizzata. |
| S3 | Esito ordine | Rilevare lo stato dell'ordine: accettato, rifiutato, aperto, parzialmente eseguito o eseguito. | Read-only dopo la submission. |
| S4 | Cancellazione eventuale | Cancellare l'ordine solo se ancora cancellabile e se la cancellazione è stata autorizzata. Verificare poi lo stato terminale. | Mutazione Paper separatamente autorizzata; non applicabile a un ordine già eseguito. |
| S5 | Riconciliazione finale | Rileggere ordine, posizioni, account ed evidenza locale; correlare gli identificativi e verificare che non restino stati ambigui o ordini aperti non previsti. | Read-only. |
| S6 | Esito ambiguo | In caso di timeout o risposta incerta, non ripetere la submission. Interrompere il flusso e riconciliare in sola lettura; se l'esito resta incerto, classificare BLOCKED. | Nessun retry o intervento correttivo automatico. |

## 4. Preparazione tecnica — completata senza esecuzione

Le PR [#442](https://github.com/iFabbro/STMAA/pull/442), [#443](https://github.com/iFabbro/STMAA/pull/443) e [#444](https://github.com/iFabbro/STMAA/pull/444) sono integrate in `main`; la definizione P4.2 era stata registrata con PR [#441](https://github.com/iFabbro/STMAA/pull/441).

- `scripts/stmaa_paper_single_buy.py` è l'entry point dedicato. Il default esegue preflight Paper read-only e stampa il piano; l'invio richiede `--execute-paper-order`.
- Il perimetro del CLI è un solo BUY LIMIT DAY, un simbolo supportato e notional massimo USD 10. Non supporta SELL, cancel, replace, close, retry o trading loop.
- Il CLI carica l'universo ticker validato dalla configurazione effettiva e lo passa a `BrokerExecutor`, preservando il controllo corporate-action (PR #443).
- `BrokerExecutor.execute_single_buy()` passa dal normale percorso DAY, con Paper mutation guard, lock, intent persistito prima della submission, controlli di rischio esistenti e blocco su ordini aperti o submission irrisolte.
- PR #444 mantiene `delayed_sip` per il monitoraggio e seleziona quote IEX real-time per execution risk marks e limit-price inputs. Restano invariati freshness 300 s, tolleranza timestamp futuro 30 s e spread gates. Quote IEX assente, invalida o non sufficientemente fresca comporta blocco.
- PR #459 (in review): il percorso quote IEX verifica prima la sessione regolare NYSE e restituisce `outside_regular_session` senza interrogare il provider fuori sessione. Non usa feed BOATS/overnight e non abilita `extended_hours`; il percorso DAY resta limitato alla sessione regolare. Test deterministico offline sul timestamp del tentativo del 4 dicembre.
- Dopo l'eventuale submission, `scripts/alpaca_paper_state_readonly_reconcile.py` fornisce la riconciliazione read-only. Non invia/cancella/sostituisce/chiude ordini e non modifica lo stato locale persistito.

**Verifica svolta:** review statica dei percorsi e dei file presenti su `main`. Il CLI non è stato eseguito durante la preparazione; nessuna chiamata broker, submission, cancellazione o mutazione è stata effettuata. Questa review non equivale a un test Paper end-to-end e non dimostra l'accettazione/fill di un ordine.

## 5. Gate di autorizzazione esplicita

La fase di esecuzione non può iniziare finché l'utente non approva esplicitamente un piano completo che riporti almeno:

- account: conferma esplicita che si tratta dell'account Alpaca Paper previsto, senza riportare credenziali o segreti;
- simbolo;
- lato (buy/sell);
- tipo ordine e parametri di prezzo, se applicabili;
- quantità massima e notional massimo in USD;
- durata/validità dell'ordine;
- finestra temporale di esecuzione;
- cap e rischio massimo applicabili, senza modificarli;
- permesso esplicito di submission;
- permesso separato di cancellazione, se previsto;
- gestione autorizzata di rifiuto, ordine ancora aperto, fill parziale, fill completo e timeout.

L'autorizzazione alla submission non implica autorizzazione alla cancellazione, chiusura, liquidazione o apertura di un ordine compensativo. Il permesso di cancellazione non autorizza altre modifiche all'ordine. Se l'ordine viene eseguito, non si presume autorizzata la chiusura della posizione risultante.

## 6. Criteri di accettazione

| Gate | Criterio | Condizione di superamento |
|---|---|---|
| G1 | Identità e preflight | Account Paper confermato; controlli obbligatori PASS; nessuna condizione di rischio o stato non verificabile. |
| G2 | Stato iniziale | Posizioni, ordini aperti, esposizione e stato locale acquisiti e coerenti; nessuna ambiguità preesistente. |
| G3 | Perimetro autorizzato | Simbolo, lato, tipo, quantità, notional e finestra corrispondono esattamente all'autorizzazione; cap esistenti rispettati. |
| G4 | Unicità submission | Una sola submission; nessun retry/duplicato; identificativo broker correlato all'intent locale. |
| G5 | Esito ordine | Stato finale verificato. Se cancellazione autorizzata e necessaria, cancellazione confermata. Ogni fill o fill parziale è identificato e riconciliato; nessun ordine aperto inatteso. |
| G6 | Persistenza e riconciliazione | Stato broker e stato locale coerenti; eventi e identificativi necessari persistiti; integrità delle evidenze locali verificata senza alterare dati runtime non pertinenti. |
| G7 | Rispetto dei vincoli | Nessuna azione non autorizzata, nessun accesso Live, nessun avvio del trading loop, nessuna modifica a configurazione o limiti protetti. |

Un gate non verificabile non è PASS. Qualsiasi ordine duplicato, fill inatteso, superamento del limite autorizzato, identità account incerta o divergenza non risolta impone STOP e classificazione FAIL o BLOCKED. Non tentare una correzione automatica.

## 7. Gestione degli esiti

- **Rifiutato:** conservare la risposta e riconciliare lo stato; nessun nuovo tentativo nella stessa sessione.
- **Aperto/non eseguito:** cancellare solo se autorizzato; altrimenti fermarsi e richiedere una decisione.
- **Fill parziale:** STOP; documentare quantità eseguita e residua, riconciliare read-only. Nessuna cancellazione o chiusura implicita.
- **Fill completo:** STOP dopo la riconciliazione; documentare la posizione risultante. Nessuna chiusura implicita.
- **Timeout/risposta ambigua:** non ripetere la submission; verificare in sola lettura usando l'identificativo disponibile. Se non risolvibile, BLOCKED.
- **Ordine duplicato, cap violato o account errato:** STOP immediato; nessuna azione compensativa automatica.

## 8. Evidenze e report finale

Il report P4.2 dovrà riportare:

- commit e versione del codice effettivamente usati;
- data/finestra e identificazione non sensibile dell'ambiente Paper;
- testo/ambito dell'autorizzazione e parametri autorizzati;
- comandi effettivamente eseguiti e scenario associato;
- stato iniziale e finale di account, posizioni e ordini;
- identificativi intent/client order/broker order, senza segreti;
- quantità richiesta, eseguita e residua, prezzo medio se disponibile;
- esito G1–G7 con riferimenti alle evidenze;
- log/DB locali pertinenti e relativi hash, senza committare database runtime, log sensibili o `.env`;
- anomalie, limiti e rischi residui.

Esiti ammessi: `PASS`, `PASS WITH RESIDUAL RISKS`, `FAIL`, `BLOCKED`, `NOT TESTED`. Non dichiarare PASS sulla base della sola accettazione della submission.

## 9. Sequenza e stato

1. **Definizione/documentazione:** questo documento viene proposto tramite branch e PR; nessuna attività broker.
2. **Preparazione tecnica:** identificazione statica dei percorsi e dei comandi esistenti; nessuna esecuzione.
3. **Gate di autorizzazione:** presentazione di un piano esecutivo concreto e attesa di autorizzazione esplicita.
4. **Esecuzione P4.2:** solo dopo autorizzazione, preflight, singola submission, eventuale cancellazione autorizzata e riconciliazione read-only.
5. **Chiusura:** report, verifica delle evidenze e aggiornamento di Roadmap e Handoff.

**Stato corrente:** `TECHNICAL PREPARATION COMPLETE — AUTHORIZATION PENDING; NOT EXECUTED`. Restano da ottenere l'autorizzazione ordine-specifica e, solo successivamente, eseguire il singolo ciclo P4.2. Nessuna attività broker è autorizzata dal completamento della preparazione tecnica.
