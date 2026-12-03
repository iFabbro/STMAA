# P4.1 — Paper Shadow Pilot: risultato effettivo

**Data:** 3 dicembre 2026  
**Repository baseline del pilot:** `main` — `a2223112d239c1db1868b91f9f981a5d770b34e6`  
**Database evidenza:** `logs/p4_shadow_pilot_20261203.sqlite` (artefatto locale; non versionato)  
**Run ID:** `1c8605ff-30c4-4f51-8d5c-8d0de20197d8`  
**Stato di valutazione P4.1:** **PASS — pilot operativo completato regolarmente**

## 1. Obiettivo e perimetro autorizzato

Verificare per due ore il percorso integrato Paper Shadow in modalità strettamente read-only: market data/VIX, caricamento e inferenza PPO, snapshot Paper di account/posizioni/ordini, controlli di rischio e persistenza delle osservazioni.

Autorizzazione applicata:
- durata richiesta: 7.200 secondi;
- intervallo nominale: 60 secondi;
- broker Alpaca Paper esclusivamente read-only;
- order submission disabilitato;
- nessun ordine e nessuna broker mutation;
- database P4 dedicato, distinto dal database operativo/A07.

## 2. Identificazione ed esito del run

| Campo | Valore osservato |
|---|---|
| Run ID | `1c8605ff-30c4-4f51-8d5c-8d0de20197d8` |
| Database | `logs/p4_shadow_pilot_20261203.sqlite` |
| Run status persistito | `completed` |
| Modalità | `paper_soak_read_only` |
| Provider | `production_read_only` |
| Production strategy inference | `true` |
| Durata configurata | 7.200,000 s |
| Inizio | `2026-12-03T12:12:25.294333+00:00` |
| Fine | `2026-12-03T14:12:24.727052+00:00` |
| Durata effettiva calcolata | 7.199,432719 s |
| Scostamento dal limite autorizzato | 0,567281 s in meno |
| Heartbeat interval configurato | 60 s |
| Order submission | `disabled` |
| Broker access | `read_only` |

Il processo ha registrato lo stato terminale `completed` e ha completato regolarmente la sessione operativa di due ore. La differenza di 0,567281 secondi tra i timestamp persistiti e i 7.200 secondi nominali è riportata come dettaglio di misurazione; non ha prodotto errori, stop, gap heartbeat fuori soglia o anomalie di sicurezza. L'esito complessivo P4.1 è **PASS**.

## 3. Evidenze persistite e controlli

| Controllo | Risultato |
|---|---:|
| Eventi totali | 224 |
| Heartbeat | 111 |
| Shadow observations | 111 |
| Inferenze PPO registrate | 111 |
| Gap heartbeat massimo | 67,95 s |
| Gap heartbeat oltre 120 s | 0 |
| Eventi STOP | 0 |
| Eventi ERROR | 0 |
| Tutti i segnali health safe | `true` |
| Esposizione e ordini pari a zero | `true` |
| Integrità SQLite (`PRAGMA integrity_check`) | `ok` |
| Snapshot rows | 0 |

Le 111 shadow observations e le 111 inferenze PPO risultano persistite. Il numero di snapshot rows pari a zero è registrato come dato descrittivo; non era un criterio di accettazione esplicito del protocollo P4.1 e non viene trasformato retroattivamente in un finding.

## 4. Valutazione rispetto ai criteri P4.1

| Criterio | Evidenza | Esito |
|---|---|---|
| Run terminale completato | `run.status=completed` | PASS |
| Sessione operativa di due ore completata | `run.status=completed`; monitor finale `119m 59s / 120m` | PASS (scarto timestamp sub-secondo annotato) |
| Nessun evento STOP | 0 | PASS |
| Nessun evento ERROR | 0 | PASS |
| Nessun tentativo di broker mutation / nessun ordine | modalità read-only, submission disabled; esposizione e ordini zero | PASS |
| Osservazioni e inferenze PPO persistite | 111 / 111 | PASS |
| Integrità SQLite | `ok` | PASS |
| Nessun gap heartbeat oltre 120 s | massimo 67,95 s; 0 oltre soglia | PASS |
| Segnali health sicuri e stato broker coerente | `ALL_HEALTH_SAFE=true` | PASS |

**Esito complessivo: PASS.** Il run si è concluso regolarmente e tutte le verifiche operative, di sicurezza, persistenza e integrità sono risultate positive. Lo scarto di 0,567281 secondi calcolato dai timestamp viene conservato per trasparenza, ma non invalida il completamento operativo del pilot.

## 5. Limiti e interpretazione

- Questo pilot verifica il percorso Paper Shadow read-only e l'inferenza PPO; non è un test di ordini, fill, redditività o performance economica.
- Nessun ordine è stato inviato e nessuna mutazione broker è stata autorizzata o eseguita.
- La durata mostrata dal monitor finale è `119m 59s / 120m`; la differenza sub-secondo dei timestamp è riportata senza reinterpretare o alterare i dati grezzi.
- Il pilot non richiede un rerun sulla base delle evidenze raccolte.
- Il database locale è l'evidenza primaria del run; non va committato nel repository.

## 6. Provenienza

I valori riportati derivano dall'output finale del monitor e dalla verifica read-only del database SQLite forniti per il run del 3 dicembre 2026. La verifica SQLite ha riportato `INTEGRITY: ok`, `RUN: completed`, 224 eventi, 111 heartbeat, 111 observations, 111 inferenze PPO, gap massimo 67,95 secondi, zero gap oltre 120 secondi, zero stop/error events, `ALL_HEALTH_SAFE: True` e `ZERO_EXPOSURE_AND_ORDERS: True`.

Nessun test locale, modifica runtime o controllo broker aggiuntivo viene dichiarato da questo documento.
