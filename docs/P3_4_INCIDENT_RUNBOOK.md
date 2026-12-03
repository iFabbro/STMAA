# P3.4 — Incident Runbook

**Stato:** procedura operativa documentale  
**Perimetro:** STMAA single-host, Paper-only, fail-closed  
**Vincoli:** nessun Live Trading; nessuna mutazione broker durante P3; nessuna ripresa automatica dopo un incidente  
**Riferimenti:** [P3.1 Backup & Restore Contract](P3_1_BACKUP_RESTORE_CONTRACT.md), [P3.2 Application Update & Rollback](P3_2_APPLICATION_UPDATE_ROLLBACK.md), [PPO artifact distribution](PPO_ARTIFACT_DISTRIBUTION.md)

## 1. Scopo e regola primaria

Questo runbook guida l'operatore dalla rilevazione di un'anomalia fino alla decisione documentata di mantenere STMAA fermo o autorizzarne una successiva ripresa controllata.

**In presenza di uno stato mancante, stale, corrotto, ambiguo o non verificabile: fermare le nuove esposizioni e non tentare una ripresa automatica.** Non interpretare l'assenza di dati come stato vuoto o sicuro. Non ripetere una submission broker per eliminare un timeout o un esito ambiguo.

Il runbook non è un comando di emergenza automatizzato, non invia ordini e non sostituisce la riconciliazione read-only. Non autorizza Live Trading né mutazioni Paper.

## 2. Quando dichiarare un incidente e fermare

Trattare come incidente almeno uno dei casi seguenti:

| Segnale | Azione immediata |
|---|---|
| Account, endpoint o identità broker non verificabili; dati account/posizioni/ordini mancanti o incoerenti | Non avviare o mantenere nuove esposizioni. Fermare il processo con la normale procedura operativa; mantenere lo stato bloccato. |
| Market data assente, stale, incompleto, non valido o timeout oltre i retry/deadline previsti | Non aggirare i controlli freshness e non riutilizzare dati precedenti come se fossero aggiornati. Fermare e conservare l'evidenza. |
| Submission con esito ambiguo, client order ID non riconciliabile, ordine pendente inatteso o partial fill non spiegato | Non inviare una seconda richiesta e non cancellare/sostituire/chiudere ordini. Richiedere verifica read-only dello stato broker e mantenere il caso irrisolto bloccato. |
| Modello PPO, manifest, contratto, filename o digest mancanti/non validi | Non caricare, sostituire manualmente o deserializzare l'artefatto. Bloccare l'inferenza/esecuzione e verificare la provenienza dell'artefatto. |
| SQLite locked, errore di commit/scrittura, DB corrotto o impossibilità di persistere eventi | Non cancellare DB, WAL/SHM o lock. Non presumere che eventi o stop siano persistiti. Fermare e preservare i file. |
| Processo duplicato, lock occupato, PID/process identity non verificabile, processo orfano dubbio | Non eliminare lock/PID e non avviare un secondo runner. Verificare l'identità del processo senza alterare lo stato. |
| Stop sticky attivo o evidenza di stop non persistita | Trattare lo stop come attivo. Un successivo snapshot sano non lo revoca. Se la persistenza è fallita, la sopravvivenza del latch a un riavvio non è dimostrata. |

La normale procedura di arresto deve essere quella già prevista per il processo/ambiente in uso. Non usare `kill -9`, cancellazione manuale di lock, reset del database o comandi distruttivi come scorciatoia. Se il processo non risponde o non è possibile stabilire chi possiede il lock, interrompere le operazioni e passare all'escalation.

## 3. Sequenza iniziale obbligatoria

1. **Bloccare la ripresa.** Non riavviare `trade.py`, non lanciare un secondo runner e non ripetere richieste broker dall'esito incerto.
2. **Annotare il contesto.** Registrare data/ora con fuso orario, host, commit applicativo, versione Python/ambiente, processo coinvolto, sintomo iniziale e ultima operazione nota. Non includere credenziali o contenuti di `.env`.
3. **Preservare le prove.** Conservare copie non modificate dei log pertinenti, `logs/stmaa.db` e relativi file SQLite presenti, `logs/execution/broker_state.json`, `logs/hub_state.json`, manifest PPO e artefatto referenziato. Registrare dimensioni, timestamp e hash quando possibile. Non aprire/salvare i file con strumenti che li riscrivono.
4. **Preservare il broker state.** Il file locale è una registrazione persistita, non la verità corrente del broker. Non correggere manualmente intent, ordini, revisioni o timestamp.
5. **Verificare il perimetro.** Distinguere esplicitamente ciò che è osservato localmente da ciò che è stato verificato presso il broker. Durante P3 non effettuare broker access; ogni futura verifica broker richiede il perimetro e l'autorizzazione previsti dalla fase successiva.
6. **Aprire un record incidente.** Includere sintomo, impatto potenziale, timeline, prove conservate, controlli eseguiti, esito e decisione di mantenere il blocco. Redigere o condividere solo dati sanitizzati.

Non eseguire backup mentre processi STMAA possono scrivere le sorgenti. La quiescenza richiede attestazione esplicita dell'operatore e controllo best-effort dei processi noti; l'enumerazione non prova l'assenza di ogni possibile writer. Se l'operatore non può attestare la quiescenza o il controllo processi fallisce/rileva un writer, il backup deve essere rifiutato.

## 4. Distinguere stato locale e stato broker

Le fonti locali e remote non sono intercambiabili:

| Fonte | Cosa dimostra | Cosa non dimostra |
|---|---|---|
| `logs/execution/broker_state.json` | Intent e stato broker precedentemente persistiti da STMAA | Stato corrente di account, posizioni o ordini presso Alpaca |
| `logs/stmaa.db` | Eventi, snapshot e storico locale effettivamente persistiti | Completezza degli eventi non scritti o verità live del broker |
| `logs/hub_state.json` | Snapshot di monitoraggio locale | Stato corrente del processo o del broker |
| Manifest PPO + file content-addressed | Corrispondenza tra manifest e bytes verificati tramite SHA-256 | Fiducia nella fonte, sicurezza del modello o validità economica |
| Dashboard | Dati locali forniti dai provider read-only | Una query live al broker o una riconciliazione aggiornata |

Se il broker e lo stato locale divergono, non scegliere arbitrariamente una delle due fonti e non sovrascrivere l'altra. Mantenere il blocco, conservare entrambe le evidenze e richiedere una riconciliazione read-only autorizzata. Submission ambigue e intent irrisolti restano irrisolti finché evidenza verificabile non consente una decisione; un timeout non prova che il broker non abbia ricevuto la richiesta.

## 5. Procedure per categoria

### 5.1 Dati di mercato mancanti o stale

- Conservare errore, simbolo, intervallo, timestamp dei dati e informazioni sulla deadline/retry.
- Non disabilitare controlli di freshness, non aumentare i retry oltre il comportamento previsto e non sostituire dati mancanti con valori sintetici.
- Riprendere la valutazione solo quando una fonte valida e aggiornata è nuovamente disponibile e i controlli pertinenti passano. In caso contrario mantenere il blocco.

### 5.2 Submission ambigua, ordine pendente o partial fill

- Conservare client order ID, intent locale, risposta/errore ricevuto e timeline.
- Non ripetere la submission e non cancellare, sostituire o chiudere l'ordine per “pulire” lo stato.
- Richiedere una lettura e riconciliazione read-only autorizzata dello stato broker, verificando identità, lato, quantità, tipo e stato dell'ordine.
- Se la lookup fallisce o l'identità/quantità/stato non coincidono, mantenere l'intent bloccato e scalare. Non dichiarare l'ordine assente.

### 5.3 Modello o manifest non verificabile

- Fermare inferenza/esecuzione; non deserializzare un file non verificato.
- Conservare manifest, filename, digest dichiarato, digest ricalcolato, dimensione e provenienza della release.
- Non modificare manualmente manifest o nome del modello e non scegliere una generazione alternativa.
- Se esiste un backup verificato che contiene insieme manifest e generazione esatta, può essere valutato solo in una destinazione isolata secondo P3.1. Per installare un artefatto distribuito, seguire il runbook PPO artifact distribution e verificare il riferimento/hash della release. Non confondere reinstallazione del modello con restore dello stato operativo.

### 5.4 SQLite o persistenza non disponibile

- Fermare le attività che dipendono dalla persistenza e preservare DB, `-wal` e `-shm` se presenti.
- Non cancellare, rinominare o ricreare il database per far ripartire l'applicazione; non rimuovere lock per forzare l'accesso.
- Dopo il rilascio verificato del lock, un controllo mirato può stabilire se il DB è nuovamente scrivibile. Se integrità o persistenza restano incerte, mantenere il blocco e usare una copia isolata per ogni analisi.
- Un errore di persistenza dello stop sticky lascia il latch attivo in memoria, ma la sua durabilità attraverso un successivo riavvio non è dimostrata. Non assumere che il riavvio ripristini lo stop.

### 5.5 Processo, lock o recovery orfano

- Raccogliere PID, comando, process start identity, host e percorso del lock.
- Non assumere che un PID riutilizzato identifichi lo stesso processo; non eliminare lock o marcare una run come terminata senza prova che il proprietario sia terminato.
- Se l'identità del proprietario è incerta, non avviare un nuovo runner. Escalare mantenendo l'ambiente fermo.

## 6. Backup e restore: quando usarli

**Backup/restore serve a preservare e ricostruire artefatti locali; non riconcilia il broker e non autorizza il trading.**

Usare il contratto P3.1 quando è necessario preservare o ricostruire lo stato locale supportato. Prima del backup:
- fermare tutti i processi che possono scrivere gli artefatti inclusi;
- ottenere l'attestazione esplicita di quiescenza;
- verificare che l'enumerazione read-only dei processi sia disponibile e non rilevi writer noti;
- creare una destinazione nuova, non esistente; non sovrascrivere backup precedenti;
- escludere sempre `.env`, credenziali, lock, PID, socket, cache e file temporanei.

Il modulo `src/utils/backup_restore.py` espone le funzioni Python `backup_state(...)` e `restore_backup(...)`; non definisce un comando CLI autonomo. Il backup include il gruppo PPO solo se `include_ppo=True` e il percorso modello effettivo è identificato senza ambiguità.

La funzione `restore_backup(backup_directory, destination)` ripristina in una directory assente o vuota e valida manifest, hash, broker state, SQLite e, se incluso, la coppia manifest/generazione PPO. Il restore è da eseguire e verificare **prima in una destinazione isolata**. Non puntare la destinazione al checkout reale o alle directory runtime.

Un restore riuscito:
- dimostra che i payload selezionati sono stati copiati e validati;
- non rende attuale lo stato broker;
- non elimina intent irrisolti, non aggiorna timestamp e non esegue migrazioni/recovery;
- non avvia processi, non carica/attiva il modello e non invia richieste broker.

Se backup o restore falliscono, conservare il backup originale e l'errore; non tentare riparazioni manuali del manifest o dei payload. La procedura completa e i limiti sono nel [contratto P3.1](P3_1_BACKUP_RESTORE_CONTRACT.md).

### Restore dimostrativo isolato

La regressione `test_backup_restore_preserves_safety_state_and_sqlite_rows` in `src/tests/test_backup_restore.py` esercita backup e restore su fixture e directory temporanee, verificando la conservazione dello stato safety-critical e delle righe SQLite. La suite contiene inoltre controlli su tampering, traversal, symlink, destinazione non vuota, manifest PPO e fallimenti di pubblicazione. Questa evidenza non è un restore del runtime reale e non deve essere descritta come tale.

## 7. Escalation e decisione di ripresa

Escalare senza riprendere quando:
- l'identità o lo stato broker non sono verificabili;
- esiste una submission/intent ambigua o un partial fill non riconciliato;
- modello/manifest/digest non sono verificabili;
- DB, log o stop sticky potrebbero non aver conservato l'evidenza;
- processo proprietario del lock o stato di una run non sono determinabili;
- backup/restore non supera le validazioni.

La ripresa è una decisione separata e richiede tutte le condizioni pertinenti:
1. causa dell'incidente identificata e risolta con evidenza;
2. prove originali conservate e record incidente aggiornato;
3. processo singolo e lock/process identity verificati;
4. persistenza locale e stato applicativo leggibili e coerenti;
5. modello e manifest verificati rispetto alla fonte prevista;
6. dati di mercato validi e freschi;
7. per ogni scenario broker, riconciliazione read-only autorizzata completata e nessun intent/ordine ambiguo residuo;
8. preflight richiesto dalla fase operativa completato;
9. approvazione esplicita dell'operatore per la specifica ripresa, con limiti e condizioni di stop definiti.

Il soddisfacimento di una checklist documentale non è autorizzazione automatica. Durante P3 nessuna ripresa del trading loop e nessuna broker mutation sono consentite. L'eventuale test Paper appartiene a P4 e richiede autorizzazione separata. Live Trading resta fuori dal perimetro.

## 8. Evidenze e limiti residui

Le regressioni P3.3 già registrate nella Roadmap coprono in scope mock/offline/read-only modello/manifest, dati stale/timeout, submission ambigua/partial fill/restart reconciliation, process identity/orphan recovery, contesa SQLite e stop sticky. Non ripetere tali test senza una modifica pertinente o evidenza di regressione.

Limiti che restano espliciti:
- fault injection completa contro Alpaca reale: **NOT TESTED**;
- durabilità dello stop attraverso un riavvio quando la persistenza dell'evento fallisce: **NOT TESTED**;
- backup/restore su dati runtime reali o snapshot globale cross-file: **NOT TESTED**;
- il runbook non introduce alerting esterno, incident management distribuito o architettura multi-host.

**Esito P3.4:** il runbook definisce il percorso operatore e i limiti; la chiusura richiede che la procedura sia collegata alla documentazione primaria e che la dimostrazione di restore resti circoscritta a fixture/directory temporanee. Non equivale a validazione Paper o production readiness.
