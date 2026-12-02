# STMAA — Roadmap operativa

**Versione:** 3.0 — rebaseline repository del 2 dicembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline verificata:** `main` — `8c9b8c82fa9d8e80a7be0886271ef29e48c511dc`  
**Ultima PR merged:** [#426 — close P2 onboarding](https://github.com/iFabbro/STMAA/pull/426)  
**Documentazione tecnica primaria:** [README.md](README.md)  
**Handoff corrente:** [docs/STMAA_AI_HANDOFF_2026-12-02.md](docs/STMAA_AI_HANDOFF_2026-12-02.md)

Questa versione sostituisce la precedente roadmap operativa e i suoi aggiornamenti cumulativi. La cronologia precedente resta recuperabile tramite Git; non viene cancellata la storia delle decisioni o delle evidenze.

---

## 1. Baseline e stato effettivo

La baseline è stata ricostruita dal repository GitHub, non dedotta dalla data scritta nei vecchi documenti.

| Dato | Evidenza |
|---|---|
| Branch di riferimento | `main` |
| Commit corrente | `8c9b8c82fa9d8e80a7be0886271ef29e48c511dc` |
| Ultimo merge | PR #426, 1 dicembre 2026 |
| Head PR #426 | `7f03c499b0658049366ea5093ee34013c13a53d6` |
| CI/security PR #426 | 9 check completati con `success` sul PR head: tre piattaforme test, Ruff, Gitleaks, dependency audit, Bandit e Semgrep |
| File tracciati | 276 |
| File Python | 215: 76 applicativi e 139 file di test |

La PR #426 è documentale: registra la chiusura di P2 sulla base delle prove raccolte e imposta P3 come attività successiva. Non ha modificato codice applicativo, configurazione, runtime, modelli o stato broker.

### Stato delle fasi di prodotto

| Fase | Stato corrente | Evidenza / limite |
|---|---|---|
| P1 — Distribuzione e caricamento PPO | **CLOSED — PASS** | Checkpoint 1 dicembre: installazione da clone pulito, SHA-256 verificato, vero `PPOAgent.load()` / `stable_baselines3.PPO.load()`, validazione e inferenza deterministica. |
| P2 — First-run onboarding | **CLOSED — PASS WITH RESIDUAL RISKS** | PR #426; wizard, Doctor 12/12 e Paper preflight 5/5. Residui espliciti nel checkpoint: wizard isolato in root temporanea perché il clone conteneva già `.env`; nessun feed test indipendente dichiarato. |
| P3 — Affidabilità operativa | **ACTIVE — NEXT TASK** | È il task approvato dalla PR #426. Il primo gap da chiudere è backup/restore generale in ambiente isolato. |
| P4 — Validazione Paper controllata | NOT STARTED | Solo dopo P3; mock/offline e preflight prima di qualsiasi test Paper autorizzato. |
| P5 — Ricerca quantitativa PPO | DEFERRED / FROZEN | Nessun training, tuning o retraining. Serve una decisione quantitativa motivata sulla base del protocollo e delle evidenze A04. |

P1 e P2 non devono essere riaperti né ripetuti senza una regressione, una modifica pertinente o evidenza che invalidi i risultati esistenti.

---

## 2. Architettura e perimetro del repository

L'inventario completo del tree GitHub sulla baseline indicata comprende 276 file. Le aree applicative sono:

- **Entry point e onboarding:** `first_run.py`, `doctor.py`, `paper_preflight.py`, `paper_state_bootstrap.py`, `trade.py`, `train.py`, `hub.py`.
- **Agenti e PPO:** ambiente di trading, caricamento/salvataggio del modello, shadow collector, ledger, snapshot, replay ed evaluator.
- **Dati:** Alpaca feed, contratti OHLCV, feature engineering, processing e provenance dei dataset.
- **Strategia e rischio:** interfaccia dei pesi, risk overlay e limiti di esposizione.
- **Execution:** BrokerExecutor, riconciliazione corporate actions, DAY/OPG, sizing, notional cap, preflight e recovery.
- **Persistenza e operatività:** SQLite logger, monitoring snapshot, Paper soak monitor/provider/runner/stop controller/report, metriche.
- **Dashboard:** provider locali read-only e viste Textual.
- **Ricerca e backtest:** benchmark, metriche, walk-forward e research protocol.
- **Qualità e sicurezza:** 139 file di test, workflow CI multipiattaforma, Ruff, Gitleaks, Bandit, Semgrep e dependency audit.

### Evidenze tecniche riutilizzabili

| Area | Stato del codice e dei test | Limite da non confondere |
|---|---|---|
| PPO artifact integrity | SHA-256, filename content-addressed, manifest, buffer verificato prima della deserializzazione, lock e pruning fail-closed; test estesi in `src/tests/test_ppo_agent.py`. | Non equivale a backup dell'intera applicazione. |
| PPO distribution | Installer Release verifica dimensioni e hash, pubblica la generazione e cambia atomicamente il manifest; tenta il rollback del manifest precedente se la pubblicazione fallisce. Test in `src/tests/test_ppo_artifact_distribution.py`. | Copre il modello, non un aggiornamento automatico del codice applicativo. |
| Market data | Retry limitati per errori di trasporto, timeout/deadline, controlli su sessione giornaliera, dati mancanti e quote stale/invalide. | I test mock non garantiscono disponibilità continua del provider esterno. |
| Broker execution | Intent persistiti, client order ID, riconciliazione read-only e verifica di identità/quantità/lato/tipo/stato; esito ambiguo o non verificabile resta bloccato. | Nessuna campagna completa di fault injection contro un broker reale. |
| Broker state persistence | Schema/versione, revision check, scrittura temporanea, fsync, atomic replace e directory fsync; stato corrotto o incoerente blocca l'esecuzione. | La persistenza atomica non crea una copia di backup ripristinabile. |
| SQLite/process lifecycle | Transazioni con rollback anche su interrupt; PID + process start token; le run vengono marcate failed solo se il proprietario è provatamente terminato. | Non esiste un backup/restore applicativo del database; il recovery di una run non equivale a riprendere la stessa sessione. |
| Dashboard | Provider locali read-only; dati mancanti/incoerenti sono rappresentati come UNKNOWN/INVALID/STALE. | Le scritture del lifecycle di sessione in `hub.py` sono distinte dai provider read-only. |
| Dataset provenance | Snapshot immutabili e manifest con hash. | Sono snapshot di lineage/dataset, non backup di broker state, SQLite e runtime. |

Il modulo `src/execution/broker_executor.py` è esteso e concentra molte responsabilità. A06 è già chiuso con rischi residui: non avviare un refactor generale o riaprire A06 per ragioni di manutenibilità senza un blocker concreto.

---

## 3. P3 — Affidabilità operativa: matrice aggiornata

P3 mantiene esattamente gli scenari già approvati nella roadmap precedente. La nuova analisi distingue ciò che è già coperto da ciò che manca, evitando di trasformare ogni scenario in una nuova campagna di test.

| Scenario P3 | Valutazione | Evidenza / gap residuo |
|---|---|---|
| Backup e ripristino | **GAP — PRIORITÀ 1** | Non è presente un meccanismo generale che produca un backup coerente e dimostri il ripristino dello stato applicativo. SQLite, broker state JSON, monitoring snapshot e artefatti PPO hanno persistenza/snapshot separati, non una procedura unica di recovery. |
| Aggiornamento e rollback | **PARTIAL** | Il ciclo di aggiornamento/rollback degli artefatti PPO è implementato e testato. Manca una procedura operativa completa e riproducibile per aggiornamento e rollback del checkout applicativo con dipendenze bloccate. Non serve introdurre un auto-updater. |
| Modello mancante/corrotto | **COVERED IN TEST** | I test PPO verificano manifest, digest, path, symlink, deserializzazione del buffer verificato, salvataggio interrotto e caricamento. Riutilizzare queste prove. |
| Dati mancanti/obsoleti | **COVERED IN TEST** | Feed e contratti dati applicano controlli su simboli mancanti, sessioni stale, quote non valide e timeout; riutilizzare i test pertinenti. |
| Timeout e risultati broker ambigui | **COVERED IN MOCK/READ-ONLY SCOPE** | Intent persistiti e riconciliazione idempotente sono coperti da regressioni. Rimane il limite dichiarato: nessuna fault injection completa contro Alpaca reale. |
| Database/processi bloccati | **PARTIAL** | Lock execution host-local e recovery delle run orfane sono implementati e testati. Va verificato in ambiente temporaneo il comportamento di contesa/errore SQLite e documentata la procedura operatore; nessun test deve coinvolgere il DB runtime. |
| Gestione incidenti | **GAP** | Non è presente un runbook operativo unico con arresto, conservazione delle prove, verifica dello stato, riconciliazione, escalation e condizioni per la ripresa. |

### P3.1 — Backup e restore isolati — PROSSIMA ATTIVITÀ

Obiettivo: poter creare una copia verificabile dello stato necessario alla ripresa e dimostrare un ripristino in una directory temporanea, senza toccare account Paper o runtime reale.

Perimetro da definire e documentare prima dell'implementazione:

- Stato execution persistito, inclusi intent unresolved, liquidazioni pending/unresolved, ordini confermati e batch OPG.
- Database SQLite, usando una copia coerente compatibile con transazioni/WAL e non una copia file improvvisata mentre è in uso.
- Snapshot di monitoring necessari al recupero operativo.
- Manifest PPO attivo e relativa generazione content-addressed, oppure procedura esplicita per reinstallare l'artefatto verificato dalla Release.
- Manifest di backup con versione schema/app, timestamp, file inclusi, dimensioni e SHA-256.

Esclusioni obbligatorie:

- `.env`, API key, secret, token e credenziali.
- File lock, file temporanei, cache e file parziali.
- Qualsiasi operazione che scriva su runtime, modelli o configurazioni protette del checkout reale.
- Qualsiasi broker call, ordine, cancellazione, sostituzione o liquidazione.

Criteri di accettazione P3.1:

1. Backup creato esclusivamente da fixture e directory temporanee.
2. Manifest verificabile: percorso relativo, dimensione e SHA-256 di ogni elemento incluso.
3. Restore verso una destinazione isolata e vuota; nessuna sovrascrittura implicita di file esistenti.
4. Verifica post-restore di hash, schema JSON, integrità SQLite e riferimenti tra manifest e artefatti PPO.
5. Gli intent unresolved/pending presenti nella fixture devono essere preservati; non possono essere trasformati in stato vuoto o considerati risolti.
6. Backup corrotto, incompleto, con path non valido o hash errato deve fallire senza lasciare un restore parziale utilizzabile.
7. Test mirati su `tmp_path`; nessun accesso al broker e nessuna modifica al runtime reale.

**Uscita P3.1:** round-trip backup → restore dimostrato e ripetibile in ambiente isolato, con prove di integrità e preservazione dello stato safety-critical.

### P3.2 — Aggiornamento e rollback

- Riutilizzare l'installer PPO esistente e i test di rollback del manifest; non riscrivere il meccanismo.
- Documentare aggiornamento/rollback del codice applicativo con commit noto, branch/checkout separato e installazione dipendenze da lock file.
- Dimostrare la procedura in clone temporaneo; preservare `.env`, runtime, modelli e configurazione del checkout reale.
- Nessun aggiornamento automatico, nuova dipendenza o modifica al modello.

**Uscita P3.2:** procedura di update/rollback riproducibile, con identificazione del commit precedente e verifica del ripristino in clone isolato.

### P3.3 — Recovery e failure handling già implementati

Riutilizzare i test pertinenti per:
- modello assente/corrotto e manifest non valido;
- dati assenti/stale e timeout market-data;
- submission broker ambigua, partial fill e riconciliazione dopo restart;
- process lock, process identity e recovery delle run orfane;
- stop sticky e persistenza delle evidenze.

Aggiungere un test solo se l'analisi del gap mostra che una condizione P3 approvata non è coperta. Non ripetere intere suite per confermare codice non modificato.

**Uscita P3.3:** matrice scenario → comportamento fail-closed → test/evidenza → risultato, senza broker mutation.

### P3.4 — Incident runbook

Documentare almeno:
- condizioni che impongono stop e divieto di ripresa automatica;
- come preservare log, SQLite e broker state prima di intervenire;
- come distinguere stato locale da stato broker e come richiedere riconciliazione;
- come gestire modello o manifest non verificabile;
- quando usare restore e quando reinstallare un artefatto;
- escalation e condizioni esplicite per autorizzare la ripresa.

Nessun servizio di alert esterno, multi-host o sistema di incident management distribuito è richiesto da questa fase.

**Uscita P3:** procedure riproducibili per tutti gli scenari approvati e restore dimostrato in ambiente isolato.

---

## 4. Fasi successive

### P4 — Validazione Paper controllata

Avviare solo dopo il completamento P3:

1. regressioni mock/offline strettamente pertinenti;
2. preflight read-only;
3. eventuale test Paper soltanto dopo autorizzazione esplicita, con obiettivo, durata, operazioni ammesse e criteri di stop definiti.

Non ripetere automaticamente il soak di 48 ore. A07 è chiuso con rischi residui; il run successivo documentato ha raggiunto la durata ma il report automatico è rimasto INCOMPLETE per il predicato coverage.

### P5 — Ricerca quantitativa PPO

Resta congelata. Nessun training, tuning, hyperparameter search o attivazione holdout. I risultati A04 mostrano sensibilità al seed e non dimostrano un edge economico robusto. Qualsiasi esperimento futuro richiede ipotesi, benchmark, costi, protocollo e criteri statistici definiti prima dell'esecuzione.

---

## 5. Stato audit e rischi residui

| Audit | Stato riportato | Residuo che resta esplicito |
|---|---|---|
| A01 — Software Engineering & Architecture | CLOSED — PASS WITH RESIDUAL RISKS | Report originale e tracciabilità finding/remediation/retest incompleti nel dossier. |
| A02 — Security & Supply Chain | CLOSED — PARTIAL (6,5/10) | A02-DEP-01 soddisfa i criteri tecnici sul retest Intel PR #411; report originale e mapping advisory non recuperati. |
| A03 — AI Governance & Model Risk | CLOSED — PASS WITH RESIDUAL RISKS (8/10) | Holdout PRE-FREEZE / NOT ACTIVE / COLLECTION NOT AUTHORIZED. |
| A04 — Quantitative & Statistical Validation | CLOSED — PASS WITH RESIDUAL RISKS (7/10) | Sensibilità al seed; nessun vantaggio economico robusto dimostrato; comparator exposure-matched multi-seed INCONCLUSIVE. |
| A05 — Data Integrity & Data Governance | CLOSED — PASS WITH RESIDUAL RISKS (7,5/10) | Provenienza persistita ma non centralizzata; i metadati non dimostrano da soli la verità della fonte upstream. |
| A06 — Risk Controls & Execution Safety | CLOSED — PASS WITH RESIDUAL RISKS (8/10) | Lock host-local, race guard-to-SDK, OPG senza catch-up automatico; nessun fault-injection broker reale o retest locale completo su macOS 12.7.6. |
| A07 — Operational Resilience & Reliability | CLOSED — PASS WITH RESIDUAL RISKS (8/10) | Run successivo di 48 ore registrato dalla Roadmap; report automatico INCOMPLETE per coverage e gap heartbeat massimo di 165,285 secondi. |
| A08 — Audit Readiness & Evidence Dossier | CLOSED — DOCUMENTARY CONSOLIDATION WITH DECLARED GAPS | Chiusura documentale, non PASS generale; alcuni report originali e artefatti primari restano mancanti. |

### Distinzione necessaria sui run A07

I due run non vanno confusi né sovrascritti:

- Il report storico `docs/audit/A07_OPERATIONAL_RESILIENCE_REPORT.md` descrive il run `6c538292-6ddf-497c-be8f-1a929b3f1911`, fallito dopo circa 29h21.
- La Roadmap registra un run successivo `8b6f062e-472f-4e3b-88d9-b692763c61a5`, con 2.641 heartbeat e 2.641 shadow observations su 48 ore; il report automatico resta INCOMPLETE per coverage.

La seconda evidenza è riportata nella Roadmap e non equivale al recupero di tutti gli artefatti grezzi. Il report storico del primo run resta intatto.

---

## 6. Disallineamenti documentali da non ripetere

| Documento/area | Problema rilevato | Disposizione |
|---|---|---|
| Vecchia `ROADMAP.md` | Header ancora alla baseline PR #425; sezioni P1/P2 e blocchi di continuità in conflitto. | Sostituita da questa versione 3.0; la storia resta in Git. |
| `docs/STMAA_OPERATIONAL_CHECKPOINT_P2_2026-12-01.md` | Riporta P2 PARTIAL, superato dalla chiusura registrata in PR #426. | Documento storico, non usare come stato corrente. |
| `docs/STMAA_AI_HANDOFF_2026-12-01.md` | Baseline e task non aggiornati al merge #426. | Sostituito come handoff corrente dal file 2 dicembre. |
| `docs/STMAA_RESIDUAL_WORK_REGISTER.md` | Snapshot 8 novembre, con attività e stati storici. | Registro storico; non governa il task corrente. |
| Audit Program Director Project file del 29 novembre | Riporta A08 NOT STARTED, mentre il repository registra A08 CLOSED tramite PR #404. | Disallineamento Project-level da riallineare; non riaprire A08 per questo motivo. |

### PR ancora aperte al momento del rebaseline

| PR | Stato | Trattamento |
|---|---|---|
| #419 — checkpoint P2 | OPEN | Superata dalla PR #426; non è il task operativo corrente. |
| #412 — evidenza A02-DEP-01 | OPEN | Contenuto da considerare rispetto alle successive PR #422/#423; non duplicare il closeout. |
| #403 — consolidamento A04–A07 in A08 | OPEN | A08 è stato successivamente chiuso/documentato; non integrare senza confronto. |
| #375 — evidenza PPO multi-seed | OPEN | Workstream di ricerca separato; non blocca P3 e resta deferito. |

Queste PR non autorizzano workstream paralleli. La loro chiusura o eventuale aggiornamento è una successiva attività di igiene del repository, non un prerequisito per P3.

---

## 7. Vincoli permanenti

- STMAA resta sperimentale/alpha, Paper-only e non dimostrato profittevole.
- Nessun Live Trading.
- Nessuna broker mutation o ordine durante P3.
- Nessuna modifica a `.env`, account Paper, runtime, modelli, caps, configurazioni protette o holdout.
- Nessun PPO training, tuning, retraining o attivazione holdout.
- Nessuna architettura multi-host/cloud e nessun refactor generale di BrokerExecutor.
- Nessun nuovo audit numerato o riapertura di audit chiusi senza trigger materiale.
- Riutilizzare test/evidenze validi; test mirati, mock/offline e un comando alla volta.
- Modifiche al repository solo su branch dedicato e PR; mai edit diretto su `main`.
- La protezione GitHub di `main` risulta disabilitata e non risultano ruleset: il processo PR-only resta quindi una regola operativa da rispettare, non un vincolo attualmente imposto dalle branch rules.
- Il merge richiede i controlli CI applicabili e l'autorizzazione prevista; non dichiarare un test, CI, merge o retest senza evidenza osservata.

**Prossima azione unica:** completare P3.1 — definizione e implementazione minima del backup/restore in ambiente isolato, partendo dalla matrice dei file runtime da preservare e senza eseguire operazioni sullo stato Paper reale.
