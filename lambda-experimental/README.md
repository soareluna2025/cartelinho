# Lambda

Platformă independentă pentru motoare Lambda separate pe fiecare competiție. În versiunea curentă, singurul motor de competiție implementat pentru SUA este MLS (`league_id=253`); alte competiții americane nu sunt încă înregistrate în motor. Nu este produs de ponturi, cote, pariuri sau predicții de meci.

## Prima interfață: MLS

Interfața mobilă include:
1. Ecran de intrare: Λ LAMBDA.
2. Alegerea competiției și cardul SUA extensibil.
3. Major League Soccer, cu media golurilor istorice și λ mediu al programului viitor.
4. Clasament Lambda unic: toate cele 30 de echipe, sortate descrescător după Lambda calculat când istoricul este suficient.
5. Clasamente oficiale separate pentru Eastern Conference și Western Conference, afișând poziția echipei în conferință. Acestea nu influențează ordinea Lambda.
6. Pagina echipei, cu Lambda al echipei, următoarele trei meciuri și ultimele cinci meciuri încheiate.

Lambda și clasamentul oficial sunt două perspective independente: Lambda estimează forța ofensivă; clasamentul oficial reprezintă poziția sportivă în conferință. Schema sincronizată actuală păstrează poziția oficială, nu punctele/victoriile/egalurile/înfrângerile/golaverajul; aceste coloane nu sunt afișate până când sursa de date nu le furnizează.

Datele interfeței provin din baza izolată PostgreSQL `14-lambda`. Dacă o valoare nu poate fi calculată din istoricul disponibil, interfața afișează —; nu fabrică valori sau echipe. Interfața mobilă este verificată automat la lățimea de 390 px cu date API simulate; verificarea vizuală a tuturor siglelor pe serverul live rămâne separată.

## Motorul MLS

Formula activă rămâne W20/P8: maximum 20 de observații pe echipă și rol de teren, cu prior de 8 meciuri. Ratele de atac și apărare sunt estimate separat acasă/deplasare și regularizate către media ligii. Experimentele de recență compară ferestre de 24 luni cu half-life 90/180/365 zile; candidatul shadow testează și o ajustare H2H conservatoare. Niciun candidat nu este activat fără validare cronologică. Calculul istoric este cronologic și exclude meciurile din aceeași zi sau din viitor. Sunt necesare cel puțin trei observații pentru fiecare componentă atac/apărare; în lipsa lor rezultatul rămâne indisponibil.

- Lambda pentru meci: `lambda_home`, `lambda_away`, `lambda_total`, cu `lambda_total = lambda_home + lambda_away`.
- Lambda pentru echipă: media ratelor regularizate de goluri marcate acasă și în deplasare.
- Media golurilor istorice pe meci din ultimele 12 luni este un indicator descriptiv, calculat numai din rezultate FT. API: `historical_goals_12m`; câmpul `lambda_total` rămâne temporar ca alias compatibil, dar nu este o predicție.
- `forecast_lambda_30d` este media `lambda_home`, `lambda_away` și `lambda_total` din snapshot-urile pre-meci valide, calculate cu versiunea activă a formulei, pentru partidele programate în următoarele 30 de zile. API-ul separă `no_upcoming_fixtures` (nu există meciuri programate în fereastră) de `no_pre_match_snapshots` (există meciuri, dar nu au snapshot-uri valide); interfața afișează —, nu media istorică în locul predicției.
- Istoricul de intrare în motorul λ include rezultatele încheiate `FT`, `AET` și `PEN` din setul MLS sincronizat, indiferent de faza competiției. Golurile din loviturile de departajare nu sunt tratate ca goluri de meci. Nu se exclud automat playoff-urile sau alte faze clasificate.
- Conferințele Vest/Est rămân metadate ale echipelor. Nu împart motorul MLS, nu filtrează istoricul și nu creează clasamente Lambda separate.

Jobul zilnic MLS recalculează diagnosticul formulei active și creează/actualizează snapshot-uri pre-meci pentru partidele viitoare. Snapshot-urile sunt actualizate numai înainte de kickoff și nu sunt rescrise după kickoff. Jobul nu promovează automat formule, parametri sau caracteristici experimentale. Orice schimbare a formulei necesită validare cronologică și aprobare explicită.

Un job separat de calibrare rulează săptămânal, luni la 05:15, după sincronizarea zilnică. Acesta execută benchmark-ul cronologic pe sezoanele 2024–2026 și experimentele pentru recență, ASA xG, Match Stats xG, avantaj teren propriu, altitudine, deplasare și zile de odihnă. Rezultatele sunt salvate în `usa_mls.test_results`, iar raportul agregat este păstrat în `/var/lib/lambda-mls-calibration/latest.json` și în arhiva de rulări. Jobul folosește rolul `lambda_sync` numai pentru scrierea rezultatelor experimentale în baza izolată; citirea meciurilor este în tranzacție read-only. Nu modifică formula activă și nu promovează automat niciun candidat.

### E4–E6: xG, context pre-meci și shadow

- E4: benchmarkul construiește cronologic ratinguri din ținte mixte goluri+xG, separat pentru `usa_mls.match_stats_xg` și `usa_mls.match_xg` (ASA), plus o variantă combinată când ambele surse au acoperire completă. xG lipsă pentru o observație înseamnă țintă bazată numai pe goluri; nu se impută xG. Greutatea se alege exclusiv pe sezonul anterior. La trecerea de sezon, ratingurile existente se contractă cu 25% spre media ligii; echipele noi folosesc priorul ligii.
- E5: se evaluează separat zilele de odihnă, distanța de deplasare, altitudinea, cartonașele roșii/second-yellow și penalty-urile din ultimul meci încheiat al fiecărei echipe. Evenimentele provin din `usa_mls.match_events`; interogarea folosește numai meciul anterior datei curente. Dacă istoricul de evenimente lipsește, valoarea rămâne NULL și candidatul folosește predicția de bază pentru acea observație. Nu există în schema/sincronizarea verificată un feed de absențe sau accidentări confirmate înainte de meci: acoperirea acestui factor este zero, selecția lui este blocată și nu se deduc absențe din cartonașe.
- E6: după recalcularea zilnică reușită, `learning_job` rulează `backend.platform.benchmarks.mls_shadow`. Citește istoricul și programul din baza Lambda într-o tranzacție read-only sub identitatea lambda_sync, apoi îngheață predicția formulei active și a candidatului E3 opponent-adjusted Poisson construit pe ținte mixte E4 goluri+xG, cu ponderile E5 eligibile selectate pe toate cele trei sezoane; când fereastra E3 nu are suficiente meciuri, candidatul revine la ratingul E4. Snapshot-urile sunt insert-only și sunt permise numai strict înainte de kickoff; repetarea jobului nu rescrie Lambda deja înghețat. Scorarea compară active/candidat pe perechi cu același fixture și kickoff. La următoarele sincronizări, după ce meciul devine FT, rezultatul real este atașat snapshot-ului fără a modifica valorile pre-meci. Tabelul `usa_mls.shadow_predictions` este creat prin migrarea izolată `007-mls-shadow-predictions.sql`; rolul `lambda_web` are SELECT, iar `lambda_sync` are SELECT/INSERT/UPDATE.
- Raportul săptămânal include `same_match_comparison`: fiecare parametru E3/E4/E5 pe eșantionul comun, reperul Poisson mobil 12 luni, formula activă, devianța candidatului, diferența pereche față de reper și intervalul CI95, media Lambda gazde/oaspeți, media golurilor reale și N. Pentru o singură observație CI95 este NULL. Factorii contextuali lipsă folosesc predicția de bază; selecția parametrilor rămâne blocată dacă validarea nu are acoperire minimă. Nicio formulă nu este promovată automat.
- Shadow candidate: la prima rulare folosește fallback ASA xG 0.50, fereastră 20, E3 decay 0.90/prior 8. După o calibrare reușită, încarcă sursa xG și greutatea selectate pe sezonul anterior, parametrii E3 și ponderile E5 doar pentru factorii eligibili în toate cele trei sezoane; greutățile sunt selectate pe validare, iar testul este numai poartă de eligibilitate. Variabilele `LAMBDA_SHADOW_*` pot suprascrie explicit configurația. Absențele rămân dezactivate cât timp nu există feed confirmat.
- Interfața Lambda nu mai afișează xG ASA sau mențiunile American Soccer Analysis. Datele ASA și atribuirea licenței rămân păstrate separat în backend pentru audit și experimente; nu sunt șterse din baza Lambda și nu sunt folosite ca valori afișate.

Actualizarea numai a interfeței existente (fără migrare, recalculare, sincronizare sau restart de servicii):

```bash
set -euo pipefail; cd /opt/lambda-experimental && git fetch --no-tags origin feat/lambda-stage2-isolated-db && git cat-file -e FETCH_HEAD:lambda-experimental/deploy/update-existing-install.sh && git show FETCH_HEAD:lambda-experimental/deploy/update-existing-install.sh | sudo env LAMBDA_FRONTEND_ONLY=1 bash -s
```

Actualizarea completă a instalării existente (rulează numai când este necesară o migrare/release completă și după backup):

```bash
sudo bash /opt/lambda-experimental/deploy/update-existing-install.sh
```

Updaterul existent aplică migrarea 007 în baza izolată, publică release-ul și păstrează mecanismul de rollback. După instalare, sincronizarea zilnică alimentează shadow-ul; cifrele reale apar după ce snapshot-urile pre-meci au rezultate FT. CI folosește date sintetice și verifică logica, nu pretinde rezultate istorice reale.

## Surse și validare

- Istoricul meciurilor, clasamentele, programul și echipele sunt sincronizate în baza izolată Lambda.
- ASA xG este păstrat separat de Lambda. Reconcilierea ASA disponibilă este raportată distinct; xG ASA nu este introdus automat în formula activă.
- `match_stats` xG are propriul indicator de acoperire și nu este confundat cu acoperirea ASA.
- Testele cronologice evaluează separat sezoanele 2024, 2025 și 2026, aleg parametrii numai pe date anterioare sezonului testat și compară devianța Poisson cu reperul mediei ligii pe ultimele 12 luni.
- Rezultatele testelor nu modifică formula activă. Parametrii experimentali nu sunt promovați doar pentru că au performanță bună pe eșantionul de test.

## API

Endpoint-uri implementate:
- `GET /health`
- `GET /api/v1/leagues`
- `GET /api/v1/mls/calendar`
- `GET /api/v1/mls/overview`
- `GET /api/v1/mls/standings/{group}`
- `GET /api/v1/mls/teams/{team_id}`
- `GET /api/v1/mls/sources/match-stats/status`
- Endpoint-urile read-only ASA documentate în `docs/API_CONTRACT.md`.

API-ul de prezentare folosește exclusiv conexiune PostgreSQL read-only prin rolul `lambda_web` și fișierul de parole protejat din `/opt/lambda-experimental/secrets`. Jobul de sincronizare folosește separat rolul `lambda_sync`. Jobul de learning citește baza în mod read-only și scrie rapoarte/snapshot-uri numai în directorul persistent de date.

## Operare și date

- Baza sursă `elefant` este accesată numai SELECT de către rolul dedicat de citire.
- Scrierile sincronizării se limitează la baza izolată `lambda` și la rolul `lambda_sync`.
- API-ul web folosește numai `lambda_web`, cu tranzacții read-only.
- Datele persistente MLS sunt păstrate în `/opt/lambda-experimental/data`, în afara directoarelor release.
- Sincronizarea zilnică pornește recalcularea MLS numai la succes; recalcularea pornește backupul, iar backupul declanșează calibrarea săptămânală. Timer-ele learning și backup sunt unități de compatibilitate dezactivate; calibrarea are timer săptămânal propriu. Updaterul existent execută la instalare sincronizarea inițială, recalcularea Lambda și backupul, apoi verifică joburile înainte să declare update-ul reușit. Backup-ul folosește format PostgreSQL custom, verifică arhiva cu `pg_restore --list` și păstrează 14 zile.
- Nu se folosesc site-ul, domeniile, API-urile sau datele oficiale MLS.
- Nu se apelează direct API-Football.
- Nu se modifică AlohaScan, PM2, cron, Nginx, firewall sau serviciile sale.
- Nu se comit credențiale, parole, IP-uri private sau stringuri de conexiune.
- Orice câmp neverificat sau indisponibil este reprezentat prin —.

## Calendar MLS

Configurația de calendar este păstrată în baza izolată și poate conține faze viitoare cu date exacte încă neconfirmate. Regulile fără surse suficiente rămân marcate pending; nu se inventează date sau structuri de competiție.

## Rulare locală

Din directorul proiectului:

```bash
PYTHONPATH=. .venv/bin/uvicorn backend.platform.api.app:app --host 127.0.0.1 --port 8765
```

Testele contractului API, PostgreSQL și interacțiunii browser:

```bash
PYTHONPATH=. .venv/bin/pytest -q backend/tests tests
```

Testele browser folosesc date simulate pentru a verifica navigarea și layout-ul mobil. Ele nu înlocuiesc verificarea endpoint-urilor și a siglelor pe serverul live.


## Audit ASA pentru loturi și antrenori MLS

Auditul exploratoriu ASA se execută separat, la cerere, fără conexiuni PostgreSQL și fără scrieri în baze de date:

```bash
PYTHONPATH=/opt/lambda-experimental/current /opt/lambda-experimental/.venv/bin/python -m backend.leagues.mls.roster_audit --season 2026
```

Pentru a include toate înregistrările jucătorilor, nu doar un eșantion de cinci pe echipă, adaugă `--include-players`.

Raportul compară cele 30 de echipe identificate în meciurile sezonului cu profilurile jucătorilor, înregistrările de participare pe echipă și antrenorii observați în ultimul meci ASA disponibil. Participarea statistică nu este echivalentă cu lotul oficial complet; antrenorul observat nu este automat confirmat ca actual. Catalogul ASA consultat nu documentează endpointuri pentru accidentări, suspendări sau praguri de cartonașe. Auditul nu modifică Elefant, baza Lambda, fișiere sau servicii.
