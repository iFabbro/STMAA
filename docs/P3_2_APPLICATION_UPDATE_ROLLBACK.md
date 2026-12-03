# P3.2 — Aggiornamento e rollback del checkout applicativo

**Stato:** procedura documentata; dimostrazione Git completata in clone temporaneo  
**Perimetro:** checkout del codice applicativo e dipendenze dichiarate dal repository  
**Esclusioni:** checkout reale durante P3.2, .env, configurazione protetta, runtime, database, log, modelli, account/broker e stato Paper

## 1. Distinguere i due rollback

Il rollback dell'installer PPO (scripts/ppo_artifact_distribution.py) riguarda esclusivamente la pubblicazione del runtime manifest e il riferimento alla generazione del modello. L'installer verifica manifest, dimensioni e SHA-256 e tenta di ripristinare il manifest precedente se il cambio del puntatore fallisce. Non aggiorna né ripristina il codice applicativo.

Il rollback applicativo descritto qui ripristina il checkout Git a un commit noto e riallinea l'ambiente Python alle dipendenze dichiarate da quel commit. Non ripristina database, stato broker, log, configurazioni o modelli.

## 2. Condizioni prima dell'aggiornamento

1. Pianificare una finestra senza processi STMAA attivi. Non aggiornare codice o dipendenze mentre trading loop, hub, dashboard con lifecycle attivo o altri writer STMAA sono in esecuzione.
2. Non procedere se il working tree contiene modifiche locali. Non nasconderle con stash, reset, clean o sovrascritture: risolverle separatamente prima dell'aggiornamento.
3. Identificare e annotare il commit corrente e il commit target completo (40 caratteri). Verificare che il target appartenga al repository atteso.
4. Verificare che .env, logs/, models/, database e configurazioni locali siano esclusi dal versionamento secondo le regole del repository. Non copiarli, cancellarli, rigenerarli o sovrascriverli come parte dell'update.
5. Non usare aggiornamenti flottanti o non riproducibili: evitare git pull senza revisione del target e non aggiornare dipendenze senza il lock file.

## 3. Aggiornamento del checkout

Dalla root del checkout esistente, dopo aver fermato in modo controllato i processi STMAA:

    git status --short --branch

Procedere solo se non risultano modifiche locali. Registrare il commit precedente:

    git rev-parse HEAD

Annotare l'intero SHA restituito come PREVIOUS_COMMIT nel change record esterno al checkout. Recuperare i riferimenti remoti e verificare il commit target:

    git fetch origin --tags
    git show --no-patch --format='%H %s' <TARGET_COMMIT>

Sostituire <TARGET_COMMIT> con lo SHA completo già revisionato. Se il commit non è verificabile o non è quello approvato, fermarsi.

Passare al commit esatto:

    git switch --detach <TARGET_COMMIT>
    git rev-parse HEAD
    git status --short --branch

Verificare che HEAD coincida esattamente con il target e che il working tree sia pulito. Non usare git reset --hard, git clean o comandi di cancellazione per forzare il cambio.

### Riallineamento dipendenze

Usare esclusivamente il percorso documentato per la piattaforma e il lock file presente nel commit target.

**Linux e macOS Apple Silicon:**

    uv sync --locked
    uv pip check

Per l'ambiente di sviluppo/test, solo se necessario:

    uv sync --locked --group dev

**macOS Intel x86_64:** utilizzare environment-intel.yml e la procedura Intel descritta nella sezione Installazione del README. In particolare, creare/attivare l'ambiente Conda dedicato, esportare le dipendenze con uv export --locked, installare il file requirements con hash usando pip --require-hashes --no-deps, installare Stable-Baselines3 2.3.2 con --no-deps e verificare con python -m pip check. Escludere dall'installazione pip i pacchetti già forniti da Conda; non forzare una seconda versione di PyTorch.

Non eseguire un upgrade generico di pacchetti e non modificare manualmente uv.lock o environment-intel.yml durante il rollback.

## 4. Rollback del checkout applicativo

Il rollback è ammesso solo quando i processi STMAA sono fermi e il checkout non contiene modifiche locali. Usare lo SHA completo PREVIOUS_COMMIT annotato prima dell'aggiornamento:

    git switch --detach <PREVIOUS_COMMIT>
    git rev-parse HEAD
    git status --short --branch

Verificare che HEAD corrisponda esattamente al commit precedente e che il working tree sia pulito. Riallineare quindi le dipendenze usando il lock file e il percorso piattaforma presenti in quel commit, non quelli del commit più recente. Verificare la coerenza con uv pip check oppure python -m pip check sul percorso Intel.

Se il rollback Git o il riallineamento dipendenze fallisce, non avviare STMAA e non tentare correzioni distruttive. Conservare output e commit osservati e trattare il checkout come non ripristinato finché la causa non è risolta.

## 5. Dati locali e limiti del rollback

- .env, credenziali, configurazioni locali, logs/, database, models/, manifest runtime e modelli non fanno parte del rollback Git.
- Non cancellare o copiare questi dati per rendere coerente il nuovo codice. La compatibilità tra una versione applicativa e lo stato locale deve essere valutata separatamente prima di un eventuale riavvio.
- Un rollback del commit non annulla migrazioni, scritture runtime, ordini o modifiche esterne già avvenute.
- Nessun comando di questo runbook invia ordini o effettua broker calls. Il runbook non autorizza Live Trading né mutazioni Paper.
- Per P3.2 non è stato eseguito update/rollback sul checkout reale né è stata installata una nuova serie di dipendenze.

## 6. Dimostrazione isolata P3.2

Dimostrazione effettuata dall'utente nel clone temporaneo /tmp/STMAA-P3.2-validation, senza accedere al checkout reale:

| Passaggio | Commit / risultato |
|---|---|
| Checkout iniziale | ccd49ef27d735b6fc7cd17decb734760ad743efc |
| Aggiornamento | 7d5edb69ef7abdf5870c54d71c945253c502c28a |
| Rollback | ccd49ef27d735b6fc7cd17decb734760ad743efc |
| Verifica finale | HEAD sul commit iniziale; git status --short senza output |

Il clone è risultato pulito prima dell'aggiornamento, dopo l'aggiornamento e dopo il rollback. La dimostrazione prova il cambio e il ripristino del checkout Git in ambiente isolato. Non prova l'installazione delle dipendenze, la compatibilità runtime, il ripristino dei dati locali o il comportamento sul checkout reale.

## 7. Evidenze riutilizzate e criteri di uscita

L'installer PPO e i test in src/tests/test_ppo_artifact_distribution.py restano la prova del rollback atomico del runtime manifest; non sono stati riscritti né ripetuti per questa procedura documentale.

**Esito P3.2:** il criterio di dimostrazione update/rollback del checkout è soddisfatto in clone isolato. La procedura documentale è definita per dipendenze bloccate e piattaforme supportate. Installazione dipendenze e aggiornamento/rollback del checkout reale: **NOT TESTED**, fuori dal perimetro dimostrativo P3.2.
