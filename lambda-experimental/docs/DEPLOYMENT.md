# Lambda MLS — actualizare instalare existentă și PostgreSQL izolat

Lambda Experimental este separat de AlohaScan. Nu rula din nou **deploy/install-lambda.sh** pe instalarea existentă. Fluxul de mai jos păstrează serviciul web vechi până când baza Lambda este populată și verificată.

## Etapa 1 — PostgreSQL 14/lambda și copierea datelor

Rulează o singură comandă pe server:

```bash
cd /opt/lambda-experimental && git fetch origin feat/lambda-stage2-isolated-db && git show FETCH_HEAD:lambda-experimental/deploy/setup-isolated-postgres.sh | sudo bash
```

Scriptul:
- folosește clusterul existent **14/lambda**; nu îl recreează;
- configurează numai **14/lambda**: **127.0.0.1:5433**, **shared_buffers=64MB**, **max_connections=20**;
- verifică înainte și după că **14/main** rămâne online și nu îl modifică sau repornește;
- creează baza izolată **lambda**, rolul de scriere **lambda_sync** și rolul web **lambda_web**, cu privilegii doar SELECT;
- creează schemele **common** și **usa_mls**, inclusiv istoricul brut al surselor, meciuri, program, clasamente, xG separat din **match_stats** și **ASA**, metadate de stadioane, snapshot-uri Lambda imutabile după startul meciului, rezultate de test și jurnalul sincronizărilor;
- aplică în **elefant** un singur bloc de permisiuni **GRANT SELECT** la nivel de coloane pentru **cartelinho_reader**; nu scrie și nu modifică date în elefant;
- copiază idempotent istoricul MLS și programul în baza Lambda, verificând egalitatea numărului de meciuri FT;
- sincronizează separat xG din **match_stats.expected_goals** prin identificarea echipei gazdă/oaspete după ID-urile fixture-ului; păstrează și rândurile brute;
- sincronizează **venues** și leagă cheia de stadion prin relațiile FK din sursă; mapează coordonatele și altitudinea numai când coloanele există;
- sincronizează datele ASA pentru sezoanele de evaluare 2024–2026;
- instalează backup-ul zilnic la 05:30 și verifică prima arhivă;
- instalează serviciul și timerul de sincronizare zilnică la 03:00, dar lasă timerul dezactivat până când aplicația web este trecută pe baza izolată.

Dacă ASA nu este disponibil, scriptul păstrează clusterul și copia de meciuri, raportează starea parțială și se oprește cu codul 2. Nu șterge datele deja copiate.

## Etapa 2 — trecerea aplicației web pe baza Lambda

După ce etapa 1 a terminat și preflight-ul bazei Lambda este verde, rulează:

```bash
cd /opt/lambda-experimental && git fetch origin feat/lambda-stage2-isolated-db && git show FETCH_HEAD:lambda-experimental/deploy/update-existing-install.sh | sudo bash
```

Scriptul:
- verifică baza izolată și permisiunile SELECT-only ale **lambda_web** înainte de a schimba serviciul activ;
- păstrează datele existente într-un director persistent **/opt/lambda-experimental/data**;
- pregătește release-ul separat și face backup la drop-in-urile systemd, pointerul **current** și starea timerelor;
- schimbă web-ul și serviciul de învățare activ să citească numai din baza Lambda;
- repornește serviciul de învățare numai dacă era activ;
- verifică **/health** pe portul **8502**;
- activează timerul de sincronizare zilnică numai după ce aplicația trece verificarea.

Dacă o verificare eșuează, încearcă automat să restaureze release-ul, configurația serviciilor și starea timerului de sincronizare. Baza Lambda și datele persistente nu sunt șterse.

## Revenire manuală

Folosește calea de rollback afișată la finalul actualizării:

```bash
sudo bash /opt/lambda-experimental/releases/mls-<commit>/deploy/rollback-existing-install.sh
```

Rollback-ul restaurează configurația web/learning și pointerul de release, readuce timerul de sincronizare la starea anterioară și păstrează baza Lambda, backup-urile și datele persistente.

## Verificări și limite

- **elefant** rămâne strict SELECT-only pentru sincronizare; singura excepție este blocul explicit de **GRANT SELECT** descris mai sus.
- Aplicația web folosește rolul **lambda_web**; acesta nu poate insera, modifica sau șterge rânduri și nu poate crea obiecte în schema **public**.
- Procesul de sincronizare folosește rolul **lambda_sync**; toate scrierile sunt limitate la baza izolată **lambda**.
- Backup-ul zilnic este păstrat 14 zile.
- Niciun pas nu modifică AlohaScan, clusterul **14/main**, porturile sau serviciile sale.
- Verificările GitHub Actions validează codul și un PostgreSQL de test. Starea reală a serverului rămâne neverificată până la executarea comenzilor de mai sus și inspectarea rezultatului.


## Etapa 3 — test bench cronologic 2024, 2025 și 2026

După activarea release-ului și sincronizarea datelor, rulează o singură comandă:

```bash
sudo -u lambda-sync env LAMBDA_SYNC_PGPASSFILE=/opt/lambda-experimental/secrets/lambda-sync.pgpass PYTHONPATH=/opt/lambda-experimental/current:/opt/lambda-experimental/current/src PYTHONDONTWRITEBYTECODE=1 /opt/lambda-experimental/.venv/bin/python -m backend.platform.benchmarks.mls_chronological
```

Test bench-ul:
- evaluează separat sezoanele 2024, 2025 și 2026;
- selectează fereastra și priorul numai pe sezonul calendaristic anterior celui testat;
- calculează Poisson deviance și îl compară cu media ligii din ultimele 12 luni;
- procesează meciurile în ordine cronologică și nu folosește meciurile din aceeași zi înainte de calcul;
- salvează rezultatele idempotent în **usa_mls.test_results**;
- nu modifică formula activă și nu promovează parametri fără aprobarea explicită.

Rezultatele pot fi **completed** sau **partial**; un sezon fără suficiente date istorice este raportat ca insuficient, nu este completat prin presupuneri.


## Etapa 4 — audit de disponibilitate pentru formula experimentală

Comanda este read-only și raportează separat acoperirea pentru xG din match_stats, xG ASA, altitudine, distanța de deplasare și zilele de odihnă:

```bash
sudo -u lambda-sync env LAMBDA_SYNC_PGPASSFILE=/opt/lambda-experimental/secrets/lambda-sync.pgpass PYTHONPATH=/opt/lambda-experimental/current:/opt/lambda-experimental/current/src PYTHONDONTWRITEBYTECODE=1 /opt/lambda-experimental/.venv/bin/python -m backend.platform.benchmarks.mls_feature_data
```

## Etapa 5 — candidați de formulă, fără promovare automată

După audit, rulează:

```bash
sudo -u lambda-sync env LAMBDA_SYNC_PGPASSFILE=/opt/lambda-experimental/secrets/lambda-sync.pgpass PYTHONPATH=/opt/lambda-experimental/current:/opt/lambda-experimental/current/src PYTHONDONTWRITEBYTECODE=1 /opt/lambda-experimental/.venv/bin/python -m backend.platform.benchmarks.mls_feature_candidates
```

Fiecare feature este calibrat pe sezonul anterior și testat separat în 2024, 2025 și 2026. Un feature este eligibil numai dacă bate atât media ligii din ultimele 12 luni, cât și formula activă, în toate cele trei sezoane, cu minimum 30 de meciuri evaluate. xG match_stats și ASA sunt experimente distincte. Forța adversarului și regularizarea eșantioanelor mici sunt deja prezente în formula activă și nu sunt dublate. Niciun rezultat nu schimbă formula activă; promovarea cere aprobarea explicită.
