# Probleme — Tabelul injuries nu se actualizează

## Problema semnalată

Tabelul PostgreSQL `injuries` din AlohaScan nu a mai fost actualizat din **22 mai 2026**.

Problema este importantă deoarece indisponibilitățile jucătorilor se schimbă în timp: un jucător se poate accidenta, poate rămâne indisponibil o perioadă, apoi se poate recupera și reveni. Sistemul trebuie să reflecte situația actuală, nu să păstreze la nesfârșit o listă veche de accidentări.

## Ce am verificat și ce am găsit

### 1. Tabelul `injuries`

Structura tabelului:
- `id`
- `fixture_id`
- `league_id`
- `season`
- `team_id`
- `team_name`
- `player_id`
- `player_name`
- `type`
- `reason`
- `match_date`
- `created_at`

Constatări:
- 861 de înregistrări.
- Cea mai recentă valoare `created_at`: **2026-05-22 18:29:59 UTC**.
- Valorile `match_date` sunt NULL în înregistrările verificate.

### 2. Tabelul `prematch_data`

Tabelul continuă să primească date de tip `injuries`. Inventarul verificat la 4 decembrie 2026:

| Etapă | Total | Răspunsuri goale | Răspunsuri cu date |
|---|---:|---:|---:|
| Stage 1 | 12.571 | 11.510 | 1.061 |
| Stage 3 | 12.890 | 11.641 | 1.249 |
| Stage 7 | 13.076 | 11.866 | 1.210 |
| **Total** | **38.537** | **35.017** | **3.520** |

Au fost inspectate exemple de payload-uri nenule din toate cele trei etape. Acestea conțin obiecte JSON cu informații concrete despre:
- fixture: ID și data meciului;
- echipă: ID și nume;
- ligă: ID, nume, țară și sezon;
- jucător: ID, nume, tip și motivul indisponibilității.

Exemple observate:
- Akhmat — G. Melkadze — Yellow Cards;
- Akhmat — O. Ndong — Injury;
- Akhmat — S. Pryakhin — Knee Injury;
- Alaves — F. Garces — Knee Injury - ACL;
- Tottenham — M. Mudryk — Ankle Injury;
- Tottenham — W. Odobert — Knee Injury - ACL.

Prin urmare, există date concrete despre indisponibilități în `prematch_data`, inclusiv date colectate în decembrie 2026.

### 3. Procesele automate și jurnalele

Au fost inspectate coloanele următoarelor tabele:
- `api_markers`: `kind`, `ref_key`, `created_at`;
- `cron_logs`: include numele jobului, momentul execuției, numărul de fixtures și jucători procesați, statusul, eroarea și durata;
- `prematch_enrichment_log`: `fixture_id`, `stage`, `executed_at`.

În ultimele 40 de execuții afișate:
- `prematch-enrichment` rulează aproximativ la fiecare 5 minute;
- execuțiile au `status = ok`;
- `error_msg` este gol;
- `fixtures_processed = 0`;
- `players_upserted = 0`;
- duratele observate sunt, în general, de aproximativ 55–94 secunde.

A fost observat și jobul `cazarma-router`, care rulează aproximativ la fiecare 5 minute.

Aceste valori nu explică singure de ce tabelul `injuries` nu se actualizează. Ele arată însă că jobul de enrichment rulează și că jurnalul nu raportează actualizări de fixtures sau jucători în câmpurile respective.

## Problema care rămâne de investigat

Datele despre indisponibilități sunt colectate și salvate în `prematch_data`, dar tabelul `injuries` a rămas în urmă din mai 2026.

Cauza exactă nu a fost încă identificată. Nu știm dacă:
- lipsește procesul care transferă datele din `prematch_data` în `injuries`;
- procesul există, dar nu mai rulează sau nu mai ajunge la partea de sincronizare;
- datele sunt filtrate ori respinse în timpul transformării;
- există o altă condiție în cod care împiedică inserarea sau actualizarea.

Nu au fost încă inspectate conținutul efectiv al `api_markers`, înregistrările relevante din `prematch_enrichment_log` și codul care citește sau scrie în `injuries`.

## Aspectul funcțional important: accidentările și revenirile

Nu este suficient ca sistemul să adauge înregistrări noi. El trebuie să poată distinge corect între:
- jucător raportat ca accidentat;
- jucător încă raportat ca indisponibil;
- jucător suspendat sau indisponibil disciplinar;
- jucător care nu mai este raportat ca indisponibil;
- situație necunoscută, când răspunsul API este gol, incomplet sau eronat.

Absența unui jucător dintr-un răspuns nu trebuie interpretată automat ca recuperare. O listă goală poate însemna că nu există indisponibili pentru acel fixture, dar poate fi și rezultatul unei probleme de colectare; acest lucru trebuie clarificat prin verificarea comportamentului sursei și a codului existent.

De asemenea, accidentările medicale trebuie diferențiate de suspendări, cartonașe galbene/roșii și alte motive disciplinare.

## Stadiul investigației

**Confirmat:**
- `prematch_data` primește în continuare payload-uri de tip `injuries`;
- există payload-uri nenule cu date concrete despre jucători și indisponibilități;
- tabelul `injuries` nu a mai fost actualizat din 22 mai 2026;
- jobul `prematch-enrichment` rulează periodic și ultimele execuții afișate au status `ok`.

**Încă neconfirmat:**
- dacă endpointul API este apelat cu succes la fiecare colectare;
- dacă există un proces de sincronizare între `prematch_data` și `injuries`;
- unde și de ce se întrerupe fluxul;
- cum este determinată în prezent revenirea unui jucător.

**Până la această investigație nu au fost efectuate modificări în baza de date, codul aplicației sau automatizările VPS.**
