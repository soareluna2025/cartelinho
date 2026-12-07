# Lambda MLS — actualizare instalare existentă și PostgreSQL izolat

Lambda Experimental este separat de AlohaScan. Nu rula din nou **deploy/install-lambda.sh** pe instalarea existentă. Fluxul de mai jos păstrează serviciul web vechi până când baza Lambda este populată și verificată.

## Etapa 1 — PostgreSQL 14/lambda și copierea datelor

Rulează o singură comandă pe server:

\`\`\`bash
cd /opt/lambda-experimental && git fetch origin feat/lambda-stage2-isolated-db && git show FETCH_HEAD:lambda-experimental/deploy/setup-isolated-postgres.sh | sudo bash
\`\`\`

Scriptul:
- folosește clusterul existent **14/lambda**; nu îl recreează;
- configurează numai **14/lambda**: **127.0.0.1:5433**, **shared_buffers=64MB**, **max_connections=20**;
- verifică înainte și după că **14/main** rămâne online și nu îl modifică sau repornește;
- creează baza izolată **lambda**, rolul de scriere **lambda_sync** și rolul web **lambda_web**, cu privilegii doar SELECT;
- creează schemele **common** și **usa_mls**, inclusiv istoricul brut al surselor, meciuri, program, clasamente, xG ASA, snapshot-uri Lambda imutabile după startul meciului, rezultate de test și jurnalul sincronizărilor;
- aplică în **elefant** un singur bloc de permisiuni **GRANT SELECT** la nivel de coloane pentru **cartelinho_reader**; nu scrie și nu modifică date în elefant;
- copiază idempotent istoricul MLS și programul în baza Lambda, verificând egalitatea numărului de meciuri FT;
- sincronizează datele ASA pentru sezoanele de evaluare 2024–2026;
- instalează backup-ul zilnic la 05:30 și verifică prima arhivă;
- instalează serviciul și timerul de sincronizare zilnică la 03:00, dar lasă timerul dezactivat până când aplicația web este trecută pe baza izolată.

Dacă ASA nu este disponibil, scriptul păstrează clusterul și copia de meciuri, raportează starea parțială și se oprește cu codul 2. Nu șterge datele deja copiate.

## Etapa 2 — trecerea aplicației web pe baza Lambda

După ce etapa 1 a terminat și preflight-ul bazei Lambda este verde, rulează:

\`\`\`bash
cd /opt/lambda-experimental && git fetch origin feat/lambda-stage2-isolated-db && git show FETCH_HEAD:lambda-experimental/deploy/update-existing-install.sh | sudo bash
\`\`\`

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

\`\`\`bash
sudo bash /opt/lambda-experimental/releases/mls-<commit>/deploy/rollback-existing-install.sh
\`\`\`

Rollback-ul restaurează configurația web/learning și pointerul de release, readuce timerul de sincronizare la starea anterioară și păstrează baza Lambda, backup-urile și datele persistente.

## Verificări și limite

- **elefant** rămâne strict SELECT-only pentru sincronizare; singura excepție este blocul explicit de **GRANT SELECT** descris mai sus.
- Aplicația web folosește rolul **lambda_web**; acesta nu poate insera, modifica sau șterge rânduri și nu poate crea obiecte în schema **public**.
- Procesul de sincronizare folosește rolul **lambda_sync**; toate scrierile sunt limitate la baza izolată **lambda**.
- Backup-ul zilnic este păstrat 14 zile.
- Niciun pas nu modifică AlohaScan, clusterul **14/main**, porturile sau serviciile sale.
- Verificările GitHub Actions validează codul și un PostgreSQL de test. Starea reală a serverului rămâne neverificată până la executarea comenzilor de mai sus și inspectarea rezultatului.
