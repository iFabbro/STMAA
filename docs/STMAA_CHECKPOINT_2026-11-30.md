# STMAA — Checkpoint di continuità

**Data:** 30 novembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline verificata:** `main` — `9a4b072d1897c18ff33cd4c5e824de0de7b03afc` (post PR #414)  
**Clone locale:** `main...origin/main`, working tree pulito; hash dei file modello/metadati attivi verificati dall'utente il 30 novembre 2026.

## Stato corrente

- **A08 — Audit Readiness & Evidence Dossier:** `CLOSED — DOCUMENTARY CONSOLIDATION WITH DECLARED GAPS`, tramite PR #404. Chiusura documentale/amministrativa, non PASS generale.
- **A02 — Security & Supply Chain:** `CLOSED — PARTIAL`, 6,5/10. `A02-DEP-01` soddisfa i criteri tecnici di chiusura: PR #411 e log CI Intel verificato (job `142096135097`, run `46488992898`); resta il gap documentale del report A02 originale e del mapping advisory.
- **SR-F02:** la gestione dell'errore di export delle metriche nel percorso normale è stata corretta tramite PR #405; aggiunto test mock per `OSError`; CI PR #405 9/9 success. È una remediation tecnica, non una certificazione generale.
- **macOS Intel:** PR #406 introduce il percorso Conda con PyTorch 2.15.0 e CI Intel dedicata; PR #407 aggiorna la documentazione A02 e aumenta a 60 secondi i timeout del test multiprocesso interessato. CI PR #407 9/9 success.
- **P1 — Distribuzione PPO:** PR #414 merged; Release [`ppo-v1.0.0`](https://github.com/iFabbro/STMAA/releases/tag/ppo-v1.0.0) pubblicata. Installazione in directory temporanea isolata `PASS`; verifica da clone realmente pulito ancora `NOT TESTED`.
- **A03 holdout:** `PRE-FREEZE / NOT ACTIVE / COLLECTION NOT AUTHORIZED`.
- **A04:** nessun vantaggio economico robusto dimostrato; comparator exposure-matched multi-seed ancora inconclusivo.
- **A07:** soak Paper read-only di 48 ore registrato come completato con rischi residui; report automatico `INCOMPLETE` per il predicato coverage. Non ripetere il soak senza nuova evidenza materiale o richiesta esplicita.

## Ultime PR rilevanti integrate

| PR | Oggetto | Merge commit |
|---|---|---|
| [#404](https://github.com/iFabbro/STMAA/pull/404) | Chiusura documentale A08 con gap dichiarati | `318a92a3822bf372de535c7fae02b2e2231c3a8d` |
| [#405](https://github.com/iFabbro/STMAA/pull/405) | Fix SR-F02 normal-path metrics export | `40533b2d2a77551537b2022af0982e05d4ec047a` |
| [#406](https://github.com/iFabbro/STMAA/pull/406) | Fix PyTorch security on Intel macOS | `31a7c0fcb8d2752824cc887c5c19f4a46d8d39b8` |
| [#407](https://github.com/iFabbro/STMAA/pull/407) | Documentazione A02 e stabilizzazione test Intel | `4b13135a8a8506a52bdfde5fe68772045416a2fd` |
| [#411](https://github.com/iFabbro/STMAA/pull/411) | Inventory `pip-audit` Intel esplicito e assert `torch`/vulnerabilità | `10a7d4d2c52e70da2de42c2ff7c8028a4540e7ec` |
| [#414](https://github.com/iFabbro/STMAA/pull/414) | Distribuzione PPO content-addressed, manifest e installer atomico | `9a4b072d1897c18ff33cd4c5e824de0de7b03afc` |

I controlli CI delle PR #405, #406 e #407 sono stati verificati come 9/9 `success`. Per PR #411 il job Intel `142096135097` della run `46488992898` è `completed/success`: `pip-audit==2.10.1`, inventory esplicito con `torch==2.15.0`, `No known vulnerabilities found`, assert PASS. Per PR #414 i controlli CI e security previsti sono risultati PASS. Nessun test è stato ripetuto per questo aggiornamento documentale.

## Gap residui da preservare

1. Recuperare il report A02 originale, se disponibile, e la mappatura esatta di `A02-DEP-01` agli advisory citati dall'audit.
2. Il retest tecnico specifico è documentato e i criteri tecnici di chiusura sono soddisfatti; non ripeterlo senza nuove evidenze materiali. La lacuna residua è di provenienza documentale.
3. Recuperare, se disponibili, i report originali A01/A02 e il pacchetto artefatti del run A07; non ricostruire evidenze mancanti.
4. Il comparator exposure-matched multi-seed A04 resta inconclusivo dove manca il payload del risultato.
5. Restano i rischi A06 documentati: lock host-local, race guard-to-SDK, OPG senza catch-up automatico, assenza di fault injection broker reale e nessun retest locale completo su macOS 12.7.6.
6. La distribuzione PPO è ora disponibile tramite Release `ppo-v1.0.0` e l'installazione isolata è stata verificata. La prova da clone pulito non è stata eseguita; runbook backup/restore e incidenti non sono ancora validati come capacità complete.

## Prossimo passo approvato

A08 è chiuso. `A02-DEP-01` ha raggiunto la chiusura tecnica sulla base del retest Intel documentato; A02 resta `CLOSED — PARTIAL` per la lacuna del report originale/advisory mapping. La distribuzione PPO è implementata e pubblicata, con installazione isolata verificata; il criterio di test da clone pulito resta aperto. Il prossimo intervento approvato resta il recupero del report A02 originale e del mapping advisory, se disponibile. I runbook backup/restore e incident response restano gap operativi separati, non autorizzati automaticamente da questa milestone.

**Non iniziare implementazioni o nuovi audit fuori dal perimetro già approvato senza una decisione esplicita dell'utente.** SR-F02 è già stato corretto tramite PR #405; non riaprire quella verifica senza nuove evidenze.

## Vincoli permanenti

- Solo Paper, fail-closed; nessun Live Trading.
- Nessuna broker mutation o operazione su account senza autorizzazione esplicita per uno specifico test Paper.
- Non modificare `.env`, runtime, modelli, cap, configurazione protetta o holdout senza autorizzazione.
- Nessun holdout activation e nessun PPO tuning/retraining impliciti.
- Modifiche al repository solo su branch dedicato e PR; mai edit diretti su `main`.
- Un comando alla volta, output mirato, riutilizzare test/CI validi senza ripeterli.

## Fonte di stato

- [README](../README.md)
- [ROADMAP](../ROADMAP.md)
- [A08 Evidence Dossier Register](audit/A08_EVIDENCE_DOSSIER_REGISTER.md)
- PR #404–#408, #411 e #414; job Intel `142096135097`, run `46488992898`.
- Release [`ppo-v1.0.0`](https://github.com/iFabbro/STMAA/releases/tag/ppo-v1.0.0).
- Distribution manifest SHA-256: `f928f06411555fdb913f94df9da9647f7cbfbc9a727830d6cf61fb766d715222`; model SHA-256: `fc4f70c21547484e4a45f5c486fa5389f7f6334c653837696ba2d859dddc0318`; runtime metadata SHA-256: `810c3318e8a17cd88bf3ba56c07df59a73bf5a0cbc7b3b3a1d1afad56faeff8e`.
- Installazione isolata: `/tmp/stmaa-ppo-install.iEha5U/models`; `artifact_file` presente, hash corrispondente, `contract_version=7`.
- Directory `~/Projects/STMAA/models`: hash del modello e dei metadati invariati rispetto agli asset attesi; working tree Git pulito.
