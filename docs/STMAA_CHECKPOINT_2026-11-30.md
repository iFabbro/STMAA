# STMAA — Checkpoint di continuità

**Data:** 30 novembre 2026  
**Repository:** `iFabbro/STMAA`  
**Baseline verificata:** `main` — `10a7d4d2c52e70da2de42c2ff7c8028a4540e7ec`  
**Nota checkout locale:** il presente checkpoint registra lo stato GitHub verificato dopo PR #411; non attesta un aggiornamento del clone locale.

## Stato corrente

- **A08 — Audit Readiness & Evidence Dossier:** `CLOSED — DOCUMENTARY CONSOLIDATION WITH DECLARED GAPS`, tramite PR #404. Chiusura documentale/amministrativa, non PASS generale.
- **A02 — Security & Supply Chain:** `CLOSED — PARTIAL`, 6,5/10. `A02-DEP-01` è `CLOSED — targeted technical retest PASS` tramite PR #411; il report A02 originale e il mapping advisory esatto restano gap documentali.
- **SR-F02:** la gestione dell'errore di export delle metriche nel percorso normale è stata corretta tramite PR #405; aggiunto test mock per `OSError`; CI PR #405 9/9 success. È una remediation tecnica, non una certificazione generale.
- **macOS Intel:** PR #406 introduce il percorso Conda con PyTorch 2.15.0 e CI Intel dedicata; PR #407 aggiorna la documentazione A02 e aumenta a 60 secondi i timeout del test multiprocesso interessato. CI PR #407 9/9 success.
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
| [#411](https://github.com/iFabbro/STMAA/pull/411) | Inventory pip-audit Intel esplicito; retest mirato A02-DEP-01 | `10a7d4d2c52e70da2de42c2ff7c8028a4540e7ec` |

I controlli CI delle PR #405, #406 e #407 sono stati verificati come 9/9 `success`. Per PR #411 tutti i workflow/job applicabili sono `success`; il job Intel 142096135097 (run 46488992898) conferma Torch 2.15.0 nell'inventory pip-audit 2.10.1, nessuna vulnerabilità nota, assert PASS e 1.644 test passati (1 warning).

## Gap residui da preservare

1. Recuperare, se disponibile, il report A02 originale e la mappatura esatta di `A02-DEP-01` agli advisory citati dall'audit. Il finding è già chiuso sul retest tecnico definito; il gap non va trasformato in una riapertura automatica.
3. Recuperare, se disponibili, i report originali A01/A02 e il pacchetto artefatti del run A07; non ricostruire evidenze mancanti.
4. Il comparator exposure-matched multi-seed A04 resta inconclusivo dove manca il payload del risultato.
5. Restano i rischi A06 documentati: lock host-local, race guard-to-SDK, OPG senza catch-up automatico, assenza di fault injection broker reale e nessun retest locale completo su macOS 12.7.6.
6. Il modello PPO pre-addestrato non risulta distribuito come artefatto versionato installabile nei nuovi checkout; runbook backup/restore e incidenti non sono ancora validati come capacità complete.

## Prossimo passo approvato

A08 è chiuso e il retest mirato A02-DEP-01 è completato. La prossima area elencata nella Roadmap è P1 — distribuzione del modello PPO; nessuna implementazione è avviata da questo checkpoint. La roadmap distingue:

- sicurezza e chiusura evidenze A02;
- prerequisiti di distribuzione/operatività del modello PPO;
- miglioramenti opzionali.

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
- PR #404–#407 e relativi check GitHub.
