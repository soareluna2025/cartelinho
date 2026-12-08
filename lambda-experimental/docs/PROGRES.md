# Lambda MLS — progres tehnic

Ultima actualizare: 2026-12-08
Branch: `feat/lambda-stage2-isolated-db`
Baza de lucru verificată: `5447242f26c0f0aed70c22f9f5225f9d1d8635d1`
Scope: exclusiv `lambda-experimental/` și workflow-urile Lambda.

## E1 — Reprogramări și rollback

Stare: GATA. Ambele workflow-uri CI sunt verzi pe commitul `32999c1b3c4707b534f56bec951a05dc3759544e`:
- Lambda Experimental CI: SUCCESS (`48150834542`).
- Lambda Existing Install Updater Integration CI: SUCCESS (`48150834584`).
- Două cicluri de update + rollback au restaurat release-ul `3556fef`; codul lui a citit baza după migrarea 005.
- AlohaScan și baza sursă nu au fost modificate; instalarea pe server nu a fost executată.

## E2 — Excluderea cupelor și playoff-ului

Stare: în lucru pe branch-ul izolat. Clasificarea va folosi exclusiv câmpul sursă `round`; necunoscutele sunt excluse din model, nu deduse din dată. Ecranele de rezultate rămân neschimbate.

### Probleme identificate în CI pe f0626810e3f7efda9a773d7c4ed92d481067141a
- Testul PostgreSQL încerca să păstreze două rânduri în `lambda_snapshots`, deși schema de producție păstrează PK `(fixture_id)`; reprogramarea trebuie să actualizeze rândul curent.
- `snapshots.py` folosea conflict target `(fixture_id, match_start)`, fără constrângere unică corespunzătoare.
- Testul backup/restore modela o schemă cu PK compus, diferită de schema izolată existentă, și nu acoperea tabelul de istoric.
- CI Lambda MLS: eșecuri la `test_lambda_schema_roles_and_snapshot_immutability_on_real_postgres` și `test_custom_backup_restores_lambda_snapshots_and_job_status`.
- CI updater/rollback: verde pe commitul de bază.

### Reparații pregătite
- Migrarea 005 rămâne aditivă și păstrează PK `fixture_id`; creează istoric cu cheie proprie compusă și drepturi distincte pentru `lambda_sync` / `lambda_web`.
- Triggerul arhivează versiunea înghețată numai când același fixture primește un nou kickoff în viitor; modificările la kickoff trecut sau la valorile înghețate rămân interzise.
- Codul snapshot folosește `ON CONFLICT (fixture_id)`; permite update numai pentru snapshot neînghețat încă viitor sau pentru reprogramare reală către viitor.
- Testele PostgreSQL și backup/restore verifică un singur rând curent, arhivarea versiunii anterioare, privilegiile și restaurarea istoricului.

### Reverificare CI pe fd550b1d99e7aa18e669c26887f9fd11ae6d2fc0
- Updater/rollback a eșuat doar în testul nou de compatibilitate: arhiva Git a fost extrasă într-un prefix diferit de cel presupus. Testul caută acum automat rădăcina pachetului vechi.
- CI MLS a identificat două probleme de test: aserțiunea căutând literal `WHERE ... frozen_at` nu corespundea expresiei SQL grupate, iar testul backup/restore reutiliza schema de integrare cu trigger și încerca să rescrie un snapshot istoric. Aserțiunea a fost corectată; backup/restore folosește acum baze izolate.
- Triggerul verifică suplimentar că noul kickoff este deja salvat în `usa_mls.schedule`, nu doar că timestamp-ul este în viitor.

### Reverificare CI pe 90b0b2a50789cf73af3da96d1a19597ef91d41da
- Lambda Experimental CI: SUCCESS (toate testele, PostgreSQL real inclus).
- Updater/rollback a trecut de update, sync și learning, dar testul de compatibilitate 3556fef a eșuat la importul pachetului sub `runuser`. Testul folosește acum Python direct, păstrând conexiunea PostgreSQL cu rolul lambda_web și passfile-ul său.
- Triggerul verifică faptul că noul kickoff este deja salvat în schedule; testul acoperă și tentativa de mutare arbitrară în viitor.

### Verificare rămasă
- CI updater/rollback verde pe același SHA cu CI MLS.
- Confirmare rollback fără atingerea AlohaScan, a serviciilor sau a bazei sursă.

## Etape ulterioare
- E2: excludere cupe/playoff pe baza datelor explicite și raport de acoperire xG pe sezon.
- E3: reper mobil 12 luni și model Poisson ajustat după adversar.
- E4: semnal separat goluri/xG ASA/xG Aloha și tranziție între sezoane/echipe noi.
- E5: testare izolată a factorilor contextuali; păstrare numai dacă îmbunătățesc validarea.
- E6: candidat shadow, snapshot înghețat înainte de meci, eroare comparativă după meci, calibrare și comandă de update cu rollback automat.

Nu s-a rulat instalarea pe server. Nu s-a schimbat frontend-ul sau formula activă. Nu s-a atins AlohaScan.
