# AUDIT COMPLET LAMBDA — REZULTATUL AUDITULUI REPO

**Acces server:** NU AM ACCES DIRECT LA SERVERUL VULTR/SSH ÎN ACEASTĂ SESIUNE. Nu există un instrument SSH/remote shell disponibil și în branch nu există workflow de relay către VPS. Am putut citi repository-ul și GitHub Actions, nu instalarea live.

**Repository:** soareluna2025/cartelinho  
**Branch:** feat/lambda-stage2-isolated-db  
**SHA auditat:** 461016eadaedef5480b353ebbb3a7928c06ad051  
**Data commitului auditat:** 2026-12-08 18:47:44 UTC  
**Primul commit Lambda:** 97ee7171654f3471a181e3ced73e76cd2a5d202e — Create isolated Lambda Experimental project foundation  
**Starea auditului:** audit de cod și CI; auditul instalării VPS rămâne neconfirmat din lipsa accesului.

## Metodă și limite

- Am recitit fișierele din branch-ul indicat, arborele Git, istoricul commiturilor care ating lambda-experimental, fișierele SQL, serviciile systemd, scripturile de instalare/actualizare, documentația, testele și ultimele workflow-uri.
- Am citit logurile GitHub Actions și am descărcat artefactul de capturi generat de CI.
- Nu am executat comenzi pe VPS, nu am conectat la PostgreSQL Elefant, nu am citit fișiere de pe server și nu am accesat AlohaScan.
- Nu am rulat deploy, restart, migrații, install, ștergeri sau editări de cod. Singura modificare făcută după audit este adăugarea acestui raport în repository, conform instrucțiunii de livrare pentru un raport prea lung.
- Nu am accesat parole, token-uri, chei SSH sau secrete GitHub.
- [NU ȘTIU] pentru starea serverului înseamnă concret că nu există sesiune SSH, remote shell sau workflow de relay accesibil în această sesiune; cele două workflow-uri Lambda din repository sunt CI, nu deploy/relay.

Etichete:
- [TESTAT] — există test/CI care execută comportamentul numit; este indicat dacă datele sunt simulate.
- [DOAR COD] — implementarea există în branch, dar nu există dovadă că a fost executată pe VPS.
- [PE SERVER] — se folosește numai când există confirmare live din server. În acest audit nu pot atribui această etichetă niciunui serviciu sau tabel.
- [NEINSTALAT] — funcționalitatea nu există în branch sau nu este livrată în codul verificat.
- [NU ȘTIU] — nu se poate confirma; motivul concret este menționat.

---

# 1. CE AM CERUT vs CE ESTE IMPLEMENTAT

| Cerință | Stare în branch | Dovadă și limită | Instalare VPS |
|---|---|---|---|
| Fără mlssoccer.com | [DOAR COD] Nu am găsit folosire în sursele Lambda citite. Există și testul test_repository_contains_no_prohibited_official_mls_source_or_direct_api_host în tests/test_repository_safety.py. | Testul caută surse oficiale interzise și hosturi API directe. Nu demonstrează singur starea VPS. | [NU ȘTIU] |
| AlohaScan neatins | [DOAR COD] Lambda citește Elefant prin backend/core/read_only_db.py cu user cartelinho_reader și tranzacție read-only. Diff-ul Lambda nu include fișiere din aplicația AlohaScan. | Atenție: setup-isolated-postgres.sh și update-existing-install.sh execută GRANT SELECT în Elefant cu postgres pentru privilegii lipsă. Nu scriu rânduri Aloha, dar modifică ACL-urile sursei. Aceasta contrazice o interpretare strictă „nu modifica deloc Elefant”. | [NU ȘTIU] Nu am verificat PM2, /root/scannerv2, Nginx, firewall sau PostgreSQL 14/main. |
| Datele să provină numai din Elefant | [PARȚIAL] Istoricul, programul, clasamentele, echipele, stadioanele, match_stats și evenimentele sunt copiate din Elefant. ASA este o sursă externă separată, iar calendarul 2027 are surse externe documentate. | backend/platform/sync/mls_sync.py și asa_source.py; deploy/sql/002-mls-calendar-2027.sql. Sigla ligii este un URL static API-Sports, nu o siglă copiată din Elefant. | [NU ȘTIU] |
| Logo-uri | [PARȚIAL] Siglele echipelor vin din public.teams.logo, copiate în usa_mls.teams.logo. | backend/platform/sync/mls_sync.py::_teams_query și backend/leagues/mls/screens.py::_read_logo_map. Sigla MLS este încărcată din media.api-sports.io/football/leagues/253.png. Testele folosesc logo-uri SVG de probă. | [NU ȘTIU] |
| Cupele excluse | [NU ȘTIU] Nu există filtru explicit după round/stage/competition în SELECT-ul fixtures_history sau fixtures. Filtrul principal este league_id=253. | Dacă meciurile de playoff/Cupă sunt înregistrate de sursă sub același league_id, codul nu le exclude prin round/stage. Nu pot confirma din cod că toate meciurile de Cupă sunt excluse. | [NU ȘTIU] |
| ASA separat, cu atribuire | [DOAR COD] ASA este sincronizat separat în common.raw_source_records și usa_mls.match_xg; xG ASA nu intră în formula activă. | backend/platform/sync/mls_sync.py::_sync_asa; backend/leagues/mls/asa_source.py; backend/leagues/mls/asa_api.py. API-ul returnează licența și atribuirea ASA. Nu se sincronizează team_xgoals, player_xgoals sau shots; endpoint-ul shots răspunde not_synced. | [NU ȘTIU] |
| Ecran țări cu SUA închis la intrare | [TESTAT] Cardul SUA este închis inițial și se deschide la apăsare. | tests/test_frontend_browser.py::test_mobile_usa_expand_conferences_team_and_screenshots; API-urile sunt mock-uite prin route.fulfill. | [NU ȘTIU] |
| MLS, MLS Vest, MLS Est | [TESTAT] Există card MLS și navigare separată spre clasamentele Vest/Est. | frontend/index.html și testul Playwright de mai sus. | [NU ȘTIU] |
| Pagina echipei: logo, nume, Λ în antet fix | [TESTAT] Antetul este sticky; are logo, nume și Lambda. | frontend/index.html; captura 07-team-390x844.png din artefactul CI. | [NU ȘTIU] |
| Pagina echipei: „Ultimele 5” și „Următoarele 3” | [TESTAT] Ambele secțiuni sunt implementate și testate. | backend/leagues/mls/screens.py::team și tests/test_frontend_browser.py. Numărul real poate fi mai mic dacă nu există date. | [NU ȘTIU] |
| Echipa selectată mereu în stânga | [PARȚIAL] Echipa selectată primește chenar verde, dar nu rămâne mereu în stânga. | frontend/index.html așază echipa selectată pe partea reală de teren: stânga când joacă acasă, dreapta când joacă în deplasare. Testul verifică exact cazul în care echipa selectată este în dreapta. Macheta documentată cere varianta A, cu echipa în stânga. | [NU ȘTIU] |
| Fișa meciului conform machetei | [PARȚIAL] Există fișă pentru meci jucat și programat: scor, pauză, Λ dacă există snapshot, stadion, arbitru, evenimente, statistici, xG Aloha și xG ASA. | frontend/index.html; backend/leagues/mls/screens.py::match_detail; testul browser verifică date simulate. | [NU ȘTIU] |
| Echipa selectată evidențiată în fișa meciului | [NEINSTALAT] Nu am găsit aplicarea clasei selected pe echipa selectată în match screen. | makeTeam din frontend/index.html nu primește/folosește selectedTeamId; testul de fișă nu verifică evidențierea. | [NU ȘTIU] |
| Totul automat, fără intervenție umană | [PARȚIAL] Există timer de sync, lanț OnSuccess pentru learning și backup și timer săptămânal de calibrare. | Nu există automatizare completă pentru certificate, patch-uri OS, alerte externe, promovarea formulei, verificarea sezonului nou, restore live sau deploy automat. | [NU ȘTIU] |
| Rând „Λ mediu vs goluri reale” | [NEINSTALAT] Nu apare în frontend. | overview afișează separat goluri istorice/partidă pe 12 luni și media Lambda a snapshot-urilor viitoare; nu le compară într-un rând cu abatere și eșantion. | [NU ȘTIU] |
| Grupe Λ mic/mediu/mare | [NEINSTALAT] Nu există clasificare în frontend sau praguri validate. | Nu există praguri definite în engine.py. | [NU ȘTIU] |
| Etichetă „în test” uniformă | [NEINSTALAT] Există mesaj despre calibrare/candidat, nu etichetă per formulă sau feature. | frontend/index.html; calibration_job.py. | [NU ȘTIU] |
| Teste formulă 2024/2025/2026 | [TESTAT] Codul benchmark are test seasons 2024, 2025, 2026 și validare pe sezonul anterior. | 2024 se validează pe 2023; 2025 pe 2024; 2026 pe 2025. Testele folosesc seturi sintetice. Rezultate reale din baza VPS: [NU ȘTIU]. | [NU ȘTIU] |
| Italia Serie A și Serie B | [NEINSTALAT] Nu există backend/leagues/ita, motor sau tabele de ligă Italia în branch. | Structura MLS este singurul motor implementat. | [NU ȘTIU] |

## 1.1. Constatări prioritare

1. Cerința „echipa selectată în stânga” nu este respectată pentru meciurile în deplasare.
2. Fișa meciului nu evidențiază echipa selectată.
3. Nu există rândul Λ mediu vs goluri reale, grupe Λ mic/mediu/mare sau etichetă uniformă „în test”.
4. Filtrarea după league_id=253 nu demonstrează excluderea tuturor rundelor de Cupă/playoff.
5. API-ul expune unele rute ASA pentru date care nu sunt sincronizate.
6. Ultimul CI principal este ROȘU, chiar dacă CI-ul updaterului este verde.
7. Nicio informație despre starea VPS nu poate fi certificată în această sesiune.

---

# 2. TOATE MODIFICĂRILE

## 2.1. Interval și volum

- SHA de început al proiectului Lambda: 97ee7171654f3471a181e3ced73e76cd2a5d202e.
- SHA auditat: 461016eadaedef5480b353ebbb3a7928c06ad051.
- GitHub compare raportează 614 commituri după commitul de bază până la SHA-ul auditat.
- Istoricul filtrat după lambda-experimental conține 593 commituri, inclusiv commitul de fundație.
- 111 fișiere au fost raportate de GitHub în diff-ul agregat al intervalului.
- Lista cronologică completă a commiturilor care ating lambda-experimental este în Anexa A.
- Lista agregată a fișierelor schimbate este în Anexa B.

**Limită importantă privind atribuirea:** Git nu înregistrează cine a cerut fiecare schimbare. Autorul Git nu demonstrează dacă cerința a venit de la utilizator sau a fost inițiativa asistentului. Pentru fiecare commit, originea cerinței este [NU ȘTIU] fără conversația exactă asociată. De asemenea, nu pot marca instalarea fiecărui commit pe VPS fără acces SSH. Nu voi deduce instalarea din existența commitului sau din CI verde.

**Limită privind fișierele per commit:** lista de commituri este completă pentru istoricul care atinge lambda-experimental; Anexa B arată toate fișierele din diff-ul agregat. Nu am descărcat individual cele 593 de diff-uri de commit pentru a reconstrui o mapare per-commit fișier-cu-fișier. Nu inventez această mapare. Prin urmare, cerința „fișiere exacte pentru fiecare commit” rămâne PARȚIALĂ.

## 2.2. Etape tehnice vizibile în istoricul commiturilor

- Fundația proiectului izolat Lambda și separarea MLS de restul aplicației.
- Conexiune read-only către Elefant și conexiune writer separată către baza Lambda.
- Schema PostgreSQL izolată, migrații, roluri, preflight și backup.
- Sincronizarea fixtures_history, fixtures, standings, teams, venues, match_stats și match_events.
- Integrarea ASA, reconcilierea pe echipe, dată și scor și separarea xG-ului.
- Motorul W20/P8 și testele cronologice.
- Benchmark-uri 12 luni, recență, xG, avantaj teren propriu, altitudine, deplasare, odihnă și forța adversarului.
- Snapshot-uri pre-meci, înghețare la kickoff și suport pentru reprogramarea fixture-urilor.
- API MLS, API ASA și frontend mobil.
- Scripturi de instalare, actualizare, backup și rollback.
- Teste PostgreSQL, Playwright, testare de instalare și verificare a permisiunilor.

Această listă este grupare tematică, nu înlocuiește lista de commituri din Anexa A.

---

# 3. FRONTEND

Fișier principal: lambda-experimental/frontend/index.html. API-ul este servit din backend/platform/api/app.py, iar datele ecranelor vin din backend/leagues/mls/screens.py.

## 3.1. Ecranul de intrare

- Wordmark Λ LAMBDA.
- Buton „Intră în Lambda”.
- Nu există date dinamice pe ecranul de intrare.
- La apăsare se deschide pagina principală.
- Test: test_mobile_usa_expand_conferences_team_and_screenshots.

## 3.2. Pagina principală / țări

- Cardul SUA este închis inițial: usaPanel hidden, aria-expanded=false.
- Butonul SUA deschide/închide cardul.
- În card: Major League Soccer, MLS Vest și MLS Est.
- Goluri/partidă: historical_goals_12m.total_goals_per_match, calculat din meciurile FT din ultimele 12 luni.
- Λ mediu al programului: forecast_lambda_30d.lambda_total, media snapshot-urilor active și pre-meci pentru meciurile următoarelor 30 de zile.
- Acoperire: numărul meciurilor viitoare cu snapshot raportat la numărul fixture-urilor viitoare.
- Ultima actualizare: last_sync_success_at.
- Ultima calibrare și mesajul dacă există candidat: common.job_status, prin endpoint-ul overview.
- Câmpul vechi lambda_total din overview este alias pentru media golurilor istorice, nu predicție. Frontend-ul trebuie să folosească historical_goals_12m și forecast_lambda_30d separat.
- Nu există rând comparativ Λ mediu vs goluri reale.
- Nu există indicator de acoperire xG pe pagina principală.
- Nu există meniu de țări complet; în branch este prezent doar modulul SUA.

Endpoint: GET /api/v1/mls/overview.

## 3.3. Clasamente MLS Vest și MLS Est

- Se deschid prin butoanele MLS Vest și MLS Est.
- Lista vine din GET /api/v1/mls/standings/{group}.
- Poziția vine din standings.rank.
- Numele și ID-ul echipei vin din standings.
- Logo-ul vine din usa_mls.teams.logo, sincronizat din public.teams.logo.
- Λ echipei este calculat din istoricul FT prin calculate_team_lambda.
- Numele lung este tăiat cu ellipsis în layout-ul mobil.
- Dacă logo-ul lipsește, nu se inventează logo-placeholder.
- Dacă Lambda nu are minimum de istoric, se afișează —.
- Testele folosesc 15 echipe sintetice pentru fiecare conferință, nu clasamentul live.

## 3.4. Pagina echipei

- Antetul este sticky și include logo, nume și Λ echipei.
- Secțiunea ULTIMELE 5 arată până la cinci meciuri încheiate.
- Secțiunea URMĂTOARELE 3 arată până la trei fixture-uri viitoare.
- Meciurile istorice folosesc snapshot dacă există; altfel se poate calcula Lambda retroactiv din istoricul disponibil.
- Câmpul lambda_source distinge snapshot, retroactiv și indisponibil.
- Meciurile viitoare folosesc numai snapshot pre-meci salvat. Dacă lipsește snapshot-ul, valorile sunt —; frontend-ul nu calculează arbitrar la cererea paginii.
- Echipa selectată are chenar verde, dar poziția ei urmează poziția reală acasă/deplasare. În deplasare apare în dreapta. Aceasta diferă de macheta care cere echipa selectată în stânga.
- Dacă nu există program, se afișează „Programul nu este disponibil încă”.
- Dacă lipsesc datele istorice, lista poate fi goală; nu se fabrică meciuri.
- Endpoint: GET /api/v1/mls/teams/{team_id}.

## 3.5. Fișa meciului

Pentru meci jucat:
- scor final, status, pauză, dată/oră;
- Λ gazde, Λ total și Λ oaspeți numai dacă există snapshot pentru fixture_id + match_start;
- stadion și oraș;
- arbitru;
- evenimente: gol, penalty, penalty ratat, autogol, cartonașe, schimbări și departajare;
- statistici din payload-ul raw Elefant match_stats;
- xG Aloha din usa_mls.match_stats_xg;
- xG ASA din usa_mls.match_xg;
- forma recentă și H2H sunt calculate pentru fixture-uri viitoare, nu sunt completate în aceeași manieră pentru meciurile deja încheiate.

Pentru meci programat:
- dată/oră, status, echipe, logo-uri, stadion dacă există;
- formă recentă și H2H dacă există date;
- Lambda numai dacă snapshot-ul pre-meci există;
- nu afișează xG/statistici înainte de a exista date.

Limitări:
- Nu există evidențierea echipei selectate în fișa meciului.
- Fișa nu recalculează retroactiv Lambda dacă snapshot-ul lipsește.
- Lipsa snapshot-ului nu este înlocuită cu o valoare inventată.
- Unele erori sunt transformate în răspuns generic match_detail_unavailable.

Endpoint: GET /api/v1/mls/matches/{fixture_id}.

## 3.6. Butoane și navigare

- Intră în Lambda: intră în home.
- SUA: extinde/restrânge cardul.
- MLS Vest / MLS Est: deschide clasamentul.
- Rând echipă: deschide pagina echipei.
- Card meci din ultimele 5/următoarele 3: deschide fișa meciului.
- Butoane back: întoarcere la ecranul anterior.
- Nu există bottom navigation în frontend-ul curent, deși macheta lambda-macheta.html are ACASĂ / CAMPIONATE / SELECȚII.

## 3.7. Comportament la lipsă de date și erori

- Lambda insuficientă: —.
- Fără program: „Programul nu este disponibil încă”.
- Logo absent: imaginea nu este fabricată; poate rămâne spațiu gol.
- API unavailable: backend-ul poate întoarce database=unavailable; frontend-ul nu are un sistem complet de stări LIVE/STALE/ERROR pentru fiecare secțiune.
- Sincronizare veche: există avertisment după 36 de ore, testat cu payload mock.
- Sincronizare partială: overview citește common.job_status, unde sync-ul este înregistrat success chiar dacă sync_journal este partial; UI poate să nu distingă sincronizarea parțială.

## 3.8. Capturi 390×844 și diferențe față de machete

Artefact CI: lambda-iphone-screenshots, ID 16200502731, generat de run 48134468162. Conține:
- 01-splash-390x844.png
- 02-home-usa-collapsed-390x844.png
- 03-home-expanded-390x844.png
- 04-usa-expanded-390x844.png
- 05-west-standings-390x844.png
- 06-east-standings-390x844.png
- 07-team-390x844.png
- 08-match-played-390x844.png
- 09-match-scheduled-390x844.png
- lambda-iphone-390x844.png

Primele nouă sunt 390×844; ultima este 780×1688 din device_scale_factor=2. Capturile sunt din CI, nu din server:
- API-urile sunt interceptate prin page.route(... route.fulfill(...)).
- Logo-urile sunt înlocuite cu SVG local la cdn.example.
- Valorile echipelor, meciurilor, scorurilor, xG și statisticilor sunt exemple sintetice.
- Capturile Playwright folosesc full_page=false, deci arată viewport-ul, nu întregul conținut scrollabil.
- Testul de splash separat face o captură full-page.
- Nu am salvat aceste PNG în docs/audit deoarece nu sunt capturi cu date reale de producție și nu pot prezenta mock-urile drept capturi live. Nu am acces la VPS pentru capturi reale.

Diferențe față de docs/design:
- docs/design/lambda-macheta.html are bottom navigation; frontend-ul curent nu.
- docs/MLS_DASHBOARD_MAPPING.md descrie vechiul ecran static cu „30 echipe”; UI actual este dinamic și nu afișează acea etichetă.
- docs/MLS_DASHBOARD_MAPPING.md spune că meciurile jucate sunt afișate America/New_York; codul actual formatează în Europe/Berlin.
- docs/design/CAPTURI.md cere varianta A pentru pagina echipei, echipa selectată în stânga; implementarea actuală o păstrează pe partea reală acasă/deplasare.
- Macheta fișei meciului cere evidențierea echipei selectate; implementarea nu o face.
- Macheta principală are footer simplu ASA; UI actual are status de calibrare și actualizare.
- Sigla MLS este remote API-Sports, nu copiată din Elefant.

---

# 4. BACKEND

Fișiere principale:
- backend/platform/api/app.py
- backend/leagues/mls/screens.py
- backend/leagues/mls/asa_api.py
- backend/leagues/mls/learning_api.py
- backend/leagues/mls/audit_api.py
- backend/platform/db/lambda_database.py
- backend/platform/db/read_only.py
- backend/core/read_only_db.py

## 4.1. API montat efectiv în aplicație

app.py montează numai screens_router și asa_router. Nu montează learning_api.router și nici audit_api.router.

Rute montate:
- GET /health — verifică doar procesul FastAPI; nu verifică PostgreSQL, sync sau Lambda.
- GET /api/v1/leagues — lista ligilor înregistrate; în prezent MLS.
- GET /api/v1/mls/calendar — calendar și faza selectată din usa_mls.season_calendar.
- GET /api/v1/mls/overview — sezon, format, secțiuni, goluri istorice 12 luni, forecast Lambda 30 zile și telemetry joburi.
- GET /api/v1/mls/sources/match-stats/status — acoperire xG match_stats, cu denominator explicit.
- GET /api/v1/mls/standings/{group} — clasament pentru grupul configurat.
- GET /api/v1/mls/matches/{fixture_id} — fișa meciului.
- GET /api/v1/mls/teams/{team_id} — pagina echipei.
- GET /api/v1/mls/sources/asa/status?season=2026.
- GET /api/v1/mls/sources/asa/games?season=2026.
- GET /api/v1/mls/sources/asa/games/xgoals?season=2026.
- GET /api/v1/mls/sources/asa/teams/xgoals?season=2026.
- GET /api/v1/mls/sources/asa/players/xgoals?season=2026.
- GET /api/v1/mls/sources/asa/games/{game_id}/shots.
- GET /api/v1/mls/sources/asa/reconciliation?season=2026&tolerance_minutes=15.

Rute scrise, dar nemontate:
- backend/leagues/mls/learning_api.py: rutele de latest/history/run pentru engine.
- backend/leagues/mls/audit_api.py: rute de audit manual și ultimul raport.
Nu trebuie prezentate ca endpoint-uri live cât timp routerele nu sunt incluse în app.py.

## 4.2. Erori

- /health poate răspunde OK chiar dacă DB nu este disponibilă.
- Mai multe rute screens prind Exception și returnează database=unavailable, uneori cu HTTP 200.
- match_detail întoarce match_not_found sau match_detail_unavailable.
- Asa API folosește răspunsuri controlate pentru sursă indisponibilă și date nesincronizate.
- Nu există un contract uniform care să diferențieze toate erorile de permisiune, date lipsă și date vechi.
- Nu există cache Redis sau cache HTTP configurat în codul API inspectat.

## 4.3. Porturi și securitate — numai din cod

- API uvicorn: port 8502, serviciul lambda-mls-web.service; unitatea ascultă pe 0.0.0.0.
- PostgreSQL Lambda: port 5433, configurat în setup-isolated-postgres.sh pe 127.0.0.1.
- PostgreSQL Elefant: port 5432, citit cu cartelinho_reader.
- API web: rol lambda_web, tranzacții read-only.
- Sync/learning/calibration: rol lambda_sync pentru scrierea în baza izolată.
- Fișierele pgpass sunt verificate pentru mod 0600 și proprietar.
- Nu am găsit autentificare de utilizator în FastAPI. TLS, reverse proxy, firewall și expunerea externă nu pot fi confirmate fără server.
- lambda-mls-web.service are After=postgresql.service, nu o dependență explicită Requires/After către postgresql@14-lambda.service; aceasta este o posibilă problemă de ordonare la boot.
- Unitatea web de bază setează LAMBDA_PGPASSFILE, în timp ce lambda_database.py citește LAMBDA_WEB_PGPASSFILE. Updaterul poate adăuga drop-in-ul corect; fără config-ul efectiv de pe VPS nu pot confirma ce valoare este activă.

---

# 5. BAZA DE DATE

## 5.1. Arhitectura declarată în cod

- Elefant: sursă, port 5432, user cartelinho_reader, read-only.
- Lambda: bază separată, cluster 14/lambda, port 5433, bind local 127.0.0.1.
- lambda_web: citire read-only din baza Lambda.
- lambda_sync: scriere în baza Lambda.
- setup-isolated-postgres.sh configurează shared_buffers=64MB și max_connections=20; limitele rolurilor sunt lambda_sync=5 și lambda_web=15.
- Acestea sunt setări din script, nu valori confirmate pe VPS.

## 5.2. Scheme și tabele

Schema common:
- sync_journal: fiecare rulare de sincronizare, status running/completed/partial/failed, început/sfârșit, rânduri citite/scrise, detalii JSONB și eroare.
- raw_source_records: sursă, tip entitate, ID sursă, sezon, retrieved_at și payload JSONB.
- job_status: ultima stare a joburilor mls_sync, mls_learning, lambda_backup și mls_calibration.

Schema usa_mls:
- teams: team_id, team_name, logo, venue_id, source_name, retrieved_at.
- matches: fixture_id, league_id, season, match_date, status, echipe, goluri, pauză, arbitru, venue și provenance.
- schedule: fixture_id, league_id, season, match_date, echipe, venue, status_short/status_long.
- standings: league_id, season, group_name, team_id, team_name, rank.
- venues: venue_id, name, city, country, coordonate, altitudine și provenance.
- match_stats_xg: fixture_id, season, home/away team IDs, home_xg, away_xg, reconciliation_status și payload.
- match_xg: ASA game ID, fixture_id, season, home_xg, away_xg, source, retrieved_at, reconciliation_status și payload.
- match_events: fixture_id, event_key, elapsed, elapsed_extra, team/player/assist, event_type, detail, comments și payload.
- lambda_snapshots: fixture_id, match_start, calculated_at, lambda_home, lambda_away, lambda_total, formula_version, sample, frozen_at, legacy_import.
- test_results: sezon, formula_version, cutoff, eșantion, devianță model/baseline, improvement și raport JSONB.
- season_calendar: season_key, phase_name, date interval, rules JSONB, sursa calendarului și verified_at.

## 5.3. Migrații

În branch există:
- 001-lambda-schema.sql
- 002-mls-calendar-2027.sql
- 003-mls-snapshot-job-status.sql
- 004-mls-match-events.sql
- 005-mls-rescheduled-snapshots.sql

[DOAR COD] Aceste fișiere sunt prezente în branch și updaterul le aplică în ordine. [NU ȘTIU] Nu pot confirma care migrații sunt aplicate efectiv pe VPS, checksum-urile lor sau schema reală instalată.

## 5.4. Roluri și drepturi

- cartelinho_reader: citire Elefant; connect_read_only verifică tranzacția read-only.
- lambda_web: citire în baza Lambda; lambda_database.py setează default_transaction_read_only=on și verifică SHOW transaction_read_only.
- lambda_sync: writer în baza Lambda.
- testele verifică faptul că lambda_web nu poate INSERT în matches și că triggerul de snapshot blochează modificarea după kickoff.

Atenție:
- setup-isolated-postgres.sh execută GRANT SELECT pe coloane din Elefant cu rolul postgres.
- update-existing-install.sh execută GRANT SELECT pentru match_events.
- Aceste operații schimbă ACL-urile bazei sursă, chiar dacă nu schimbă rândurile.
- preflight.py doar generează sugestii GRANT; nu le execută.
- Testul repository_safety verifică helperul read-only, nu interzice explicit GRANT-urile din scripturile de instalare.
- Dacă regula dorită este „niciun GRANT/REVOKE sau schimbare ACL în Elefant”, scripturile de setup/update nu respectă integral regula.

## 5.5. Număr de rânduri, migrații live și backup

- [NU ȘTIU] Numărul real de rânduri din fiecare tabel: nu am acces la VPS și nu am rulat SELECT.
- [NU ȘTIU] Migrațiile aplicate efectiv: nu am acces la schema serverului.
- [NU ȘTIU] Data, mărimea și checksum-ul ultimului backup: nu am acces la fișier.
- [DOAR COD] backup-lambda-db.sh execută pg_dump custom, verifică arhiva cu pg_restore --list și păstrează 14 zile.
- [TESTAT] test_snapshot_backup_restore.py execută pg_dump și restaurare într-o bază temporară de test când există serviciul PostgreSQL de test. Aceasta este restaurare reală în CI, nu pe VPS.
- pg_restore --list verifică structura arhivei; singur nu demonstrează că backup-ul se restaurează complet.
- [NU ȘTIU] Restore-ul ultimului backup de producție nu este confirmat.

---

# 6. SURSE

## 6.1. Elefant

Conexiunea este în backend/core/read_only_db.py:
- dbname elefant;
- user cartelinho_reader;
- port 5432;
- tranzacție default_transaction_read_only=on;
- passfile separat.

Sincronizare în backend/platform/sync/mls_sync.py:
- public.fixtures_history: fixture_id, league_id, season, match_date, status_short, home/away team IDs/names, goluri, pauză, referee și venue. Sunt copiate meciurile MLS FT/AET/PEN.
- public.fixtures: programul MLS, echipe, dată, venue și status.
- public.standings: clasament, sezon, grupă, echipă, rank.
- public.teams: team_id, team_name, logo, venue_id; echipele sunt colectate din standings, fixtures_history și fixtures.
- public.venues: datele stadioanelor relevante.
- public.match_stats: expected_goals pe echipă și payload raw cu statistici.
- public.match_events: evenimente pentru meciuri încheiate.

## 6.2. Duplicate și corecturi

- Fixtures, matches, standings, teams, match_stats_xg și alte tabele folosesc upsert/ON CONFLICT.
- Standings folosește DISTINCT ON pentru sezon/grupă/echipă.
- Match events elimină duplicatele identice pe fixture și source_event_key.
- Raw records sunt upsert-uite pe source/entity/source_id/season.
- Corecturile din sursă actualizează ținta la următoarea sincronizare.
- raw_source_records nu păstrează toate versiunile succesive: conflictul înlocuiește payload-ul și retrieved_at. Prin urmare, nu este un jurnal complet, imuabil, al tuturor corecturilor sursei.
- Nu există o ștergere generală a rândurilor-țintă care dispar din sursă; evenimentele au tratament separat. Rânduri vechi pot rămâne dacă sursa le elimină complet.
- Statusurile PST/CANC/SUSP și alte stări rămân în schedule; ecranele exclud statusurile neeligibile din programul următoarelor meciuri.

## 6.3. ASA

- backend/leagues/mls/asa_source.py face cereri către API-ul American Soccer Analysis, cu allow-list, timeout și limită de răspuns.
- _sync_asa sincronizează echipe ASA, games și game_xgoals pentru sezoanele de evaluare 2024–2026.
- Payload-urile originale sunt păstrate separat în common.raw_source_records.
- Reconcilierea folosește maparea echipelor, data UTC și toleranță de 15 minute; pentru cazuri extinse verifică scorul final și unicitatea.
- Rezultatele sunt clasificate matched/rejected/ambiguous/unmatched.
- ASA xG este păstrat în usa_mls.match_xg, separat de match_stats_xg.
- Atribuirea și licența CC BY-SA 4.0 sunt returnate de API.
- ASA xG nu intră în formula activă.
- team_xgoals, player_xgoals și shots nu sunt colectate de _sync_asa; endpoint-urile respective pot întoarce liste goale sau not_synced.
- Endpoint-ul reconciliation consultă snapshot-urile ASA deja sincronizate în baza Lambda; nu demonstrează o verificare live a API-ului ASA la fiecare acces.

## 6.4. Logo-uri și surse externe

- Logo-urile echipelor: Elefant public.teams.logo.
- Sigla ligii MLS: URL static media.api-sports.io/football/leagues/253.png.
- Nu am găsit apel direct către endpoint-ul API-Football în sursele Lambda inspectate. Testul repository_safety interzice hosturile directe API-Football/API-Sports de date.
- Un URL de imagine API-Sports rămâne totuși o dependență externă pentru sigla MLS.
- Calendarul 2027 din migrarea 002 are surse externe documentate; nu este copiat din Elefant.
- Nu am găsit referințe la mlssoccer.com în codul Lambda verificat.
- Nu există filtru round/stage în query-ul de sincronizare; excluderea completă a meciurilor de Cupă/playoff nu este demonstrată.

---

# 7. CALCULELE MOTORULUI

## 7.1. Formula activă

Fișier: backend/leagues/mls/engine.py.  
Versiune: mls-lambda-w20-p8-v1.  
Fereastră: maximum 20 de meciuri pentru fiecare rol de teren.  
Prior: 8.  
Minimum: 3 observații pentru fiecare componentă atac/apărare.  
Minimum istoric de ligă: 30 meciuri FT anterioare zilei evaluate.

Formula activă folosește:
- golurile marcate de gazde;
- golurile primite de gazde;
- golurile marcate de oaspeți;
- golurile primite de oaspeți;
- media ligii gazde și media ligii oaspeți, calculate din istoricul FT disponibil înainte de ziua meciului.

Pentru o rată observată:
R = (suma golurilor + 8 × media ligii) / (număr observații + 8).

Rata este calculată separat pentru:
- home_scored;
- home_conceded;
- away_scored;
- away_conceded.

Λ gazde:
μ_home × (atacul gazdelor acasă / μ_home) × (golurile primite de oaspeți în deplasare / μ_home).

Λ oaspeți:
μ_away × (atacul oaspeților în deplasare / μ_away) × (golurile primite de gazde acasă / μ_away).

Λ total:
suma valorilor Λ gazde și Λ oaspeți după rotunjirea fiecăreia la 4 zecimale, apoi rotunjirea sumei la 4 zecimale.

Λ echipă:
media dintre rata regularizată de goluri marcate acasă și rata regularizată de goluri marcate în deplasare. Sunt necesare minimum 3 observații pentru fiecare.

Important:
- Media ligii folosită de formula activă este cumulativă pe istoricul disponibil înaintea zilei, nu media ultimelor 12 luni.
- Fereastra de 20 este per echipă și per rol de teren, nu ultimele 20 de meciuri totale ale echipei.
- Meciurile din aceeași zi nu sunt adăugate în istoric până după calcularea tuturor meciurilor acelei zile.
- Istoricul motorului este FT; AET/PEN sunt păstrate în baza normalizată, dar nu intră în formula activă.

## 7.2. Exemplu numeric — FICTIV, nu date de server

Presupuneri:
- μ_home = 1,50;
- μ_away = 1,20;
- echipa A: 34 goluri marcate în ultimele 20 acasă și 24 primite;
- echipa B: 26 goluri marcate în ultimele 20 în deplasare și 29 primite.

Rate regularizate:
- A home scored = (34 + 8×1,50) / 28 = 1,6429.
- A home conceded = (24 + 8×1,20) / 28 = 1,2000.
- B away scored = (26 + 8×1,20) / 28 = 1,2714.
- B away conceded = (29 + 8×1,50) / 28 = 1,4643.

Rezultat:
- Λ gazde = 1,6037.
- Λ oaspeți = 1,2714.
- Λ total = 2,8751.

Nu este un meci real și nu provine din server. Exemplul real cerut nu poate fi recalculat fără citirea datelor live.

## 7.3. Ce nu intră în formula activă

Nu intră:
- xG Elefant/match_stats;
- xG ASA;
- șuturi, posesie, cornere, cartonașe;
- evenimente;
- arbitru;
- stadion, altitudine;
- distanță de deplasare;
- zile de odihnă;
- forța adversarului;
- conferința Est/Vest ca prior;
- accidentări, lot, titulari, schimbări de antrenor sau vreme.

Acestea există doar ca date afișate sau candidate experimentale. Nu trebuie confundate cu intrări ale formulei active.

## 7.4. Evaluarea erorii

- Se folosește Poisson deviance pe golurile gazdelor și oaspeților.
- Pentru goluri reale zero, termenul este 2×Λ.
- Devianța pe meci este suma celor două devianțe; mai mic înseamnă mai bine.
- Reperul benchmark-ului este media golurilor gazdelor și oaspeților pe ultimele 12 luni.
- Formula activă folosește media cumulativă all-history; candidații de bază pot folosi reperul 12m.
- Selecția parametrilor se face pe sezonul anterior, nu pe sezonul test.
- _evaluate_paired_batch compară modelele pe aceleași rânduri: un rând intră numai dacă fiecare model din comparație poate produce predicția.
- test_same_sample este raportat ca verificare de eșantion; codul nu păstrează o listă publică a fiecărui fixture ID evaluat.

## 7.5. Teste 2024, 2025, 2026 și candidați

| Sezon test | Sezon validare | Formula activă | Candidați de bază | Rezultate reale server |
|---|---|---|---|---|
| 2024 | 2023 | W20/P8, all-history | W10/W20/W30 × P4/P8/P12, baseline 12m | [NU ȘTIU] |
| 2025 | 2024 | W20/P8, all-history | W10/W20/W30 × P4/P8/P12, baseline 12m | [NU ȘTIU] |
| 2026 | 2025 | W20/P8, all-history | W10/W20/W30 × P4/P8/P12, baseline 12m | [NU ȘTIU] |

Parametri feature:
- recency_weighted_goals: decay 1.00, 0.95, 0.90;
- match_stats_xg_blend: weight 0, 0.25, 0.50, 0.75;
- asa_xg_blend: weight 0, 0.25, 0.50, 0.75;
- incremental_home_advantage: -0.05, 0, 0.05;
- altitude_difference: -0.05, 0, 0.05;
- away_travel_distance: -0.05, 0, 0.05;
- rest_days_difference: -0.05, 0, 0.05;
- opponent_strength: decay 1.00/0.95/0.90 și prior 4/8/12.

Feature-urile sunt evaluate separat și selectate pe sezonul anterior. Nu sunt promovate automat. Testele unitare folosesc date sintetice; nu confirmă performanța reală pe server.

## 7.6. Scurgeri de date din viitor

Protecții în cod:
- sortare cronologică;
- grupare pe zi;
- predicție înainte de adăugarea scorurilor zilei curente;
- calculate_fixture_lambda filtrează strict match_day < fixture_day;
- benchmark-ul selectează parametri pe sezonul anterior;
- teste pentru same-day leakage și test-seasons.

[TESTAT] test_same_day_scores_never_leak_into_each_other, test_future_fixture_uses_only_history_before_its_calendar_day, test_each_test_season_uses_only_previous_season_for_parameter_selection și test_future_test_results_cannot_change_prior_validation_or_selected_parameters.

Limită: testele sunt sintetice și nu înlocuiesc auditul unui export complet real. Derivarea feature-urilor de odihnă/deplasare/altitudine trebuie verificată separat pe datele complete de producție.

## 7.7. Snapshot și retroactiv

- Snapshot-ul pre-meci se salvează în usa_mls.lambda_snapshots.
- Înainte de kickoff poate fi actualizat.
- La/după kickoff triggerul PostgreSQL îl face imuabil.
- Pentru meciuri reprogramate, cheia include fixture_id și match_start, astfel încât kickoff-ul nou poate avea snapshot separat.
- legacy_import marchează snapshot-urile aduse din fișiere vechi.
- În pagina echipei, meciurile istorice folosesc snapshot dacă există; dacă nu, motorul recalculează retrospectiv din istoricul ulterior disponibil.
- „Retroactiv” nu este valoarea care a fost salvată înainte de meci. Este o reconstrucție ulterioară și nu poate fi folosită drept dovadă de predicție pre-meci.
- Fișa meciului citește snapshot-ul salvat; nu face fallback retroactiv.

De ce există puține snapshot-uri:
- [NU ȘTIU] numărul actual și motivele concrete nu pot fi citite fără server.
- Codul creează snapshot numai pentru fixture-uri viitoare din schedule, cu dată strict viitoare, status eligibil, istoric de minimum 30 de meciuri și minimum 3 observații pentru fiecare componentă.
- Dacă nu există program viitor sau datele/samples nu sunt suficiente, snapshot-ul nu se creează.
- Trebuie verificat în baza live dacă există program, câte fixture-uri sunt eligibile și ce motiv de skip este raportat.

## 7.8. De ce season_comparison poate avea NULL

În codul actual:
- calibration_job.py citește active_formula_test.model_poisson_deviance_per_match;
- mls_chronological.py produce această cheie prin _metrics;
- active_test_deviance devine NULL dacă raportul nu are predicții comune evaluate pentru comparație.

Dacă selected_test_deviance este numeric, dar active_test_deviance este NULL, trebuie verificat JSON-ul exact generat, versiunea care l-a produs și dacă schema raportului este veche. Codul curent are cheile aliniate. [NU ȘTIU] Nu pot inspecta latest.json de pe VPS, deci nu pot diagnostica valoarea NULL din raportul instalat.

## 7.9. Ce ar putea apropia Λ de realitate

- date complete și corecte pentru fiecare meci;
- istoric coerent al echipelor, schimbărilor de lot și antrenorilor;
- testarea recenței și a forței adversarului;
- xG Elefant și ASA numai după reconciliere și testare pe același eșantion;
- odihnă, distanță, altitudine și avantaj teren propriu;
- validare sezon cu sezon și calibrare pe eșantioane independente;
- intervale de incertitudine și monitorizare a drift-ului.

Niciunul dintre acești factori nu trebuie introdus în formula activă doar pentru că pare logic.

---

# 8. AUTOMATIZARE

## 8.1. Lanțul din cod

Sync → OnSuccess learning → OnSuccess backup → OnSuccess calibration.

| Proces | Unitate | Program / declanșare | Limite din unitate | Eșec și monitorizare |
|---|---|---|---|---|
| Sync MLS | lambda-sync.service / timer | zilnic 06:30 UTC; persistent | MemoryMax 512M, CPUQuota 50%, TimeoutStartSec 30m | Erorile ridică exit non-zero; sync_journal și job_status |
| Learning | lambda-mls-learning.service | OnSuccess după sync; timer propriu dezactivat | MemoryMax 384M, CPUQuota 50%; fără TimeoutStartSec explicit în unitatea permanentă | job_status și journal; rollback tranzacție |
| Backup | lambda-db-backup.service | OnSuccess după learning; timer propriu dezactivat | fără MemoryMax/CPUQuota/timeout explicit în unitatea citită | job_status, journal și arhiva pg_dump |
| Calibrare | lambda-mls-calibration.service / timer | luni 08:00 UTC; OnSuccess după backup | MemoryMax 768M, CPUQuota 50%, TimeoutStartSec 45m | latest.json, arhivă și job_status |
| Web | lambda-mls-web.service | serviciu permanent | MemoryMax 384M, CPUQuota 50%, un worker | Restart=on-failure; /health verifică doar procesul |

Timer-ele learning și backup există ca unități de compatibilitate, dar updaterul le dezactivează. Nu trebuie presupus că sunt inactive pe VPS fără systemctl is-enabled/is-active.

## 8.2. Problemă: sync partial raportat ca success operațional

În mls_sync.py:
- sync_journal.status devine completed sau partial în funcție de match_stats, venues, match_events și ASA.
- _record_sync_status este apelat cu status success chiar și când sync_journal este partial.
- main() returnează 0 și pentru partial, intenționat.

Consecință:
- systemd OnSuccess pornește learning și după un sync partial.
- common.job_status poate arăta success, în timp ce sync_journal arată partial.
- calibration_job verifică job_status success, nu statusul detaliat din sync_journal.
- overview citește job_status și frontend-ul poate să nu afișeze clar sincronizarea parțială.

Asta nu este neapărat un eșec operațional, dar ascunde diferența dintre „procesul a rulat fără eroare” și „toate sursele au acoperire completă”.

## 8.3. Automatizat în cod

- timer zilnic pentru sync;
- learning după succesul serviciului sync;
- backup după succesul learning;
- calibrare săptămânală;
- raportare job_status și sync_journal;
- snapshot-uri actualizate înainte de kickoff și înghețate după;
- updater cu backup și rollback;
- retenție backup 14 zile;
- calibrarea nu promovează automat formula.

## 8.4. Necesită intervenție manuală sau confirmare

- instalarea/actualizarea branch-ului;
- aprobarea unei formule noi;
- verificarea schimbărilor de format pentru sezon nou;
- restaurare reală pe VPS;
- verificarea backup-ului fizic;
- verificarea timerelor și a jurnalelor;
- confirmarea certificatelor/reverse proxy;
- confirmarea spațiului și RAM disponibile.

## 8.5. De automatizat

- alertă externă la sync/learning/backup/calibration failed sau partial;
- alertă la spațiu disc, RAM, OOM și PostgreSQL indisponibil;
- curățarea release-urilor vechi și a logurilor;
- monitorizarea expirării certificatelor;
- verificare și import calendar nou;
- validarea automată a echipelor noi;
- monitorizarea diferenței dintre job_status și sync_journal;
- restore drill periodic într-o bază temporară;
- actualizări OS/PostgreSQL controlate și raportate.

## 8.6. Memorie și disc

Serverul are 1,9 GB RAM împărțit cu AlohaScan — valoare indicată în cerința utilizatorului, nu măsurată în acest audit.

Limitele din unități:
- web 384 MB;
- sync 512 MB;
- learning 384 MB;
- calibration 768 MB;
- backup fără limită explicită în unitatea citită.

Procesele OnSuccess sunt în mare parte secvențiale, dar web-ul și PostgreSQL rămân active. Limitele individuale nu demonstrează că totalul este sigur. [NU ȘTIU] RAM real, swap, OOM kills, disc și spațiul ocupat nu au fost verificate pe VPS.

---

# 9. TESTE

## 9.1. Ultimele workflow-uri pe SHA-ul auditat

- Lambda Experimental CI — Run 48134468162 — FAILURE.
- Lambda Existing Install Updater Integration CI — Run 48134468155 — SUCCESS.

În primul workflow au eșuat patru teste din backend/tests/test_mls_sync.py:
- test_match_event_sync_replaces_full_fixture_set_in_one_lambda_transaction;
- test_match_event_sync_does_not_delete_fixture_when_source_has_no_events;
- test_match_event_sync_deduplicates_identical_source_rows_before_insert;
- test_match_event_sync_reports_missing_source_columns_without_writing.

Eroarea este TypeError: lambda mock-ului _source_columns nu acceptă argumentul keyword required, introdus de codul curent. Codul apelant trimite required=..., dar monkeypatch-ul din teste acceptă numai argumente poziționale. Este o incompatibilitate între test și semnătura actuală; CI rămâne roșu până la corectarea testelor sau a contractului intern.

## 9.2. Motor și benchmark

- test_mls_lambda_engine.py: formula W20/P8, Poisson deviance, same-day leakage, future fixture și team Lambda. Snapshot-ul folosește FakeCursor în acest test.
- test_mls_chronological_benchmark.py: validare sezon anterior, test 2024/2025/2026, named cursor read-only. Seturile sunt sintetice.
- test_mls_feature_candidates.py: recency, xG blend, feature selection și opponent strength. Seturile sunt sintetice.
- test_asa_reconciliation.py: mapare echipe, toleranță timp, scor final, duplicate, conflicte și valori xG invalide. Folosește fixture-uri controlate.

## 9.3. PostgreSQL

- test_lambda_schema_postgres.py rulează pe PostgreSQL real din serviciul CI și verifică schema, roluri, permisiuni și triggerul de imutabilitate.
- test_snapshot_backup_restore.py execută pg_dump și restaurare într-o bază temporară de test când serviciul PostgreSQL este disponibil.
- Aceste teste nu restaurează backup-ul real de pe VPS.

## 9.4. Frontend

- test_frontend_browser.py folosește Chromium/Playwright la viewport 390×844.
- API-urile sunt simulate cu route.fulfill.
- Logo-urile sunt înlocuite cu SVG local.
- Datele de echipe, scoruri, xG și statistici sunt sintetice.
- test_mls_iphone_screenshot.py capturează splash-ul local, fără API real.

## 9.5. Updater integration

tests/ci/update_existing_install_twice.sh:
- folosește două containere PostgreSQL pentru sursă și Lambda;
- execută scriptul updater și rollback de două ori;
- simulează systemctl, systemd-analyze, systemd-run și curl;
- ASA este mock-uit prin sitecustomize.py;
- statusul backup-ului inițial este introdus în baza de test, fără pg_dump real în acea etapă;
- nu controlează systemd real și nu rulează pe VPS.

Prin urmare, SUCCESS la updater integration confirmă logica testată în containere și cu mock-uri, nu instalarea reală.

---

# 10. GITHUB vs SERVER

## 10.1. GitHub

- Branch: feat/lambda-stage2-isolated-db.
- SHA auditat: 461016eadaedef5480b353ebbb3a7928c06ad051.
- Ultimul commit: Fail fast on missing MLS source column privileges.
- Data: 2026-12-08 18:47:44 UTC.
- CI backend: FAILURE.
- CI updater integration: SUCCESS.

În repository există doar două workflow-uri Lambda:
- lambda-mls-ci.yml;
- lambda-update-existing-install-ci.yml.

Nu am găsit workflow SSH/Tailscale/Vultr de relay către server. Nu există în branch un workflow de deploy care să dovedească instalarea acestui SHA.

## 10.2. Server

- [NU ȘTIU] SHA-ul instalat acum.
- [NU ȘTIU] Cine a instalat release-ul.
- [NU ȘTIU] Data și comanda de instalare.
- [NU ȘTIU] Symlink-ul current și release-ul activ.
- [NU ȘTIU] Dacă migrațiile 001–005 sunt aplicate.
- [NU ȘTIU] Dacă serviciile și timerele sunt active.
- [NU ȘTIU] Dacă baza este populată și dacă snapshot-urile există.
- [NU ȘTIU] Dacă backup-ul se poate restaura.
- [NU ȘTIU] Dacă serviciile AlohaScan au rămas complet neatinse în producție.

Motivul pentru toate: nu există acces SSH/remote shell în sesiune, iar workflow-urile repo-ului sunt CI, nu relay. Nu am executat nicio comandă pe server.

Nu confunda:
- commit existent în GitHub;
- CI verde;
- updater testat în containere;
- release instalat pe VPS;
- API live și date reale.

Sunt cinci lucruri diferite.

---

# 11. CE MAI E DE FĂCUT ȘI CE NU MAI TREBUIE

| Sarcină | De ce | Prioritate | Responsabil | Efort |
|---|---|---|---|---|
| Corectarea celor 4 teste roșii _source_columns | Branch-ul auditat nu are CI principal verde | Obligatoriu înainte de instalare | Dezvoltare | 0,5 zi |
| Verificarea strictă a filtrării Cupă/playoff | Query-urile filtrează league_id, nu round/stage | Obligatoriu înainte de validarea datelor | Dezvoltare + audit date | 0,5–1 zi |
| Eliminarea GRANT-urilor automate în Elefant dacă regula este ACL nemodificabilă | Setup/updater schimbă privilegii sursă | Obligatoriu înainte de orice update care rulează scripturile | Dezvoltare | 0,5 zi |
| Confirmarea branch/release/migrări pe VPS | Nu se cunoaște SHA instalat | Obligatoriu înainte de producție stabilă | Operator VPS + audit | 0,5 zi |
| Verificarea row counts și integrității sursă/țintă | Nu există cifre live în audit | Obligatoriu înainte de validarea datelor | Audit | 0,5–1 zi |
| Restore drill din backup real pe VPS | pg_restore --list nu demonstrează restaurare | Obligatoriu înainte de producție stabilă | Operator VPS + audit | 0,5–1 zi |
| RAM, disc, OOM și loguri | Server comun de 1,9 GB | Obligatoriu înainte de automatizare completă | Operator VPS + audit | 0,5 zi |
| Corectarea poziției echipei selectate în stânga | Macheta cere varianta A | După producție / înainte de acceptarea UI | Dezvoltare | 0,5 zi |
| Evidențierea echipei selectate în fișa meciului | Lipsește din UI | După producție / înainte de acceptarea UI | Dezvoltare | 0,5 zi |
| Rând Λ mediu vs goluri reale | Nu există indicator de calibrare vizibil | Obligatoriu înainte de validarea finală | Dezvoltare + analiză | 1 zi |
| Grupe Λ mic/mediu/mare | Praguri inexistente și nevalidate | După producție | Analiză + dezvoltare | 1–2 zile |
| Etichete „în test” pentru fiecare candidat | Nu există diferențiere uniformă | Obligatoriu înainte de afișarea experimentelor | Dezvoltare | 0,5 zi |
| Verificarea rezultatelor reale 2024/2025/2026 | Codul testează sintetic; lipsesc rapoarte live | Obligatoriu înainte de promovarea formulei | Audit statistic | 1–2 zile |
| Compararea candidatului, activului și baseline-ului pe același eșantion real | Necesită latest.json și datele serverului | Obligatoriu înainte de promovarea formulei | Audit statistic | 1 zi |
| Explicarea NULL din season_comparison | Trebuie citit JSON-ul exact de pe VPS | Obligatoriu înainte de promovarea formulei | Audit | 0,5 zi |
| Extinderea/simplificarea endpoint-urilor ASA nealimentate | team/player xG și shots nu sunt sincronizate | După producție | Dezvoltare | 1 zi |
| Afișarea atribuirii ASA în UI | Atribuirea există în API, nu în ecran | După producție | Dezvoltare | 0,5 zi |
| Alertare externă | job_status nu trimite notificări | După producție | Dezvoltare | 1 zi |
| Curățare release-uri/loguri | Nu există retenție echivalentă confirmată | După producție | DevOps | 0,5–1 zi |
| Validare automată sezon nou și echipe noi | Calendarul este configurat prin migrare | După producție | Dezvoltare | 2–3 zile |
| Actualizare API_CONTRACT/ARCHITECTURE/DEPLOYMENT/README | Ore și stări diferite între docs și unități | După producție | Dezvoltare | 0,5–1 zi |
| Italia Serie A | Motor absent | Opțional, după validarea MLS | Dezvoltare | 3–5 zile |
| Italia Serie B | Motor absent | Opțional, după Serie A | Dezvoltare | 3–5 zile |

## 11.1. Ce nu trebuie șters acum

- Nu șterge audit_api.py/audit_data.py înainte de verificarea tuturor utilizărilor CLI și testelor.
- Nu șterge src/lambda_experimental/registry.py: are test separat, dar nu este conectat la runtime-ul API actual.
- Nu șterge backend/platform/audit doar pentru că este aproape gol.
- Nu șterge benchmark-urile și feature candidates: sunt necesare pentru cercetare, dar trebuie marcate experimental.
- Nu șterge timer-ele learning/backup până nu este verificată instalarea și migrarea tuturor serverelor.
- Documentele Ecuador nu sunt motor MLS; pot fi mutate într-o secțiune viitoare, nu șterse automat.

---

# 12. REZUMAT

1. [DOAR COD] MLS este singurul motor de ligă implementat.
2. [DOAR COD] Formula activă este mls-lambda-w20-p8-v1.
3. [TESTAT] Testele formulei verifică W20/P8 și excluderea same-day/future leakage pe date sintetice.
4. [TESTAT] Playwright verifică fluxul mobil la 390×844, dar API-ul și logo-urile sunt mock.
5. [PARȚIAL] Echipa selectată este evidențiată pe pagina echipei, dar nu rămâne mereu în stânga.
6. [NEINSTALAT] Fișa meciului nu evidențiază echipa selectată.
7. [NEINSTALAT] Nu există rând Λ mediu vs goluri reale, grupe mic/mediu/mare sau etichetă uniformă „în test”.
8. [DOAR COD] Elefant este citit cu cartelinho_reader; scripturile setup/update pot modifica ACL prin GRANT.
9. [DOAR COD] ASA este separat de formula activă și are atribuire, dar team/player xG și shots nu sunt sincronizate.
10. [NU ȘTIU] Excluderea completă a Cupei nu este demonstrată.
11. [DOAR COD] Automatizarea există în lanț sync→learning→backup→calibration.
12. [DOAR COD] Sync partial este înregistrat în sync_journal, dar ca success operațional în job_status.
13. [TESTAT] Updater integration CI este SUCCESS în containere cu mock-uri.
14. [TESTAT] Lambda Experimental CI este FAILURE la SHA-ul auditat, cu patru teste incompatibile cu parametrul required.
15. [NU ȘTIU] Nu am acces la VPS; release, migrații, rânduri, servicii, RAM, disc și backup live nu sunt verificate.
16. Primul pas: CI verde, apoi audit read-only live al release-ului, bazei, timerelor și backup-ului, fără modificarea AlohaScan.

---

# ANEXA A — TOATE COMMITURILE CARE ATING lambda-experimental

- 2026-12-06T15:19:46Z | 97ee7171654f3471a181e3ced73e76cd2a5d202e | autor Git: soareluna2025 | Create isolated Lambda Experimental project foundation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:19:49Z | 58162c8764be67d3906c0e44e3077517f6bef802 | autor Git: soareluna2025 | Add Lambda Experimental package | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:19:51Z | 8a39bdc4b1769efd01434023ab93a8be4d998f6b | autor Git: soareluna2025 | Add provenance-aware match registry and validator | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:19:53Z | d5eac671872af494ec52badb724266ccee8f1615 | autor Git: soareluna2025 | Add registry validation unit tests | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:20:09Z | 3d0e62b420565b52b5d741b2cf3559a9be2e9067 | autor Git: soareluna2025 | Ignore local Python cache and secrets in Lambda project | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:38:34Z | f3b3301eda460d71846e57d2e2aea3b5877f8b73 | autor Git: soareluna2025 | chore(lambda): migrate isolated MLS recovery implementation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:38:37Z | 88ae77c2f17931343c0fad998ad5e8496306090f | autor Git: soareluna2025 | chore(lambda): migrate isolated MLS recovery implementation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:38:40Z | 197bfb0720000f2186f3f7372c387866896fe6b4 | autor Git: soareluna2025 | chore(lambda): migrate isolated MLS recovery implementation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:38:42Z | 930e5f72ce48493d81b86e2e1a141d291ec9aadc | autor Git: soareluna2025 | chore(lambda): migrate isolated MLS recovery implementation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:38:45Z | 67c0ba6cacef3a029865bf12b05089b43cf5f245 | autor Git: soareluna2025 | chore(lambda): migrate isolated MLS recovery implementation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:38:53Z | 8072120a1b4ad226239ed0b4d27ddf261e9c42e9 | autor Git: soareluna2025 | chore(lambda): define backend package boundaries | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:38:55Z | fc8eaad7b87658f0ec223e8f8b8abcef849b1460 | autor Git: soareluna2025 | chore(lambda): define backend package boundaries | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:38:58Z | c6e4802d4941a75c83e0d42f0cf853968c56eccb | autor Git: soareluna2025 | chore(lambda): define backend package boundaries | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:39:00Z | 6f690a112309ca90a4d4739b49734ba3f06b95db | autor Git: soareluna2025 | chore(lambda): define backend package boundaries | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:39:11Z | 5c3ef7c129e4ea9c44e1ee2b75829349dfa003f9 | autor Git: soareluna2025 | docs(lambda): document isolated MLS recovery pipeline and tests | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:39:43Z | f5eb616edc2d3aa30314d030ab66a52c791a6ac8 | autor Git: soareluna2025 | feat(lambda): align MLS recovery output with canonical registry contract | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:40:04Z | 0162584330c3bc60ebe81b2254da58fb23c6cc1f | autor Git: soareluna2025 | fix(lambda): retain honest collection timestamp for DB reference fields | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:40:15Z | 195d28783e6c1284ca1ac5c69ab73228d490fef5 | autor Git: soareluna2025 | feat(lambda): timestamp read-only PostgreSQL target snapshot | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:40:27Z | 99807c2144b0b6d3ca8e3e244ed78b74437f9749 | autor Git: soareluna2025 | test(lambda): verify MLS output against shared canonical registry | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:40:46Z | 959288529baaad45e56f99160547de2fe3e25abd | autor Git: soareluna2025 | docs(lambda): document combined canonical registry test command | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:40:53Z | 4d5f20f8854806b08e644354134716ba424f33bf | autor Git: soareluna2025 | docs(lambda): document canonical registry output contract | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:41:42Z | 4e208230442345825a763042071014c30dc1f0a3 | autor Git: soareluna2025 | docs(lambda): preserve league architecture and dashboard contracts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:41:45Z | 266a14d2b071d7ae4b709c6fd037d317c49cfaa5 | autor Git: soareluna2025 | docs(lambda): preserve league architecture and dashboard contracts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:41:48Z | a5c8c0a5143676c525d54e2af6ddc37a8b884389 | autor Git: soareluna2025 | docs(lambda): preserve league architecture and dashboard contracts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:41:51Z | efa62814d7cfb5e4efafe51b5f70bba47dbdba1c | autor Git: soareluna2025 | docs(lambda): preserve league architecture and dashboard contracts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:41:54Z | 1e4b5690b474950fee6a46665ff0979cbd526f3a | autor Git: soareluna2025 | docs(lambda): preserve league architecture and dashboard contracts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:41:56Z | e8ab5d2ecb020b18360611b599c458decb1e5b55 | autor Git: soareluna2025 | docs(lambda): preserve league architecture and dashboard contracts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:49:04Z | 841e5a75ca45a8cbb7d699ce4c923c308ca57c6f | autor Git: soareluna2025 | feat(lambda): add API route package | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:49:07Z | ec999a40e1642bd8ae4ecceeacfdb5f1360f4b7a | autor Git: soareluna2025 | feat(lambda): add read-only MLS audit API routes | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:49:09Z | 207c41f296267bd9f63d901c5f850ec5f6e00adf | autor Git: soareluna2025 | test(lambda): cover read-only MLS PostgreSQL audit | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:49:29Z | dfdd12627603710b360189f769fb83bfd1baed4e | autor Git: soareluna2025 | docs(lambda): document isolated MLS audit API and test coverage | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:55:34Z | e1097ee946612dde69c50c71c4a2280ddda47e79 | autor Git: soareluna2025 | feat(lambda): add versioned FastAPI platform entrypoint | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:55:43Z | 748df1b44a4f7e38ff507a5eaef230489f4d7c2e | autor Git: soareluna2025 | test(lambda): cover versioned API foundation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:55:48Z | 005d66929e3be028a78783fe3ad3b3419b85aaf1 | autor Git: soareluna2025 | build(lambda): declare isolated backend runtime dependencies | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:55:50Z | 233b265e8b387e13f165735eebcd4341530ed1b8 | autor Git: soareluna2025 | build(lambda): add reproducible development dependencies | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:56:13Z | ecd7dea24538029ce2cfbbb918f4eb4c4296d0a4 | autor Git: soareluna2025 | docs(lambda): document API entrypoint and isolated run instructions | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:56:32Z | 92255e3b1326e7acfd1ffa14f46cfb0d075d8913 | autor Git: soareluna2025 | docs(lambda): record initial versioned API implementation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:56:34Z | 7cb672a511420e1460b097895ecca60abd123206 | autor Git: soareluna2025 | docs(lambda): distinguish implemented API routes from planned endpoints | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:58:37Z | c78c55598c11591e7007b8e62fcb146864f53dc5 | autor Git: soareluna2025 | fix(lambda): make Ecuador LigaPro the first registered engine | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:58:39Z | ec0742782b9d96cfcf48bce6f2282892dd6d3a41 | autor Git: soareluna2025 | fix(lambda): make Ecuador LigaPro the first registered engine | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:59:05Z | 1df02d0c8318475a205d369081ec3fb06cd21341 | autor Git: soareluna2025 | docs(lambda): restore Ecuador-first engine roadmap | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:59:08Z | 29047884a4946548e2a0ef9eccd3bda24c104d2e | autor Git: soareluna2025 | docs(lambda): restore Ecuador-first engine roadmap | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:59:11Z | 9ae5b65f2ec9c80ecaa0da852b2f7cc09b4bcc00 | autor Git: soareluna2025 | docs(lambda): restore Ecuador-first engine roadmap | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:59:14Z | f21319908a18b60c3143118863c8a9d84790ee0e | autor Git: soareluna2025 | docs(lambda): restore Ecuador-first engine roadmap | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:59:17Z | fe7d2d81c229665204f2604b0c9d9911f0a2c9c4 | autor Git: soareluna2025 | docs(lambda): restore Ecuador-first engine roadmap | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:59:39Z | fa3532351b46fdfc7b39d49f5d7dc9f65dd20ada | autor Git: soareluna2025 | test(lambda): target Ecuador LigaPro API routes | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T15:59:42Z | d018323010c83e28414b399a6696a28289e41260 | autor Git: soareluna2025 | docs(lambda): align API contract with Ecuador LigaPro engine | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:00:05Z | 3703e77a018e457f7337e866ff2125b1bf86e1ef | autor Git: soareluna2025 | docs(lambda): restore Ecuador-first architecture and roadmap | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:00:08Z | 85a3d7073643c05481535163542d6f1058308065 | autor Git: soareluna2025 | docs(lambda): restore Ecuador-first architecture and roadmap | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:00:33Z | cded39acdd28d16b7eff5bde3d046c15bb4b499a | autor Git: soareluna2025 | docs(lambda): correct first engine to Ecuador LigaPro | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:00:36Z | ba90d17ac578dea202f8053dcacd508aa3c44c02 | autor Git: soareluna2025 | docs(lambda): correct first engine to Ecuador LigaPro | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:00:39Z | e625e46b58deaa0909202c57c2c6647b8fc20854 | autor Git: soareluna2025 | docs(lambda): remove MLS routes from Ecuador API contract | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:01:03Z | 2c0c61e23fbcd2fcabb2e9f5a8e20b526fd19faf | autor Git: soareluna2025 | docs(lambda): isolate MLS research from Ecuador serving path | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:01:06Z | 2a1567ad956333f87ea6a587b0928fde1bc32583 | autor Git: soareluna2025 | docs(lambda): isolate MLS research from Ecuador serving path | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:01:44Z | 441573b9c4bf3e019eed83bdf4544530ed3e1d63 | autor Git: soareluna2025 | docs(lambda): finalize Ecuador-specific API decisions | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:04:56Z | 645b81bb49eb31da968bc51a0f82218c6abfab8c | autor Git: soareluna2025 | Add verified read-only PostgreSQL adapter | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:05:00Z | 1f1bc7b715dc573cf9883a97de076a05e0cfb8de | autor Git: soareluna2025 | Add verified read-only PostgreSQL adapter | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:05:03Z | 9265c1907c17f56e5ad90ce53d2a80afebd84ac4 | autor Git: soareluna2025 | Add verified read-only PostgreSQL adapter | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:06:01Z | 8d1a6adc9d7a3474c4070e2bd618c956556c2619 | autor Git: soareluna2025 | Avoid psycopg2 extension type import in read-only adapter | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:07:01Z | 1a8cdc64052c17ac89581785edcf5bf6a8c75f74 | autor Git: soareluna2025 | Fix read-only adapter tests with missing psycopg2 connect stub | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:16:27Z | 69fe6657391d22a3e915446b257fd5c26e32d436 | autor Git: soareluna2025 | Select MLS as first engine | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:16:29Z | 88c1cdbed3d628419c00ac0f04aff85324397a29 | autor Git: soareluna2025 | Test MLS-first engine registry | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:16:32Z | 733a045521e161c56fe59525405507e521a5c66a | autor Git: soareluna2025 | Align project plan to MLS-first sequence | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:16:35Z | 6995f895686a8432aa102e0abde137cee43a61d8 | autor Git: soareluna2025 | Align API contract to MLS-first engine | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:17:11Z | 482cf4deac840344c4777f98b9014ae9377802b0 | autor Git: soareluna2025 | Set MLS-first architecture and freeze shared foundation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:17:14Z | fce3cd9dd1a27a9a6501022b4980af190db930be | autor Git: soareluna2025 | Align architecture overview to MLS-first plan | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:17:17Z | 7aa79444e79b1c8720c42330ba6d75118d485700 | autor Git: soareluna2025 | Promote MLS dashboard mapping to first engine | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:18:04Z | b3ec494a1dd74c84a4d5cdfbfb59ad845443be41 | autor Git: soareluna2025 | Create independent MLS engine package | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:18:07Z | 544d76ac789ebba7d897703f1d157b9d693f48d1 | autor Git: soareluna2025 | Add read-only MLS registry quality audit | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:18:09Z | 13e6c7a8d1ff05e9aed256d5fbb9bcbb7cba5976 | autor Git: soareluna2025 | Test MLS evidence quality audit | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:18:25Z | d4d8586242b3e12e3616175b48af682c8a753136 | autor Git: soareluna2025 | Tighten MLS score and xG validation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:18:31Z | 617da5e426d7f062e2e1b38f9bd614d18af442a0 | autor Git: soareluna2025 | Cover invalid MLS score and xG evidence | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:18:39Z | b2672c51accf131fc1d198de9aa4d9c329ddba2f | autor Git: soareluna2025 | Correct MLS audit fixtures to include source xG values | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:19:07Z | 6e77b0569728d30e073087405e36fb5dc19d952b | autor Git: soareluna2025 | Validate required MLS match identity values | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:19:12Z | cc1be428a0ce9f5f9905d88897e8400bfeffdb21 | autor Git: soareluna2025 | Test incomplete MLS match identity validation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:22:15Z | b67c3bb48c3104ea0d1b15fd8f05a88d868bd942 | autor Git: soareluna2025 | Separate MLS data integrity from model readiness | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:22:28Z | 2ea3f7987028975de621fe4995a8a415047d6d1c | autor Git: soareluna2025 | Test MLS score eligibility and data-quality gates | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:23:01Z | 289a54ee0fec228d69c000489ba8e91953087d7c | autor Git: soareluna2025 | Require verified internal PostgreSQL MLS league ID | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:23:05Z | 19ae73d668e4da371a05eccd5edff398f78ad637 | autor Git: soareluna2025 | Remove assumed provider ID from MLS PostgreSQL audit | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:23:13Z | 1235ed94392c203b5e711354cb6ad095d36833ea | autor Git: soareluna2025 | Update MLS DB audit tests for explicit internal league ID | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:23:28Z | b75bd8dbe007ea93fe39edb14fe6641a0dc1674a | autor Git: soareluna2025 | Remove unsafe default MLS audit configuration | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:23:31Z | c9b9389503a6f0bb3532e774a0fda7cabb3e92d7 | autor Git: soareluna2025 | Validate MLS DB league ID before opening connection | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:23:58Z | c6239d09f8b04126c8ea49fb6e02d7f42f9be0ec | autor Git: soareluna2025 | Archive Ecuador mapping as unselected legacy design | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:28:53Z | b903a8c36964571a584d73ab9e135739eca5413e | autor Git: soareluna2025 | Audit complete MLS history from 2018 | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:28:56Z | 9bcb55d38f7df00052acf27d0bb5de5aa18cbea0 | autor Git: soareluna2025 | Expand MLS audit route to full history | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:28:59Z | 4514cd8eac62784418e28d54a68823013af1eaae | autor Git: soareluna2025 | Test full-history MLS audit default | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:33:35Z | 63e7d4427728db4b70e0391b4759b6be8344cc5a | autor Git: soareluna2025 | Fix MLS ASA xG field mapping and cross-checks | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:34:02Z | 0856fc67107773e683086f97c9e734f72367c240 | autor Git: soareluna2025 | Test ASA xG field schema and cross-source consistency | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:34:14Z | c57453b12c8329106db77390d4fe997097457033 | autor Git: soareluna2025 | Correct ASA xG orientation and review accounting | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:37:03Z | adf01814178a4d45b0b930be8be36c3a94e386a7 | autor Git: soareluna2025 | Fetch all paginated MLS official match records | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:37:17Z | 354539ce13f4e3332d1f0530eb312fcbcc002a42 | autor Git: soareluna2025 | Test MLS official pagination and team aliases | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:38:35Z | 2e2f37cb7cecdca1870a0a87cc327502f3fab3cc | autor Git: soareluna2025 | Use documented MLS date filters for complete official collection | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:38:42Z | 477c3b67b5888fb91017a8334f17d412b5651aef | autor Git: soareluna2025 | Test complete MLS date-window collection | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:44:53Z | efe8ac191cd851f4ced62db137df6f84f52f0ec7 | autor Git: soareluna2025 | Report quarantined MLS xG score conflicts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:44:55Z | 0487d829bc3c12d36b08b613e0fd51fa038466fe | autor Git: soareluna2025 | Test explicit MLS xG quarantine warnings | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:46:00Z | 9468937243d5ec66b30fa63c56908288b0ee3e59 | autor Git: soareluna2025 | Add offline diagnostics for MLS official match gaps | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:56:55Z | 8062355a5a26e1eafa25ac364929d06f855fc856 | autor Git: soareluna2025 | Clarify MLS Lambda learning scope; remove prediction product requirements | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:57:19Z | ed18a7dae480cf26bc2cf478061931be1a41dd53 | autor Git: soareluna2025 | Refocus platform architecture on isolated Lambda learning engines | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:57:32Z | e57c376d5a0364b1616cd297cf29ec542258386f | autor Git: soareluna2025 | Clarify Lambda learning platform purpose in project README | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:57:44Z | 703e254f46419ceab2b9b2b4a33f6439ac31f696 | autor Git: soareluna2025 | Define API engine as Lambda learning, not prediction | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T16:57:53Z | ea484eaadbd8d051f97261be7d19af6d9c44b2e4 | autor Git: soareluna2025 | Test Lambda learning API scope and honest engine state | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:01:03Z | bccc4853f3607b1b1a2efa56b45af0e4c204df84 | autor Git: soareluna2025 | Define API contract for Lambda calculation and learning | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:01:28Z | 57941d4e74a3662b97ead20b206fdaee4a392682 | autor Git: soareluna2025 | Remove prediction architecture; define independent Lambda learning engines | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:05:17Z | 3fea702e636c9268a4da0a76e278958386336a22 | autor Git: soareluna2025 | Add chronological MLS Lambda calculation engine | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:05:43Z | fadc083ed0a1e100fffd123e6ae274fe6e1fac09 | autor Git: soareluna2025 | Prevent future-data leakage in MLS Lambda baseline | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:05:57Z | f4845e994443a490f4bc34914226d19c546642e8 | autor Git: soareluna2025 | Add tests for chronological MLS Lambda engine | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:06:27Z | 33572b59938b811e49cec0c8da7f51b090f1c3e5 | autor Git: soareluna2025 | Add read-only MLS Lambda calculation and learning API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:06:45Z | b231378dd69eb8528070e34a09da2a48636651a6 | autor Git: soareluna2025 | Wire MLS Lambda API and dashboard static frontend | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:07:52Z | 16a16de6b6ee6326df420613257627c53e26867f | autor Git: soareluna2025 | Create live MLS Lambda research dashboard | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:08:06Z | 821ff91212c2d8fbe8ddfd03413aa1b893544343 | autor Git: soareluna2025 | Update API tests for operational MLS dashboard | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:08:28Z | 324bc8aa7d073e6da9a349aef9303d733598bedd | autor Git: soareluna2025 | Add daily MLS Lambda learning job entrypoint | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:09:16Z | 7fd64fec470197693351846299799ba6718f04c7 | autor Git: soareluna2025 | Document implemented MLS Lambda engine and dashboard | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:09:45Z | 0dbea0685fbc7f1d1668f164b541f34c6a1da10e | autor Git: soareluna2025 | Handle short MLS histories without baseline errors | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:09:54Z | 5b61a46f40eddd9e52b09160ad21a85a0a6b1eda | autor Git: soareluna2025 | Cover insufficient MLS baseline history | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:10:15Z | 47a61d61e1edf29cf7417cf3825c4fb6feee1a4b | autor Git: soareluna2025 | Archive each MLS Lambda learning run | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:10:27Z | 3c6e5c0ec8a91d50f423e34b0403fe12a3282b76 | autor Git: soareluna2025 | Expose archived daily MLS learning runs | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:10:39Z | e87bfdf17ee528b99900d4b900239c74d12c7476 | autor Git: soareluna2025 | Show persisted MLS Lambda learning history in dashboard | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:10:50Z | 3b1e84f952388360f8718e8775ade817f2062762 | autor Git: soareluna2025 | Report actual API and latest MLS learning run status | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:10:58Z | 35e737f3851eefec838e200c4234fc649d120038 | autor Git: soareluna2025 | Update engine status assertions for running API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:11:22Z | 47a56a545402654d77198492568656ca1d6d7cb4 | autor Git: soareluna2025 | Document MLS Lambda v0.1 formula and chronological learning | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:11:46Z | 0015e666543bfee964ea099cc6569597c8721f1d | autor Git: soareluna2025 | Tidy MLS Lambda engine typing and imports | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:12:01Z | 16b2ad37d3756acd96a8b1909dadfc6ff1cd5dd8 | autor Git: soareluna2025 | Make engine status test independent of persisted run state | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:20:11Z | f110618669be2eedc5e698992666295386b8fd8a | autor Git: soareluna2025 | Fix Lambda total rounding consistency | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:32:30Z | 7d3a604f9566a387108d3f1fc3ca364b17eb1851 | autor Git: soareluna2025 | Prevent same-day result leakage in MLS Lambda history | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:32:39Z | 113620f05df144d0009d1a35a7cf89ac2333410c | autor Git: soareluna2025 | Test same-day chronology isolation for MLS Lambda | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:32:56Z | a3d2cfce4bffcb4901c2af141a0cb1770e4343dc | autor Git: soareluna2025 | Keep MLS database league scope consistent with configuration | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:33:03Z | abd5df21c8654e8f65b1b5b6023cb54604790507 | autor Git: soareluna2025 | Align scheduled MLS learning scope with configured database league | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:34:51Z | d38fb36ad34c23c1047502a94aae437e6c6dd041 | autor Git: soareluna2025 | Add isolated MLS daily learning service | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:34:54Z | 34ac171c6bc2006b0d14d5b2d1952ff84680e3bb | autor Git: soareluna2025 | Schedule daily isolated MLS Lambda learning | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:35:07Z | 8b72fbba7cf3ef71066b6a190f07280f0ee66131 | autor Git: soareluna2025 | Harden daily MLS service writable data path | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:35:27Z | cbdd9bee11d7cab586eee51d82341b5a7937fc9a | autor Git: soareluna2025 | Document same-day leakage guard and MLS systemd schedule | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:35:32Z | d7cf0c89040de55b4772085dff78458e60bb33a5 | autor Git: soareluna2025 | Refresh MLS Lambda dashboard data automatically | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:37:18Z | 17c28a7e4d40efaeb5531825feddad490d9c95a3 | autor Git: soareluna2025 | Restore and improve MLS candidate selection with chronological holdout | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:37:33Z | 2beaa06468205b4f4e93435d2466be769949b2a5 | autor Git: soareluna2025 | Run the MLS candidate selected by chronological holdout | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:37:41Z | 2b5bba3a3f143159422d76cee013dc065e3925f3 | autor Git: soareluna2025 | Apply automatically selected MLS Lambda candidate in daily learning | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:37:52Z | 2e53e91dd478e56ceac4eb8e8b68e6ce59a53a0c | autor Git: soareluna2025 | Test automatic MLS candidate selection on chronological holdout | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:38:17Z | 80315b1712214dc85d40eb211a58f4fd14859d12 | autor Git: soareluna2025 | Document chronological holdout selection for MLS Lambda | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:38:19Z | 8a57d80019155bdf12bc8ddeb51501781ffdd62a | autor Git: soareluna2025 | Document holdout-driven MLS daily candidate selection | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:38:45Z | 29693a406f64f7c53f89ada05570113b5b80849a | autor Git: soareluna2025 | Test safe MLS candidate fallback for short holdout history | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:39:40Z | c4d569ba3b9fc1a88216b2cb8a6ae963f2d657a0 | autor Git: soareluna2025 | Make API status test resilient to persisted MLS learning reports | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:44:13Z | e43506c3945eea3d29ba4f768a5b79358b3e33b9 | autor Git: soareluna2025 | Report truthful MLS engine availability and timer state | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:44:15Z | 136ba8dd35fd41561a2361a2f4ef573b3815644a | autor Git: soareluna2025 | Test truthful MLS automation and availability status | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:44:18Z | 58adbeaf95dd7d2abc09dd3b9667f0afbbc54b98 | autor Git: soareluna2025 | Clarify holdout candidate selection in MLS dashboard | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:44:37Z | e1a1ccb10efb7e41597914de2f392b30867fd141 | autor Git: soareluna2025 | Escape database-derived labels in MLS dashboard | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:48:52Z | c1b406b81209707ea883204818ee87ed8349b537 | autor Git: soareluna2025 | Keep holdout metrics separate from in-sample diagnostics | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:48:59Z | c39b708e6acd9ecc9cfa544ea0315275babfc2e3 | autor Git: soareluna2025 | Clarify dashboard validation metric and escape history labels | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T17:49:13Z | 9805b1a0d7d109d0a7720cfdf913b7315a47f0b2 | autor Git: soareluna2025 | Test that in-sample diagnostics are not exposed as holdout MAE | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T18:38:26Z | 528149f0ac843d53596dca8278aaa2abe58b16cf | autor Git: soareluna2025 | Fix MLS data path and daily job environment | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T18:38:29Z | 18e751ca95aab0a227ecfe9986b106af0e90ad5d | autor Git: soareluna2025 | Fix MLS data path and daily job environment | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T18:38:31Z | ad23808756c107ab52d727d4c160720510b20005 | autor Git: soareluna2025 | Fix MLS data path and daily job environment | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T18:38:46Z | a9c0d41a10c8f1cefbbeaae00c5de8f0ef4c8c32 | autor Git: soareluna2025 | Test configurable MLS Lambda data directory | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T18:39:59Z | c7602201f801f4ed03d0ecd299c4717ee6ec1525 | autor Git: soareluna2025 | Compact archived MLS learning runs | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T18:40:11Z | 422d8659684982b66a452730852d0912a10f2a61 | autor Git: soareluna2025 | Test compact MLS run history archives | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T18:44:17Z | 75f524362152c1496a7e46cdecbec2b15f3520e6 | autor Git: soareluna2025 | Harden and refresh MLS dashboard history rendering | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T18:51:26Z | a69f82b1c73c0e6da41bb4450bb109daabea0ed7 | autor Git: soareluna2025 | Fix MLS dashboard run button JavaScript syntax | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T19:11:07Z | 9ae8c712e211a9d0ae89f4f177d0ed26b30b4198 | autor Git: soareluna2025 | Add live WebSocket updates for MLS dashboard | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T19:11:14Z | 72387ebc9c50d35dc0e4d41a9a78cc7c7fa89069 | autor Git: soareluna2025 | Connect MLS dashboard to live WebSocket updates | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T19:11:25Z | 80a2690c2c55e3e00a803ddc89919f082a6896c3 | autor Git: soareluna2025 | Test live MLS dashboard WebSocket updates | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:21:35Z | 1def19c17eaa2260ee43e5a09fbc69174d8cb9bd | autor Git: soareluna2025 | Add read-only MLS screen API placeholders | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:21:44Z | 14eed0274bdad637ddbc1d395940f31070796f4b | autor Git: soareluna2025 | Expose only the new MLS screen API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:12Z | 679223f85404044093423708e0af0dbe76e94fed | autor Git: soareluna2025 | Build mobile-first Lambda MLS screens | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:20Z | 5f513e84ca395d7821730e13f9844af01c38634f | autor Git: soareluna2025 | Fix conference screen rendering | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:26Z | adaee2bbd6ad31058576b3296167b84e4fae62a7 | autor Git: soareluna2025 | Remove prohibited official MLS source flow | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:28Z | b56ecfa4c16353536cdc5c3945fc904bf8e2ad3a | autor Git: soareluna2025 | Remove prohibited official MLS source flow | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:31Z | aaa98b401b63ad267e20753594acf5d48f64a4e2 | autor Git: soareluna2025 | Remove prohibited official MLS source flow | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:33Z | 19ee75b70bb440234c291ca871a02d706e7f6200 | autor Git: soareluna2025 | Remove prohibited official MLS source flow | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:36Z | f67159b1a78d9f9a5418c176360765db15f2fa77 | autor Git: soareluna2025 | Remove prohibited official MLS source flow | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:38Z | c41301f051956704c128701d0c8c83a63cf1a521 | autor Git: soareluna2025 | Remove prohibited official MLS source flow | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:40Z | 0981c5da2ff662fdcb7dcf617df52eb706214cc6 | autor Git: soareluna2025 | Remove prohibited official MLS source flow | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:22:55Z | 8c955bb7c524776d0a30772d22ed4d21b29bea67 | autor Git: soareluna2025 | Update tests for MLS presentation API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:23:10Z | 3b99e931bb92e5447a3377d0c2c36d66cd24e0d4 | autor Git: soareluna2025 | Document MLS screen-first read-only scope | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:23:31Z | e2230817ac0699f17034109e89887781b2bcc1a6 | autor Git: soareluna2025 | Preserve team detail navigation origin | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:23:39Z | 86389424329335fb8a4fb59e659692585e05f6f9 | autor Git: soareluna2025 | Remove tests for retired MLS official-source registry | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:24:06Z | c11bcbb3a66ed1ba279c00f5a70821951048eab7 | autor Git: soareluna2025 | Align MLS documentation with current data restrictions | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:24:09Z | 890cfa328f83dd54944250a90e66a5434ccbdd64 | autor Git: soareluna2025 | Align MLS documentation with current data restrictions | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:25:01Z | 57f2a6ecb2f4ff55b350f36cc87a6c0e03ad2ab3 | autor Git: soareluna2025 | Pin database access to dedicated reader passfile | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:25:22Z | 43cfa1ced83e7e08a67579acd5a9123778464e3b | autor Git: soareluna2025 | Remove legacy learning dashboard websocket test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:31:51Z | ad0831b6f2d4ba8e054629b2ecf61929b61ef6f6 | autor Git: soareluna2025 | Refactor MLS screens into league package with fixed read-only DB access | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:31:54Z | 0dbc8af715ebc9170d62185870d1f7af6f0d2203 | autor Git: soareluna2025 | Refactor MLS screens into league package with fixed read-only DB access | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:31:57Z | b5b79aa7e8bad4fa1bfbc0f348397044d8ec81db | autor Git: soareluna2025 | Refactor MLS screens into league package with fixed read-only DB access | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:31:59Z | 1783ed34bf343b9b6fa127e53aea1dd72d7ad243 | autor Git: soareluna2025 | Refactor MLS screens into league package with fixed read-only DB access | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:32:01Z | 82b3c534a49e29fa8592745c2c8b4454a6fe2e39 | autor Git: soareluna2025 | Refactor MLS screens into league package with fixed read-only DB access | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:32:04Z | 88c0e11a1381db8afe1305cc386bdc80b8dc0b0e | autor Git: soareluna2025 | Route MLS screens through competition package | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:32:06Z | 4692058b7b3fb143af3280711fc937c95e230b7e | autor Git: soareluna2025 | Remove old MLS screen route after package move | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:32:30Z | d78b9d96fa8fdf46419a1d421f20987b6f93b064 | autor Git: soareluna2025 | Add home back navigation and complete team match presentation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:33:40Z | 3ee1c61a12a7d677d1260e6ff64013b40db5989a | autor Git: soareluna2025 | Restore Lambda learning decisions and align MLS source and package boundaries | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:33:43Z | 2d0613e9a053f1c25cfbce3c2b2162fa0eaad13f | autor Git: soareluna2025 | Restore Lambda learning decisions and align MLS source and package boundaries | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:33:45Z | c976f9894d9978d85af61c25f0dafca450feaedc | autor Git: soareluna2025 | Restore Lambda learning decisions and align MLS source and package boundaries | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:00Z | 238a4e6bbb75e9d7fcb8dbd4d2bd06af2e38f554 | autor Git: soareluna2025 | Move MLS Lambda engine into league package | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:02Z | d72c3b34f7528c5e9d5771d8fa7c9dad12acab94 | autor Git: soareluna2025 | Update MLS engine test imports after package move | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:05Z | 064e38eb9af3442c11474343f04cc85ccf87a35f | autor Git: soareluna2025 | Move MLS audit data logic into league package | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:09Z | 47d6412cf459d9cd5afa3fb88dc994a6f115f68b | autor Git: soareluna2025 | Move MLS learning API into league package | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:11Z | b446ad48ef2738fdb08305fab9d99f2352fe8ed3 | autor Git: soareluna2025 | Move MLS audit API into league package | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:14Z | 57fa8cd4f04970e744f3455c1a2c578f75f69894 | autor Git: soareluna2025 | Move MLS learning job into league package | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:31Z | 2b93e7579464fbb05573459de87463e8d73c8dee | autor Git: soareluna2025 | Update MLS audit test path after package move | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:34Z | 30258f91b26c2b966e97f805dc558500f2a87537 | autor Git: soareluna2025 | Update MLS learning service module path | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:37Z | ed10ddad3fa93e1f8cabedea233fff22490592b8 | autor Git: soareluna2025 | Remove legacy MLS module after move to backend/leagues/mls | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:39Z | 2a5e0a2b70bf60d2a6049b3909ac47db462c313c | autor Git: soareluna2025 | Remove legacy MLS module after move to backend/leagues/mls | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:41Z | 54c02e21f2e11d9586bfedf1bf2c9d298c7653c5 | autor Git: soareluna2025 | Remove legacy MLS module after move to backend/leagues/mls | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:45Z | 2ca37a1444353dfb410bab6a6d4dd4f6bc5f15cd | autor Git: soareluna2025 | Remove legacy MLS module after move to backend/leagues/mls | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:34:47Z | 330fdd1bf0c8a1ec2be7af48c4c4767612f8dc03 | autor Git: soareluna2025 | Remove legacy MLS module after move to backend/leagues/mls | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:35:14Z | 542afe0a1a7b0941b3312900f9b584ad80a6f0b9 | autor Git: soareluna2025 | Cover screen navigation, team match details and API schema privacy | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:35:34Z | e1643d3346331ce9c557a7bb1f9d204c47a81369 | autor Git: soareluna2025 | Remove environment DSN support and centralize fixed reader identity | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:35:36Z | 7d1f7ab20c54c4be803c084a50e5da853cc3c886 | autor Git: soareluna2025 | Test fixed read-only reader and reject custom DSNs | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:36:34Z | 16c4431db8c74b5f938028d6e66628d12da4a9c6 | autor Git: soareluna2025 | Fix home back button JavaScript handler | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:36:52Z | 0c6fae3f9be3c854c1789af89c946d88c2a0c381 | autor Git: soareluna2025 | Document MLS package and browser data boundary | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:37:32Z | 18af247e2b9237afa0b9388a3aff2b84c0b22e2a | autor Git: soareluna2025 | Normalize missing team and opponent labels to placeholders | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:38:39Z | 4eeddaf0a5957c02ed12cbea40d30711d14df682 | autor Git: soareluna2025 | Remove obsolete MLS engine package after move | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:42:35Z | 235f19322529c28cc0017de678e816d8f7e1134b | autor Git: soareluna2025 | Restore MLS Cup screen loader | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:42:37Z | 82d5bf58820c3aaffa6cc7927d695e1e754b78a6 | autor Git: soareluna2025 | Add Playwright for real browser interaction tests | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:43:01Z | b04c9d9c1d605c7db8ba126290c302bc3a35a8ef | autor Git: soareluna2025 | Add real Chromium navigation test for all dashboard buttons | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:43:18Z | 764c30a7e0d16e4d262786cdcc3d7ee75e4d3d4e | autor Git: soareluna2025 | Wait for asynchronous browser navigation assertions | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:43:34Z | a96a80774d623a4bb57f03263e5050b2bc3a6ba6 | autor Git: soareluna2025 | Mark MLS standings schema mapping as unverified pending Termius check | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:50:16Z | 711bc8b8ddc0ee6349d0109348a37aca58334142 | autor Git: soareluna2025 | Implement real read-only MLS standings and team match queries | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:50:22Z | aa8c97c735d40c5a60c151c80a9f7e6775f6eb83 | autor Git: soareluna2025 | Remove MLS Cup entirely and refine MLS mobile screens | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:50:58Z | 61706d0b76efbc955a1765a98daa56d435498568 | autor Git: soareluna2025 | Test MLS West/East standings and remove Cup endpoint contract | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:51:00Z | f8efbd429e20af18abdacc826d18d96a27612c95 | autor Git: soareluna2025 | Test real browser navigation for MLS West and East only | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:52:04Z | 0e05bd84c1b716636a40548ebff13ed89db6081a | autor Git: soareluna2025 | Document MLS screens stage as West and East only | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:52:07Z | 6bb61d42ebc91c35b6337fd1dec5efcbc530e31f | autor Git: soareluna2025 | Update MLS screen mapping to West and East only | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:52:10Z | ad0e2eccb5830224ab5e19c9a5713ea5f9e7b0ea | autor Git: soareluna2025 | Assert team total placeholder remains on team screen | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:52:45Z | 75d000db6a87bcf4330ea5844b72e40287f707c4 | autor Git: soareluna2025 | Remove obsolete MLS Cup-specific tests | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:52:47Z | 5b1962cee9f3a81bb3f3b6e45b217f222e2e1329 | autor Git: soareluna2025 | Use Lambda symbol on team detail screen | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-06T21:53:19Z | f7d58a429b5adce4f9365f7021e403734e717713 | autor Git: soareluna2025 | Exercise every West and East team card in Chromium | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T01:56:36Z | 9514f443e3c24f617f1cc465adbb6c9331c33d9e | autor Git: claude | Add Lambda MLS UI mockup as design reference | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:14:43Z | 9595df9fbd6aafe59f3a205679ba5f7709cc63cd | autor Git: soareluna2025 | Implement real MLS screens, fixtures and fixed Lambda engine | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:17:00Z | 907dc9bc3c63f61a1a52fe0bf57ea7f1bca16c60 | autor Git: soareluna2025 | Refresh pre-match snapshots until kickoff | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:17:40Z | 2fc790037e25ef582118c4807df58071ea713691 | autor Git: soareluna2025 | Correct browser navigation and freeze snapshots after kickoff | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:24:43Z | a1dae1e8846f27d0025a79fec12c598876b92b14 | autor Git: soareluna2025 | Add isolated non-root Lambda deployment and rollback | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:28:50Z | 1fac3c280e73f0e51ddaaf7ea53b9218b946adf2 | autor Git: soareluna2025 | Add read-only MLS preflight and isolated systemd deployment | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:29:25Z | f00bd6d7329cbe94747c4da5124c9175210476ac | autor Git: soareluna2025 | Fix deployment archive assertion in CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:31:37Z | 0dc8a44d7cd2d1be5203303d3a864eeae934e14a | autor Git: soareluna2025 | Clean failed preflight staging and preserve safe retry | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:32:27Z | 0a894d3f2e3bf46fd7e27c39207269588dc5ff8f | autor Git: soareluna2025 | Keep active Lambda fixed and make installer safely retryable | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:33:56Z | 9516dc6250d144c4cea323d49f3a620e00548968 | autor Git: soareluna2025 | Limit standings reads to required columns and report MLS total | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:41:29Z | dc15279ab5967c17b3e291015bcd35442bec5e66 | autor Git: soareluna2025 | Preserve existing Lambda learning units during deployment | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:41:32Z | 96743df5f141582a2636a0b5ff9ee9b4fe969b45 | autor Git: soareluna2025 | Restore prior Lambda learning units on rollback | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:41:34Z | 09329b7a7dd06284f9407ccae0d77262c72251a0 | autor Git: soareluna2025 | Test preservation and rollback of existing learning units | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:41:44Z | 9bbb10b262dc1b0aab3e201f93cde3ba31f27768 | autor Git: soareluna2025 | Restore prior learning timer if deployment preparation fails | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:42:02Z | 603b3e2f130940d474245ee11deccbf64a72d45c | autor Git: soareluna2025 | Arm deployment cleanup only after unit backup is complete | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:55:47Z | 73c29757462497dae2ae8665d6709112323edce0 | autor Git: soareluna2025 | Read MLS team logos from canonical teams table | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:56:10Z | a961cdc66c93b13ec9a423b3dda73e2d0cd1a084 | autor Git: soareluna2025 | Update MLS screen tests for teams table logos | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T02:56:17Z | 75cbbab1d67e805ed1a4472cf043b8e9f23c6469 | autor Git: soareluna2025 | Document canonical MLS team logo source | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T03:05:43Z | 784f499bee505ad20045b58c69795bec994b90b6 | autor Git: soareluna2025 | Preflight central DB team logo permissions | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T03:05:45Z | 151eabe1c0fb6b628f18339951ff05099a471ede | autor Git: soareluna2025 | Test central DB team logo access preflight | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T04:26:20Z | a6ecc8ebb8f9e551be32941dbe0d9e36221b2a40 | autor Git: soareluna2025 | Integrate ASA MLS xG source into Lambda | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T04:54:38Z | ba22fff2bbf0afc34ff4b2c1838b22248843f23f | autor Git: soareluna2025 | Fix MLS team page date parsing | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:17:57Z | 511230490f8421e78ed46d74704d519a72fb5013 | autor Git: soareluna2025 | Fix MLS match card values and fixture retrieval | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:18:07Z | b57cdcad5b20d30fb70a70879e37e493538ce6aa | autor Git: soareluna2025 | Normalize short timezone offsets in pre-match snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:18:19Z | 9fb76bf030fb5d575a79163ff875de576fd3a852 | autor Git: soareluna2025 | Remove ASA status card and keep source attribution in footer | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:18:27Z | 7e993d2131b89e8ae8a2577d91975fc105e1a2e3 | autor Git: soareluna2025 | Remove obsolete MLS screen helpers and imports | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:18:32Z | 9afbfa670061347855178a192ef4b45806d229f0 | autor Git: soareluna2025 | Correct short-offset parser pattern | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:18:38Z | 0fea2fb6073fc3adf2c53ad75c5dc41d6334556d | autor Git: soareluna2025 | Add regression tests for team-oriented match cards | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:18:42Z | 68e5c4f58c43268207728c8327e446c8aac81d3e | autor Git: soareluna2025 | Test snapshot parsing for short timezone offsets | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:19:34Z | 15f293ead3d737b853848dc7543943104bcc4472 | autor Git: soareluna2025 | Add real PostgreSQL integration probe for Lambda CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:19:48Z | 1af794814322fdb55cd5020489bc0b5f50bc6391 | autor Git: soareluna2025 | Capture Lambda UI screenshot at iPhone viewport in tests | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:19:53Z | ac8d31f34966a2b9104e2e0b541fb1f257366839 | autor Git: soareluna2025 | Persist iPhone viewport screenshot as CI artifact | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:20:24Z | 6ec51683a869fef2421118b40b1afa689f42d2c9 | autor Git: soareluna2025 | Report snapshot failures separately from fixture permissions | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:20:37Z | 1ac09d9562e456b0e9db0a341be4cc8f39db4212 | autor Git: soareluna2025 | Skip isolated PostgreSQL probe outside CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T12:26:50Z | c0f451664631b2eacc4bcec6dc50d85b5cafc4da | autor Git: soareluna2025 | Align fixture access tests with SQLSTATE classification | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T13:02:07Z | 6cd722827efbea59ec8bbfd8a4db77c9fed3cd25 | autor Git: soareluna2025 | Restore original MLS decisions and append implementation requirements | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T13:02:22Z | 1de34ef580285965b62ac02d38fe987abfc5c230 | autor Git: soareluna2025 | Restore full original MLS decisions and append current implementation requirements | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T13:04:28Z | 3ecf81a0a8d7fd6a53f886f7ad69ab757d5403b0 | autor Git: soareluna2025 | Add repository safety guardrails for MLS sources, DB writes and secrets | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T13:05:59Z | f9799bf191e8d4c7ce42ef42711a2d6eeb169b1e | autor Git: soareluna2025 | Narrow API source guard to direct API endpoints and allow disposable CI credentials | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-07T14:18:30Z | ad7239992473537b23c47a4bc1ffb863c2ea3c79 | autor Git: soareluna2025 | Add isolated Lambda database connection boundary | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T00:15:29Z | adfe72aff26e5375a65c0fcbf4c4eeac0d29b699 | autor Git: soareluna2025 | Complete Lambda Experimental stages 1–6 with verified CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T00:31:45Z | 1fa7b049568e16c1f86ba409d455b89583d77a08 | autor Git: soareluna2025 | Harden isolated PostgreSQL config normalization | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T01:07:18Z | a8e10af7a658b459cefe1a1e21d0c62f16feb7e1 | autor Git: soareluna2025 | Repair isolated Lambda PostgreSQL setup and CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T01:23:38Z | cc58957ed5d2ebca03e9fb0e3aed3d89f9e0583f | autor Git: soareluna2025 | Fix stale Lambda shared_buffers test expectation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T01:30:43Z | f839a757e83113b781ce62893016ec2b2a52a6bb | autor Git: soareluna2025 | Fix MLS source preflight history database selection | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T01:33:50Z | d85b783b65d603c07987227def89c68c4ef03b21 | autor Git: soareluna2025 | Fix psycopg2 MLS server-side cursor metadata | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T01:41:18Z | 1b46f2ed565423164f98e7e1f584131066cfbd3f | autor Git: soareluna2025 | Report partial MLS match_stats coverage accurately | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T01:44:53Z | 4ecb7e757c3dc28f1341df0477130759aa4f9227 | autor Git: soareluna2025 | Expose MLS match_stats xG coverage separately from ASA | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T01:47:43Z | a57b17374dc0b55a24cc3b60f6754946a62713ff | autor Git: soareluna2025 | Fix isolated migration file access during Stage 2 update | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T01:52:59Z | 9f1b83c9c282c2f9d1f70d8a65beba16aa706d73 | autor Git: soareluna2025 | Fix read-only setup for MLS benchmark server cursor | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T01:58:13Z | 66969771af16fa3591ca07d6858740d4bf24269b | autor Git: soareluna2025 | Fix named cursor metadata in MLS feature audit | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:01:40Z | be61f0f2ce0df0f089aaa1d47161b3a0009e5048 | autor Git: soareluna2025 | Fix named cursor metadata in MLS chronological benchmark | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:05:20Z | 190448d5e660e7ce395322b9762608a65b7abea2 | autor Git: soareluna2025 | Correct chronological benchmark validation cutoff | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:10:32Z | d077e4e6aa969b4b36087e62a45ac53f495de868 | autor Git: soareluna2025 | Correct feature benchmark validation cutoff | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:18:07Z | 90c8665e7285c5df04d6a57b3c3df0a473b77b34 | autor Git: soareluna2025 | Add chronological recency sensitivity audit | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:28:21Z | de2d42cdd4efe82e9d481dc35fd65c1b6d3c776b | autor Git: soareluna2025 | Persist safely reconciled ASA xG fixture links | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:34:12Z | 15f507c0027a21f4dc578b39502b8845c39588d2 | autor Git: soareluna2025 | Treat partial MLS coverage as successful sync execution | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:42:36Z | d571e3147d374d938b0ac42a4d27595891e3a3e5 | autor Git: soareluna2025 | Add fixed-weight ASA xG stability audit | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:42:54Z | 93fdd6e05d4461a84ee2e14c58e4889e660f69e3 | autor Git: soareluna2025 | Correct ASA stability pooled metric assertion | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:43:23Z | 642a027e285de733298c8492223cf141d3746a98 | autor Git: soareluna2025 | Fix ASA pooled sensitivity test precision | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:55:04Z | 72c0a8066ba752b34c4c1b8a2d8761319f4f909c | autor Git: soareluna2025 | Update source-backed MLS 2027 calendar rules | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T02:55:43Z | 034693afeff8c1b2214a4e3f7b160e745e44df57 | autor Git: soareluna2025 | Verify live MLS match Lambda totals during deployment | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:03:01Z | f4de0351faa266bf5a5a7ef479a7cae4771a0d5e | autor Git: soareluna2025 | Document actual MLS Lambda behavior and operational boundaries | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:36:53Z | cb6a5542e9ebf29f57f11eb8b9495c8075356492 | autor Git: soareluna2025 | Add scheduled MLS calibration experiment runner | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:36:56Z | b41f2358a40aa702dd09c6b429fb225b3e591fde | autor Git: soareluna2025 | Add scheduled MLS calibration experiment runner | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:36:58Z | fc7a8164fdf1fe2f419da4158fb025caa609305d | autor Git: soareluna2025 | Add scheduled MLS calibration experiment runner | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:37:00Z | f847b915fedeea325aa5970c18d51687690dc0be | autor Git: soareluna2025 | Add scheduled MLS calibration experiment runner | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:37:21Z | dc8dec9647ae206915a40ff33ca27e4508fa056e | autor Git: soareluna2025 | Install weekly MLS calibration timer with rollback support | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:37:32Z | f546d4da6f82d3642b490e9c3821897021f36c88 | autor Git: soareluna2025 | Restore calibration timer during manual Lambda rollback | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:37:57Z | e40b270c7dc6c3f9a7dc5565bc7932f34536239d | autor Git: soareluna2025 | Restore calibration timer state after systemd reload | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:38:00Z | 34ba6808b207fef176af3caa3fafd1f750a16f0b | autor Git: soareluna2025 | Restore calibration timer state after systemd reload | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:38:07Z | f40a6bef76d9cdea4b248afbc2a6ca0e7eff1b2f | autor Git: soareluna2025 | Test weekly MLS calibration scheduling and rollback | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:38:14Z | 89ed0cdfd888fc62fec384b6afdca33a29cd5c1c | autor Git: soareluna2025 | Document weekly MLS calibration experiments | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:58:03Z | 47c9c7b3681783ebc336b735aeafdf821b449e3e | autor Git: soareluna2025 | Use active MLS formula version dynamically in calibration report | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T03:58:05Z | 7b9ebc5807ae21ae82717fff91ab452f99a8e4a4 | autor Git: soareluna2025 | Add tests for MLS calibration report and no-promotion safeguards | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:13:31Z | 96aa5599159b6be1891811e63ce4e5f68eb4a9c8 | autor Git: soareluna2025 | Add immutable MLS snapshot import and job status migration | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:13:50Z | 54031d146e9768758bc38bb18d22bb2d1cf52869 | autor Git: soareluna2025 | Move MLS pre-match snapshots to immutable Lambda database storage | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:14:17Z | 6e7f6bce1b5bc3780039c6c2d52ffe344e188956 | autor Git: soareluna2025 | Move MLS learning writes out of web API into lambda_sync job | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:14:22Z | 91ecdf36dc6faa1c730f0afc10f6fd9fec3dc01e | autor Git: soareluna2025 | Resolve persistent legacy snapshot directory correctly | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:14:27Z | fd446e3dabecd53a308fc9a80d2ccef7166b534f | autor Git: soareluna2025 | Run MLS recalculation exclusively through lambda_sync job | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:14:47Z | 2042bdc811ae492ff75ca8cb19609d99dc55f3e1 | autor Git: soareluna2025 | Make MLS screens read-only consumers of frozen database snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:15:02Z | af970555f79a9d3198c6814278e7b597a3592732 | autor Git: soareluna2025 | Persist MLS calibration status and candidate result in Lambda database | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:15:08Z | 8b491c4a914ee98c504925db6c5e4a83b39a4b74 | autor Git: soareluna2025 | Correct calibration job status upsert | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:15:17Z | 6de486e39fa6fe49fb2e4f124e31b8e4fd256a66 | autor Git: soareluna2025 | Persist last successful MLS synchronization status in Lambda DB | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:15:24Z | 160513c816a7ab82ab632eb9f686e72714ae9545 | autor Git: soareluna2025 | Expose MLS sync freshness and calibration outcome in overview API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:15:46Z | cc55c40b52b8334681963f3869b7df797a302348 | autor Git: soareluna2025 | Simplify MLS mobile interface and expose operational freshness | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:15:56Z | 61f2fd75821c33cb505200c6e658113717cc09cf | autor Git: soareluna2025 | Update mobile browser tests for simplified MLS interface | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:16:20Z | c6a4fed432a6d76c417031b02898913341ff5513 | autor Git: soareluna2025 | Set MLS sync timer to explicit 06:30 UTC | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:16:22Z | c2f7f95fe94fd2101bd456b272575b5859b69fd9 | autor Git: soareluna2025 | Disable independent MLS learning timer | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:16:24Z | 381c6df9f5686f60d80ad27b57df296e2cf78eca | autor Git: soareluna2025 | Disable independent Lambda backup timer | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:16:27Z | b74e88ed6a468d5b63ff931d8acc5d2f203513eb | autor Git: soareluna2025 | Schedule weekly MLS calibration at 08:00 UTC Monday | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:16:29Z | d5cf7724dd3cb788984de368ec4e13c85fb6bdc7 | autor Git: soareluna2025 | Trigger MLS recalculation only after successful source sync | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:16:32Z | 9292dda160f3f47ac16eb652094a37c24a51cf2f | autor Git: soareluna2025 | Run MLS recalculation as lambda_sync | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:16:48Z | 65e25051cb5405220cb7c415f38fd8861a00c35b | autor Git: soareluna2025 | Trigger Monday calibration only after the daily Lambda backup chain | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:16:52Z | 537a43253563c059d28478d7a6ea25cd9ca9a784 | autor Git: soareluna2025 | Guard weekly calibration against daily non-Monday backup triggers | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:17:01Z | abb80563fafb3df3091251c2d055a91d040883d7 | autor Git: soareluna2025 | Prevent repeated calibration outside Monday and duplicate same-day runs | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:17:24Z | 73c057e9291b6c52bc22e4fd54a6d2df1499427d | autor Git: soareluna2025 | Record successful full Lambda database backup including snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:17:27Z | d275db42716f1eee0a6c43a0f91dbda879b50ac9 | autor Git: soareluna2025 | Run backup script from the active Lambda release | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:17:52Z | d17f1606f29401541a768f3e7f8ee83e06086476 | autor Git: soareluna2025 | Deploy UTC MLS job chain, database snapshots and one-time calibration | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:18:03Z | dac9c02aa1bc2641a09b23c7ba68e3a052f0404c | autor Git: soareluna2025 | Make automatic rollback restore all changed Lambda systemd units | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:18:24Z | 7f2cfddc7938b97d6bf5eca9e56741ffc4721d0c | autor Git: soareluna2025 | Restore all Lambda sync, learning and backup units during manual rollback | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:18:41Z | 1b0e57681026295974a041d2d46f4b3a77dc9db1 | autor Git: soareluna2025 | Test PostgreSQL backup and restore of frozen MLS snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:19:03Z | c0e174cdafef44947bea9f1222a84b39509a75d6 | autor Git: soareluna2025 | Test writer-only MLS recalculation and read-only web API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:19:10Z | 1f0696c5b9c041faabb7750d11d8d687c479f9fd | autor Git: soareluna2025 | Test legacy snapshot timestamp preservation and validation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:19:16Z | 189eb02234ab00ec8d881ab35513dbc14375376d | autor Git: soareluna2025 | Mock Lambda writer when testing calibration status persistence | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:19:18Z | 418ec42809e766ebfa4ac67b85706b976453d42e | autor Git: soareluna2025 | Mock Lambda writer when testing calibration status persistence | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:19:31Z | 33e275bb0b0cdce90614038f121509503f9c7aff | autor Git: soareluna2025 | Allow only metadata freeze transition after MLS kickoff | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:19:38Z | 605836a81885c10640bbcb69d052ed6303b3337a | autor Git: soareluna2025 | Freeze scheduled MLS snapshots at kickoff in database job | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:20:11Z | 89d73e360b10b585fdfb4061a22aa83cc2d41059 | autor Git: soareluna2025 | Benchmark 12-month home-away base against active full-history formula | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:20:20Z | 36ab11bc8af09a56d12c43ede551103477ca51be | autor Git: soareluna2025 | Verify 12-month base candidates and active formula comparison | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:20:40Z | 70d741a3e58eb4a322a90fbaab664bd96f0dd571 | autor Git: soareluna2025 | Require successful same-day sync, recalculation and backup before weekly calibration | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:20:48Z | 8ca47ae1a0004f7e8642c2680eb8df226c9b296b | autor Git: soareluna2025 | Record failed Lambda backup runs for calibration prerequisite checks | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:20:56Z | cc9ce9daa87aa97f573473d60837d5f2b48f0cd6 | autor Git: soareluna2025 | Expose most recent calibration completion even for partial results | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:21:19Z | 7936e008429ae99a4245f33683d87d13b3b18d84 | autor Git: soareluna2025 | Require 12-month base candidate to beat active formula and 12m baseline | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:21:27Z | 4c9b0fe6de6db4308921b7bdbfa5a69f5cfc98d8 | autor Git: soareluna2025 | Expose only robust all-season MLS calibration candidates | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:21:30Z | d6413fcee8d8915cfc7aa60c58140d0e051b1504 | autor Git: soareluna2025 | Read robust base or feature candidates in calibration status API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:22:04Z | f8cf8040dc0cf1b903e2831fca6409729ebc563a | autor Git: soareluna2025 | Make repeated Lambda deployments idempotent with per-run rollback backups | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:22:20Z | 580bef274f69bd366f7206d5e18d73b919ec2af1 | autor Git: soareluna2025 | Exercise snapshot migration, legacy imports and job status permissions on PostgreSQL | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:22:37Z | 977bc911f51a5afc979b3e4cb9cc8060f9050ff7 | autor Git: soareluna2025 | Add deployment, UTC chain and web read-only safeguards | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:22:42Z | 554b15c58d624687dd27eff6c15196e642302ecf | autor Git: soareluna2025 | Remove obsolete snapshot file helper import from read-only screens | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:23:12Z | 2701c126701b9c3e4e35808a0d91e927b72ba039 | autor Git: soareluna2025 | Run backup database commands as postgres from root-owned release script | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:23:14Z | b83407823a53ff347ad19597368dcac91a035f44 | autor Git: soareluna2025 | Execute backup wrapper as root and drop to postgres for database operations | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:23:26Z | cfc844bd4567974e87462f93c803bb68e3f5b70d | autor Git: soareluna2025 | Stage pg_dump in postgres-owned path before moving verified backup to protected store | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:23:34Z | b408aae61e390252852276fbd290739d1c8d2dfb | autor Git: soareluna2025 | Keep mobile sync freshness browser test time-independent | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:23:48Z | 22901a8fe9cca18e9db490f8065569c37418e042 | autor Git: soareluna2025 | Expose candidate identities in MLS calibration status API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:23:51Z | 0751e172057c96dd34658c3e50137e1ec4e523c9 | autor Git: soareluna2025 | Show partial calibration status in the compact MLS footer | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:24:00Z | 843df919948430354a996d79a7316666ec53a919 | autor Git: soareluna2025 | Include per-season 12m baseline versus active formula comparison in calibration report | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:24:14Z | c85cd592a4d12ce6a9829a33aa89bf409858ba2b | autor Git: soareluna2025 | Verify legacy snapshot imports retain original timestamps | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:24:46Z | 9e0e198183dbfc819249e928cf14361e1f572515 | autor Git: soareluna2025 | Allow lambda_sync to import legacy snapshots while web remains read-only | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:24:55Z | 71bb0c4e0fa750d0d422811bb235fc91b0a9f769 | autor Git: soareluna2025 | Keep compatibility timer valid but dormant; execution is chained after sync | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:24:57Z | f29384dc3f085069a993d92b30c845d9419a9b95 | autor Git: soareluna2025 | Keep compatibility timer valid but dormant; execution is chained after sync | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:25:22Z | 1cddf683a745c5d224d0ef139f90524e91005a07 | autor Git: soareluna2025 | Assert Monday calibration timer uses explicit UTC schedule | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:27:33Z | 4bebed5c2d668734fec6f2980f40d4f3eb4af55c | autor Git: soareluna2025 | Apply snapshot/status migration in real PostgreSQL schema tests | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:27:49Z | 71c3e4df3a998283e94ca2a214b39775898fd382 | autor Git: soareluna2025 | Replace filesystem snapshot test with database-only snapshot lifecycle test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:28:00Z | 5282aaa16ba76411952c3718c0e61b8f1d4faa22 | autor Git: soareluna2025 | Remove obsolete bottom navigation assertions and repair browser test syntax | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:28:10Z | 309e287bcac7f39015158c5a19e41bd71805d395 | autor Git: soareluna2025 | Assert web service has no writable persistent data path | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:28:24Z | 2aef53248f341342640b75ed66123f327da0fed0 | autor Git: soareluna2025 | Repair deployment test syntax after read-only assertion update | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:28:58Z | 2a7aebaaf276eebeb951b0d2f4f99a2a4f919e98 | autor Git: soareluna2025 | Expose eligible feature names correctly in calibration candidate status | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:29:20Z | 88f053c4f3b2d97c8173b5e6b0ee9d23b7871b84 | autor Git: soareluna2025 | Verify real-size team crests and ellipsis for long names at 390px | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:29:29Z | 2f4fe9f61ca59d70ef68a654685e05a79365ddfa | autor Git: soareluna2025 | Verify team and opponent crests use the same 36px size | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:30:17Z | 429775827ab65aa4eb44366c4f3cfafafd78fc19 | autor Git: soareluna2025 | Fix short UTC offset parsing for legacy snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:30:20Z | 335720f8da2c04c75522b6cf178906e29fbc1211 | autor Git: soareluna2025 | Mock the additional read-only snapshot lookup in team screen test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:30:23Z | 55888e35fd26cf56e792cb347fcdebfcd730a108 | autor Git: soareluna2025 | Update fallback assertion for stricter active and baseline comparison | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:30:26Z | 70b38d4198c3c35c246530a09ac7a99794e56394 | autor Git: soareluna2025 | Mock Lambda writer in partial calibration test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:30:28Z | d5ee7e94ec77d132b5a952e139a0647cec4eac7c | autor Git: soareluna2025 | Mock Lambda writer in partial calibration report test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:30:36Z | 05c8baa689f41018674cace5b9f080f0938d9df6 | autor Git: soareluna2025 | Restore PostgreSQL archives through pg_restore SQL compatible with server 14 | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:30:45Z | fece427d6ec37ae045646c5f9bbdebe7360522a8 | autor Git: soareluna2025 | Fix restore integration test SQL line handling | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:30:53Z | 675227a940f9cbaeb6b5b7aafc07f3f65e10b0d0 | autor Git: soareluna2025 | Keep backup in post-recalculation chain during isolated database bootstrap | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:31:02Z | 2ca1ef29e1f5efcf10cd43f7f345d1f2dfd7f3a9 | autor Git: soareluna2025 | Test bootstrap respects the sync-to-learning-to-backup UTC chain | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:31:17Z | 7cacb5b1c1e6f1e5c06d4258bddd189ed7eb6917 | autor Git: soareluna2025 | Remove obsolete source coverage and bottom navigation styles | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:31:25Z | b7118773cbbc0ad7b4adfb3950ad1c04e33bbc95 | autor Git: soareluna2025 | Load sync and calibration status when MLS home opens | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:31:34Z | ead1a2f6fda0710f14cc7de9244fb1d5b4da3dc5 | autor Git: soareluna2025 | Test stale sync warning and retroactive historical Lambda labels | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:31:46Z | 4edfcd9ea673460fc3d1d0a765bca0444b59b070 | autor Git: soareluna2025 | Fix retroactive marker browser fixture and test syntax | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:32:27Z | bfe101018ec8d0e8f8e1a3b82c118f33e55908d5 | autor Git: soareluna2025 | Keep snapshot test history strictly before the simulated calculation time | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:33:18Z | d3d62adf3b883aca18d1e03aa12c9ac54ecb1788 | autor Git: soareluna2025 | Correct isolated database bootstrap summary for chained backup | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:33:38Z | 5d8dc483297227165a52c766dd0f92f5753a03a3 | autor Git: soareluna2025 | Wait for overview response before asserting sync freshness in browser tests | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:34:26Z | 686d99b36b802c4b332c2263c7bd432f909ca083 | autor Git: soareluna2025 | Treat core MLS sync as successful while reporting optional source coverage gaps | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:40:12Z | eb12d9b83e48afba85c1b007fb33b199191e44fa | autor Git: soareluna2025 | Fix literal newline escapes breaking mobile status CSS | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:41:34Z | e87dd1de9000465d7eadee8dfc4ac410b4ec50f9 | autor Git: soareluna2025 | Standardize MLS team crests to 36px across screens | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:13Z | 5fe5d864a0094dc287a5e7028cb02fd3f85a9ee1 | autor Git: soareluna2025 | Render MLS match dates in Europe/Berlin | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:16Z | 9ec22095853e8166376877e53a1497ddaceb6b4d | autor Git: soareluna2025 | Format Lambda timestamps in Europe/Berlin | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:19Z | ea51b3c38dd14fd320a43d93f895324a914c1571 | autor Git: soareluna2025 | Report opponent-strength adjustment as not yet implemented | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:22Z | 457b544843987189ae4efa0ea35b1cc811e2d54a | autor Git: soareluna2025 | Remove incorrect opponent-strength claim from feature reports | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:24Z | 9c5ec9f3fc8aca9a172e3b8401bb2d75f61611a2 | autor Git: soareluna2025 | Treat partial calibration as a report, not a fatal process error | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:27Z | 5592a2d6c362e6582746cd367ad66faca5310cad | autor Git: soareluna2025 | Run initial calibration under systemd CPU and memory limits | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:43Z | 05441d298313707727264f303e3614bd00a712b4 | autor Git: soareluna2025 | Test truthful opponent-strength feature availability status | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:46Z | c36c0a1f1dec1d063a6edcecf4f7e93c2c6f4d52 | autor Git: soareluna2025 | Test played-match date conversion to Europe/Berlin | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:48Z | 1f65f503ecc811d32ebcebf8c46c58189992f1bd | autor Git: soareluna2025 | Test partial calibration is nonfatal | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:43:51Z | 87454e950627e4b18121064b816874920cf6d82f | autor Git: soareluna2025 | Verify initial calibration is resource-limited | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:46:18Z | 3ac3e2b0864fc90ac83cb1f44aa163c255667acc | autor Git: soareluna2025 | Add chronological opponent-strength adjusted Lambda experiment | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:46:35Z | b46de3d5e4676923168c9b09b2e64555c2adde5e | autor Git: soareluna2025 | Integrate 12-month opponent-strength experiments and persist season results | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:46:51Z | 0d6cacc573c972dab536239f587393374b63a63d | autor Git: soareluna2025 | Use explicit timedelta import in opponent-strength rolling window | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:47:03Z | 8ea467078a09c4a0c9a017a62886c47500de8d7b | autor Git: soareluna2025 | Test opponent-strength rating fit and strict chronological selection | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:47:12Z | 59e396f3980672fe8087dfcca86555c934acdf13 | autor Git: soareluna2025 | Correct opponent-strength validation cutoff assertion | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:48:29Z | ecc495e7f2062cccefa71560391c077e8e849b7c | autor Git: soareluna2025 | Import logarithm used to normalize opponent-strength ratings | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:52:26Z | 44795044c4a643832f4d61495f9cf572f948edb5 | autor Git: soareluna2025 | Persist opponent-strength benchmark results before closing Lambda writer and correct feature status | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:52:40Z | 98fcebc92dad2440290801adf35ceebdc3d94c48 | autor Git: soareluna2025 | Add regression test for opponent-strength result persistence and truthful formula status | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:54:58Z | 761a6fe0cc6e03adfc50a73de2cc94820e06b1a9 | autor Git: soareluna2025 | Complete mocked feature report in opponent-strength persistence regression test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T04:57:38Z | 352ea69e09d931c437f557fbd5383deb5479b6a5 | autor Git: soareluna2025 | Render MLS team fixtures in selected-team-left mobile layout | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:00:55Z | e20300c415adc6ad5d7ee812ed3319311e636f13 | autor Git: soareluna2025 | Update frontend structure regression test for combined team fixtures card | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:06:24Z | 06a56002dc7427f205ff2c09774b4f622e3b9c6d | autor Git: soareluna2025 | Make selected team class explicit for frontend regression test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:10:15Z | 13f2a42447946d1fa84700a6ce511ba813f48dee | autor Git: soareluna2025 | Add read-only MLS match detail API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:10:29Z | 22e0c9d67a13f1982c92de3dde919a0178425600 | autor Git: soareluna2025 | Test MLS match detail API and missing-data behavior | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:10:36Z | 63117ea4c941fec765858cf0f15cb0bbd6b77142 | autor Git: soareluna2025 | Import timestamp helpers for match detail tests | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:14:09Z | bb23cd8346af5f9dc1011aa5fbbe62ec534a6fcc | autor Git: soareluna2025 | Add interactive MLS match detail screen | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:14:37Z | 5a90f1fcc323375558d6a0a1a3a6d95554476f19 | autor Git: soareluna2025 | Show home and away Lambda on match detail | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:14:47Z | f790de100f85cfbefaef6b8fd878e488cbbcbffd | autor Git: soareluna2025 | Test match detail navigation and data presentation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:19:44Z | 697fbbeff862b1b103b2b6562b2dd74004a4a4ff | autor Git: soareluna2025 | Add halftime and referee fields to isolated MLS schema | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:19:54Z | 3402d26aecdc7af461ad1699deec8500961d079c | autor Git: soareluna2025 | Sync halftime, referee and complete match statistics payloads | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:20:10Z | 58ebc92ef07996268457e82b096531cd1a3ee287 | autor Git: soareluna2025 | Expose verified halftime referee and team match statistics | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:20:20Z | 1a2e1265cf35c77b1c7283fa841a3da2c8d190e9 | autor Git: soareluna2025 | Correct match detail column indexes after halftime fields | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:20:36Z | 8f5a9a0cdb2ca85de2057a53657ad99d2edb32ac | autor Git: soareluna2025 | Render verified halftime referee and match statistics | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:20:50Z | e503e7ac2165d59b67be0f4115af656247b10ba2 | autor Git: soareluna2025 | Test halftime referee mapping and complete match stats preservation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:21:01Z | 5d3b0d5fca777b50b25aa397095b2a1cc24e34a5 | autor Git: soareluna2025 | Test match detail halftime referee and team statistics | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:21:30Z | 37c21b70cec1f1acf080eb02d83c8c7d3880fa19 | autor Git: soareluna2025 | Fix nullable match detail fixture test tuple | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:21:55Z | baed9ae3942232533da2cce02db2da1c21ffcfcf | autor Git: soareluna2025 | Include every available match statistic in source sync | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:22:02Z | afcf3de665055106f3ce3e7a2433a2685a08089d | autor Git: soareluna2025 | Correct full nullable match detail row shape | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:22:25Z | febd00f60cb23cf42c2eeaec4534868dcf6c4540 | autor Git: soareluna2025 | Verify halftime referee persistence and raw match stats access on PostgreSQL | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:24:31Z | 78ee67f4c22a21dd8a1470dee937a1e696014084 | autor Git: soareluna2025 | Insert sample raw match statistics in PostgreSQL role integration test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:26:39Z | b873157d69880fe8420da6605deb1a42ffd40e27 | autor Git: soareluna2025 | Support scheduled match details and verified recent form and head-to-head | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:26:52Z | d4b631998ddf137fb8d0cc58b0d1c7d3bda162e9 | autor Git: soareluna2025 | Render upcoming match recent form and head-to-head | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:27:06Z | e4c81cb75f3f0a89a30a8308ced01f147a49f47e | autor Git: soareluna2025 | Test scheduled match detail, recent form and head-to-head | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:32:39Z | 77a0e29c761adcf53fd0c9dd5474ed1eafd68a83 | autor Git: soareluna2025 | Preserve postponed and cancelled MLS fixture statuses | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:34:19Z | 00a4f3b49beafa916eb5c3dade6700c1f4d4c12e | autor Git: soareluna2025 | Correct match detail test rows for source status column | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:39:52Z | 07aeb3ad8b4f4c13bce34ca0f4b9af8d518072aa | autor Git: soareluna2025 | Sync historical MLS match stats from fixtures history | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:44:29Z | 6750ea01b412d45b8e5a2e9f34f9ea4a9f131c51 | autor Git: soareluna2025 | Use home team venue as match stadium fallback | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:45:08Z | 80953396b7c6b57e5c6671950ffe71783d5f5b8b | autor Git: soareluna2025 | Test match stadium fallback from home team venue | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:48:43Z | 325fa43cc6583fa04f7797970f17ae458a4e164d | autor Git: soareluna2025 | Sync historical and scheduled MLS teams | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:48:50Z | 00ce1009d556a53920a90b43106fc8abc84c85df | autor Git: soareluna2025 | Test complete MLS team coverage in sync | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:48:55Z | 9666b3440a0c5a118d0679cd0bca0d80037c42ab | autor Git: soareluna2025 | Clean MLS team sync query test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:52:03Z | ff437f56dbf8195aee6515bced208bb424ff7512 | autor Git: soareluna2025 | Read historical MLS team names and logos from canonical team table | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:52:11Z | 4906d7a26005717fc5ee6c776739f1bca0c98636 | autor Git: soareluna2025 | Test historical MLS team identity and crest lookup | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:52:22Z | 04ce91df781cf841d4723fa1350c471f256d59cd | autor Git: soareluna2025 | Correct historical team lookup test query indexes | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:56:31Z | 55905e0ff2633bf7e157ddd428540d9f74907eba | autor Git: soareluna2025 | Keep MLS sections visible when optional overview metadata fails | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:56:45Z | 4f8c24074f38cf8dfd4fe742b43d0564ec169a81 | autor Git: soareluna2025 | Open MLS league card by default and show empty-data errors | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:56:52Z | 60dc78da5cbae0f2c8f7f2e42933c5bf3d54a572 | autor Git: soareluna2025 | Test MLS overview resilience to optional metadata failures | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:57:08Z | 192082547902b04ff7b30ec55655feada23c9724 | autor Git: soareluna2025 | Assert MLS home content is visible on first open | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T05:58:06Z | 4ee7af7842848e7894a58d6d547cc8be5bfbce26 | autor Git: soareluna2025 | Update mobile browser journey for visible MLS home content | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:01:19Z | afc8368f43f971a03ff8532ce24e10a70cfb04dd | autor Git: soareluna2025 | Fix browser tests for expanded MLS panel default | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:04:39Z | 9ff38e225cd476d49580f8e86139d2e2b099a6b6 | autor Git: soareluna2025 | Include extra-time and penalty finals in MLS history | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:04:41Z | 4b2f2b36822b3e3cd13770cb1a3aa28346724443 | autor Git: soareluna2025 | Include extra-time and penalty matches in stats sync | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:04:44Z | 9ce6ddd16f8ed78520c44f7c8ea17d4fced2594e | autor Git: soareluna2025 | Test completed MLS match statuses in history | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:04:46Z | 356e60c2676f6c295816fd4aa2a337fa9d54cb82 | autor Git: soareluna2025 | Test match stats sync includes all final statuses | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:05:05Z | ccaac1257a4090fcef79d4ef76c4b52a226a1eff | autor Git: soareluna2025 | Update history test for all completed match statuses | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:05:20Z | 55c307b51d1397ba327fa6c8c6022e5c83f361fa | autor Git: soareluna2025 | Sync and reconcile every completed MLS result status | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:18:05Z | f11a4cc8caa30c605c9d0a88490d83bcd8cc8969 | autor Git: soareluna2025 | Exclude finished and cancelled fixtures from upcoming team matches | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:34:50Z | 5acffb5e3ed98c51abf8e38e8c65784be65455ef | autor Git: soareluna2025 | Fix isolated PostgreSQL setup rollback boundary | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:34:57Z | 465ad6684c42fc19bbdc9e9103eb390b54dc3703 | autor Git: soareluna2025 | Test isolated PostgreSQL setup rollback boundary | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:39:28Z | bfb60f51579b966a8085cab9e1ea1944860546a6 | autor Git: soareluna2025 | Restore systemd state when isolated database setup fails | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:39:34Z | 1202096805b724cbb0236feba083d6d9115dc188 | autor Git: soareluna2025 | Test systemd rollback for isolated PostgreSQL setup | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:39:48Z | 2373f9dd1ba509afa8ad0a046f2e9a8d4c1a5d58 | autor Git: soareluna2025 | Preserve intentional partial bootstrap state | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:39:56Z | 11932845c903e97d569f447ddc4be6f5abcb4804 | autor Git: soareluna2025 | Test intentional partial setup preservation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:41:45Z | a0a14338c11865cec09a38295a8f591613521b45 | autor Git: soareluna2025 | Validate isolated setup shell syntax in CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:43:44Z | 2717132c7ee1ae91e34e5c3f6bca16abadd22c5a | autor Git: soareluna2025 | Add updater and rollback deployment safety checks | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T06:49:59Z | c0f09a94b01f7b566f991611748886859127c175 | autor Git: soareluna2025 | Make mobile sync-warning browser test clock deterministic | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:07:52Z | b49ce314920148a937b8d0f09c87fd7d0df67195 | autor Git: claude | docs(lambda): add current-state screenshot and approved target mockups | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:10:45Z | 62bf4b824ac46c6105ca7418284ff4ea993f0dd0 | autor Git: soareluna2025 | Make updater root and branch configurable for CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:14:39Z | 95d1eb30421bc34d4eb96027b27fa409c7be6831 | autor Git: soareluna2025 | Grant exact read-only MLS source columns including match events | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:14:51Z | f90c19641be56bf32f783349f22e26e44fcc3690 | autor Git: soareluna2025 | Preflight verifies read access to MLS match events | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:15:01Z | fc7af304266e2bc5598cff1bbdf4005278bb7382 | autor Git: soareluna2025 | Fix updater assertion and test source read grants | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:16:33Z | aceb9897b9e99095e27cbb1a75e718510743b848 | autor Git: soareluna2025 | Update expected source SELECT grant count | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:23:13Z | 6f1e72ee0a6b0cfa158f4e89580ce7b960ab067a | autor Git: soareluna2025 | Grant read-only MLS match event columns in updater | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:23:22Z | a3db798f0730940bcbf6cf9bbaf5471c3e0b0448 | autor Git: soareluna2025 | Test updater match event source grant | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:29:33Z | 88c81de9437687cb5c6da3a7ab20572d68180c16 | autor Git: soareluna2025 | Add idempotent MLS match events migration and sync | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:30:48Z | f4aea3e10f8a9babb8a51686c6629766ac6663fb | autor Git: soareluna2025 | Set explicit match events destination role grants | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:31:39Z | 19f0bf8f85ff6cafcf7028ada0ccea07b999cd1d | autor Git: soareluna2025 | Fix match event mapper import name | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:32:09Z | bfccd36e3606deb9a8c80160fea0535a529dde72 | autor Git: soareluna2025 | Retain explicit match events destination role grants | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:32:23Z | b6077737e5112abda80183a8fc604ee294674331 | autor Git: soareluna2025 | Align match event mapper name with tests | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:39:40Z | 71a7b7d0568fc672b1031c17c1c20da47a83cf52 | autor Git: soareluna2025 | Add twice-run real updater and rollback integration CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:40:49Z | e6d384fd4ba511a759f11c96bcdf3834e7ce008b | autor Git: soareluna2025 | Fix CI PostgreSQL passfile routing and database grants | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:41:43Z | 3f8e4d531cd5c45543a6f98d17cad0b6d1260efa | autor Git: soareluna2025 | Normalize CI script shell escaping and retain postgres passfile | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:42:54Z | a510845e750b963cbb0d3780b49269f62d02854b | autor Git: soareluna2025 | Make updater integration clone fetch current branch deterministically | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:43:25Z | aedbb78974fa03b07b931173e10792bc0b04738d | autor Git: soareluna2025 | Use installed CI Python for updater virtualenv fixture | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:44:04Z | 52c9701cd3bce5e55926e7b10d2682cb28d53811 | autor Git: soareluna2025 | Fix SQL alias in updater privilege integration assertion | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:45:04Z | 8fcfb9a01713d78fd0aaa14a33520095879f3495 | autor Git: soareluna2025 | Wire match event mapper into streaming MLS sync | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:46:01Z | 16eff110f4b5f1d2b40bafa81f1e3917e84bcce4 | autor Git: soareluna2025 | Model existing isolated database public schema restrictions in CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:47:54Z | cf8d34a5b0f701777f03180cc906a69406677317 | autor Git: soareluna2025 | Exercise actual match event source copy twice in updater CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:54:57Z | ba33b6f993bf910520c7c38a9f44e757e42b3d19 | autor Git: soareluna2025 | Replace match event sets atomically per fixture | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:55:35Z | 393f6f18354271e85a0b6ae0ae34ef901120b99f | autor Git: soareluna2025 | Test match event replacement, empty sources and duplicate rows | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:57:36Z | a5a4e7ee2d191a6623da22712f111d9f6c05a8bf | autor Git: soareluna2025 | Run full MLS sync during existing-install update | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:58:24Z | c47882340ec968ac236d70c265d9edf56f8628fd | autor Git: soareluna2025 | Extend updater CI to run full sync with simulated ASA | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T09:59:27Z | 35362d02cf222232accf949929ea2b417a912af3 | autor Git: soareluna2025 | Exercise complete MLS sync and event corrections in updater CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:00:29Z | aac939388c1c5c832ec56969c1defdad6024f21e | autor Git: soareluna2025 | Expose match events and kickoff metadata to match detail screen | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:01:45Z | c6be26897e089cd7663bf36726f3b83182c6808a | autor Git: soareluna2025 | Build match sheet and team screen to mobile reference | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:02:20Z | 5c549a2cddd390fe0e78b8917d04e2ee2a0f5820 | autor Git: soareluna2025 | Test match event presentation payload and shootout separation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:03:05Z | 0d324c2c68554aea5e5ccdfdf7d47c6dcaa28e0f | autor Git: soareluna2025 | Capture 390px team and match screens in browser CI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:03:26Z | b84144cf2005edb7e440addd4a801e5e25fad4d1 | autor Git: soareluna2025 | Correct match detail test cursor result ordering | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:03:57Z | f0252233d4e5a071ce40d749b74b8f3b55ad187d | autor Git: soareluna2025 | Repair match detail API test fixtures for event query | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:04:37Z | 0f526a46b360ea94e9a226972c40a3f854cec79f | autor Git: soareluna2025 | Seed referenced venue before full-sync CI fixtures | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:05:33Z | ddff69a61f073eff90f8fbf05c95be152b4692d6 | autor Git: soareluna2025 | Remove nested card from match Lambda summary | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:06:01Z | ec63643cd51cb472f8df718857dc906024a911fd | autor Git: soareluna2025 | Align baseline sync journal with two seeded MLS matches | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:07:35Z | c027e65a4c09f01118b64415ab0ebf1dd2878ae5 | autor Git: soareluna2025 | Export CI mockbin for initial sync runner | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:08:38Z | 92e847989682d834dc9ecc6834b20e8a8686a9d6 | autor Git: soareluna2025 | Target halftime assertion to match header element | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:09:46Z | 447428122f0fdcffd9077ec170e81968290781b5 | autor Git: soareluna2025 | Trace updater integration post-sync verification steps | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:12:00Z | eb64ecf625a7342351b3c5551da0c8ee574b0733 | autor Git: soareluna2025 | Align browser and frontend assertions with collapsed home and revised match sheet | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:12:26Z | 109871b28afacc04d2132e7ec820b688c4d112bb | autor Git: soareluna2025 | Expose match event rows in updater integration assertion | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:13:52Z | d9a93533b182a9e07a2b7846967a6566d919d569 | autor Git: soareluna2025 | Reset source event correction between updater CI cycles | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:15:20Z | 68333f71011c31d78099463be24a7d43eb2d0336 | autor Git: soareluna2025 | Polish mobile match sheet and capture collapsed home state | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:16:53Z | 8aadffde7c24efd271d9b7e92262ae1b1b252ab5 | autor Git: soareluna2025 | Label penalty, own goal and card events explicitly | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:17:26Z | 212ff3e0b68aadd85de7eb24f9811b51706e5035 | autor Git: soareluna2025 | Assert penalty, substitution, own goal and shootout event mapping | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:19:10Z | d074434ebf0a2bc9622c8922fe943cae753cc4ad | autor Git: soareluna2025 | Fit match timeline and xG comparisons into mobile viewport | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:49:23Z | 63ab9cdd62044f73c508842ce202a183fbac1cd8 | autor Git: soareluna2025 | Run initial MLS learning and backup before completing update | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:49:26Z | b8f05eb613d0584432742fd6f76f4bbb1748d3a1 | autor Git: soareluna2025 | Test initial MLS learning and backup update sequence | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:50:17Z | 62b8080e5d923a2838a25911dfbdb67ae27a8694 | autor Git: soareluna2025 | Tighten updater initial job ordering assertion | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:52:02Z | 0325ec6d077cdda1c732920a9ca45e127b208873 | autor Git: soareluna2025 | Exercise initial learning and backup in updater integration test | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:53:38Z | f9e81c00dd6b5deb994b1a11b26c3948a6302b97 | autor Git: soareluna2025 | Assert transient updater job ordering by unit names | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T10:55:44Z | e73134919121ae99f8786ca45071334ae7786206 | autor Git: soareluna2025 | Document chained MLS sync learning and backup operations | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T11:02:51Z | 83fa38d709501c744df841c213f5c8a82d554528 | autor Git: soareluna2025 | Fix invalid disabled learning timer calendar | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T11:02:53Z | 395a8c7ff2dba142d823cd2194b92918622292e5 | autor Git: soareluna2025 | Fix invalid disabled backup timer calendar | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T11:02:56Z | 707caaa225181d8177797d43353b789aaa9e55d6 | autor Git: soareluna2025 | Assert valid compatibility timer calendars | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T11:03:21Z | a1f1400be0981d8283bd6adb2a147a0cf33228f7 | autor Git: soareluna2025 | Fix timer test updater fixture | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T11:06:37Z | 3556fef52d773535a58286db124b85e06dac12b6 | autor Git: soareluna2025 | Update isolated setup timer regression assertion | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:21:01Z | c790459fa74b1f98c62c7fd9c48d73eecfa1e7c9 | autor Git: soareluna2025 | Fix selected team home-away alignment in MLS form | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:24:56Z | a42898a35ced38e004adf298ebefce858ca0e406 | autor Git: soareluna2025 | Update UI attribution test for removed visible footer | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:24:59Z | 6ab892070c614a4156e2a22ba2644e69d9f8509c | autor Git: soareluna2025 | Test selected team home-away alignment in MLS match cards | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:27:07Z | 3b0116d99fc18e1f95919f57b052a71f40a2a7dd | autor Git: soareluna2025 | Add isolated frontend-only deployment mode | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:27:09Z | 9d04207e17d405f54f03069b16eb6e30b50adf96 | autor Git: soareluna2025 | Test frontend-only updater isolation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:27:31Z | 077ec3b079de7db171f252d19dfe3b53ab886a52 | autor Git: soareluna2025 | Fix frontend-only updater test boundary | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:27:50Z | 2420756ad5c8e6cc1840d1a5ed963d366c6593b3 | autor Git: soareluna2025 | Harden frontend-only updater cleanup and output | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:27:59Z | 73fcba0a60942ff994f614eacbad3705d251c1bc | autor Git: soareluna2025 | Correct frontend updater success output formatting | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:29:10Z | 47ed0be63bf4b03960caff20c9a845f4ee805b53 | autor Git: soareluna2025 | Fix frontend updater test indentation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:29:33Z | 5ef04977f0c3a8ed696af91e7b71bf2c2829da53 | autor Git: soareluna2025 | Correct updater test newline delimiter | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:29:46Z | b16c691a9cda5c3f17fd6c40311a03825d70fbb7 | autor Git: soareluna2025 | Keep full updater grant-before-fetch assertion scoped | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:31:15Z | 45567fb0296f0be681e5742a8ae52b7f1554a63a | autor Git: soareluna2025 | Fix test indentation in frontend-only updater guard | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:47:48Z | 99998dcc9530fe54e2a3aa5148c7777344de4964 | autor Git: soareluna2025 | Add read-only cross-source MLS xG coverage comparison | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:48:09Z | 800a37804466be9b54e40d4a4908078fb7b0d700 | autor Git: soareluna2025 | Test cross-source MLS xG coverage and safe matching | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:48:23Z | 29913f7bb3bf84ad5925b180924f715cd20dad20 | autor Git: soareluna2025 | Reject unmatched Elefant team IDs in xG audit | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:48:28Z | 8bf455aa574de9e3c27ef6a3ba49e63dee3bb699 | autor Git: soareluna2025 | Assert rejection of unknown Elefant team IDs | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:49:55Z | 956f88353e6f45802c2e1279318939dc2299a25a | autor Git: soareluna2025 | Report source freshness and ASA reconciliation quality | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:50:07Z | faeeb819a7912bb878b3d01ddda1cbb50fc7f9a5 | autor Git: soareluna2025 | Clarify missing xG versus unmatched fixture linkage | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:50:14Z | 8ef80f7a4e175a1da8aa580dd1c6e459c4531ecb | autor Git: soareluna2025 | Test explicit missing-xG coverage semantics | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:50:31Z | 302df5a1cb3ff60cf14e837c9dc08e7cc030d96b | autor Git: soareluna2025 | Document same-denominator ASA and Elefant xG audit | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:51:26Z | c0c7f488962a3829fc0f460c7a08d12a54444901 | autor Git: soareluna2025 | Keep Elefant xG audit available when ASA data is absent | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:51:34Z | b694f7ae44cfd077faf7b67bc131ff07e65be73c | autor Git: soareluna2025 | Test xG source audit when ASA is unavailable | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:51:41Z | 45d39c485afdd92b9db2d6220c8c877d1e55ad1a | autor Git: soareluna2025 | Count only valid non-negative ASA xG values as complete | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:52:49Z | 2b8b1a2f15585ffafd272c7547de694f19b3fa51 | autor Git: soareluna2025 | Expose exact fixture IDs where one xG source fills the gap | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:52:54Z | dd45c76f290ca82aad8e316333173acd9114baa9 | autor Git: soareluna2025 | Verify fixture-level xG fallback candidate IDs | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:53:29Z | e1c4dd806d58e66da6ef53f5c1e976c192f11a90 | autor Git: soareluna2025 | Document category-level source-priority policy | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:54:04Z | 0da5acf0cc9c160cbf1386d76ca186ad027177f9 | autor Git: soareluna2025 | Exclude score-mismatched ASA fixtures from xG coverage | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T12:54:14Z | 5e5a48d6fa20ca97254d81ff8bb6ddf546c282b4 | autor Git: soareluna2025 | Test that score conflicts cannot inflate ASA xG coverage | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T13:05:22Z | b819299b5fa873307dd526f1e8146d91043303be | autor Git: soareluna2025 | Fix MLS recent match score orientation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T13:05:25Z | 96598ecec916464afee2cfc02015f17de89d068a | autor Git: soareluna2025 | Test canonical home-away score display | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:00:40Z | 7d32776be2b7801e3b7309c3d4847745e50157bb | autor Git: soareluna2025 | Carry forward paired MLS benchmark validation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:00:44Z | 1b31664b3497ca26dd8cc44aee73aa2d0e8dfa75 | autor Git: soareluna2025 | Carry forward paired MLS benchmark validation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:01:01Z | e4fab974f7e903ac521f6804cd7ccaa1ef825e8d | autor Git: soareluna2025 | Separate FT Lambda history from completed-match display history | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:01:10Z | e3c6ebbbd8088a7bcbb2a98346c2cdf75e4e6bd8 | autor Git: soareluna2025 | Expose historical goals and future forecast Lambda separately in MLS API | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:01:19Z | 5049115cb0ccb86eadd5ea04035eaf2b6a66097d | autor Git: soareluna2025 | Label MLS historical goals separately from forecast Lambda | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:01:30Z | 798c2779570ae33b6eb2a7efb28be3ac8f7efec1 | autor Git: soareluna2025 | Test distinct historical and forecast MLS overview metrics | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:01:33Z | c6d1ca92dc7e73edcad9cc8cc6864b1753ea1d21 | autor Git: soareluna2025 | Test FT-only Lambda inputs and future forecast snapshot summary | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:01:40Z | ee7563a32c61ac192bc205cf8004734fe033d17c | autor Git: soareluna2025 | Exclude terminal and cancelled fixtures from MLS Lambda snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:01:47Z | 057a635762074f1dcffd2446460ecc14a89c6eda | autor Git: soareluna2025 | Test upcoming MLS snapshot status filtering | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:01:56Z | e87a602513397147a6cc4a3809ca9cf0ec4f7555 | autor Git: soareluna2025 | Assert MLS UI distinguishes historical goals from forecast Lambda | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:01:59Z | efb6c80a05fcc545aef09b19371fb6cae38fcdb9 | autor Git: soareluna2025 | Document separate historical and forecast MLS Lambda semantics | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:02:34Z | 4651b761645050f87f08e9fccbdce966b20b6fbb | autor Git: soareluna2025 | Keep historical and forecast Lambda metrics numeric in API contract | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:02:37Z | c4f84557f09802ea37ec9542451baf84bdae7953 | autor Git: soareluna2025 | Format numeric MLS goals and forecast Lambda metrics in frontend | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:02:41Z | 214744eea272132452ccefb52a4d16f997c2e413 | autor Git: soareluna2025 | Assert typed numeric MLS overview metrics | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:02:49Z | 86bebcb8af7f373dd03a33dcd54e757083f1573c | autor Git: soareluna2025 | Format numeric Lambda values for Romanian UI | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:04:16Z | c3dbbce3bc52a1f9cb3a10d9e2393fe71e6d107f | autor Git: soareluna2025 | Update team screen tests for separate Lambda and display histories | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:05:15Z | 3b65272fbc7ecc9285cf85164daf1ac3c8ac091c | autor Git: soareluna2025 | Generate Lambda snapshots across all future MLS seasons | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:05:17Z | a6dea1f1873c9a9a6e38ccf75674664a6cb1aa09 | autor Git: soareluna2025 | Test all-season upcoming fixture selection for Lambda snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:06:07Z | e8d73230b58b9159b3e42922e463bb4f120890a4 | autor Git: soareluna2025 | Keep MLS forecast summary consistent with the active formula version | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:06:11Z | 9d2ec01ef6e8d58b5d132b37ea6b2a561b99782b | autor Git: soareluna2025 | Test forecast summaries use only the active Lambda formula version | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:06:17Z | e686cc9cff288118826e6aca6b222b242518c785 | autor Git: soareluna2025 | Keep forecast Lambda API fallback schema consistent | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:06:31Z | 5b400073ff71dc10225af521da617e6c7712c758 | autor Git: soareluna2025 | Keep unavailable MLS metric fallbacks typed consistently | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:06:45Z | f0fc9bacaff5f7a7caba48f97705c80e34423d9e | autor Git: soareluna2025 | Test typed empty MLS overview metrics on database failure | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:06:49Z | 05206589b5ad5ec26b079c68d54a10855267645b | autor Git: soareluna2025 | Document active-version filtering for forecast Lambda summary | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:07:12Z | daa0e33f3721ef625b0e15aa90b0a2a261b07657 | autor Git: soareluna2025 | Report paired active-versus-candidate MLS test improvement | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:07:15Z | 1b1f63929a13db60e66b709e9b06b70c5dce7c05 | autor Git: soareluna2025 | Test paired active-versus-candidate calibration report fields | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:08:16Z | a3ce02d8cde9ec4f7f7c7096699abced066a8635 | autor Git: soareluna2025 | Exclude postponed, suspended and TBD fixtures from Lambda forecasts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:08:19Z | b02b4c2142539e0432a40f6d6206927badf63eef | autor Git: soareluna2025 | Exclude postponed, suspended and TBD fixtures from Lambda forecasts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:08:22Z | c88050734cc23cca5096f1005b654015932c0b2b | autor Git: soareluna2025 | Exclude postponed, suspended and TBD fixtures from Lambda forecasts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:08:26Z | 02e4ce4997346fec23dedd0c8ea1b25532eb0b28 | autor Git: soareluna2025 | Exclude postponed, suspended and TBD fixtures from Lambda forecasts | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:08:32Z | 21a72c6b1f06cb7d8fa314047246bbac83bf100b | autor Git: soareluna2025 | Test forecast excludes already-frozen future snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:08:43Z | c8debc5633790fb8742f88ee6698f67f5caa71e7 | autor Git: soareluna2025 | Document historical conference membership data limitation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:10:01Z | 1f4b64879783bb6859f49126cc6998f7c7c87f3c | autor Git: soareluna2025 | Clarify current USA engine coverage is MLS only | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:10:54Z | 337f65f1a7cf81d06d437faaa261952f5d83e1c1 | autor Git: soareluna2025 | Update browser journey to verify separate historical and forecast MLS metrics | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:11:54Z | 0d783ea163d9f6c9ac7cd9cb53a749393518cbbb | autor Git: soareluna2025 | Distinguish no upcoming MLS fixtures from missing pre-match Lambda snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:12:13Z | 82fa61342de5cbd41fcfd677d5e62d317e41d6bc | autor Git: soareluna2025 | Show upcoming fixture coverage separately from Lambda snapshot coverage | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:12:16Z | 9fa5f91d3fa1b6a6b3cf947ac935f62ce6ea4e66 | autor Git: soareluna2025 | Test forecast summary distinguishes schedule coverage from snapshots | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:12:19Z | 11351c2e6621359c9da94d4861af3074d246419b | autor Git: soareluna2025 | Test forecast schedule and snapshot counts independently | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:12:25Z | 6d21a1fcfc9f24b1124541228a2131ccf1eea797 | autor Git: soareluna2025 | Test UI forecast coverage ratio for scheduled fixtures | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:12:32Z | 160e2fce76c7d32d22b67284aad90a63410992e6 | autor Git: soareluna2025 | Align forecast summary test parameter order with active-version join | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T14:12:38Z | 0d9ee8912849c1a9417cc58f90064b7d71c2c245 | autor Git: soareluna2025 | Document separate no-fixtures and missing-snapshot forecast states | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T15:44:32Z | 69b22af66c712a5385d3ae7e7df8dec9dd2746e4 | autor Git: soareluna2025 | Fix Lambda snapshots for rescheduled MLS fixtures | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T18:00:32Z | 8fedffc696d658680eeb984ed0f52aae3e65c281 | autor Git: soareluna2025 | Merge pull request #12 from soareluna2025/fix/mls-lambda-calibration-contract | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T18:05:12Z | afb2c534e9294356e5e4cf4bbb765a8dffcf6cd9 | autor Git: soareluna2025 | Document observed MLS Lambda logic contract | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T18:07:19Z | c1802daa6584b10a2f7c158839b698226717319d | autor Git: soareluna2025 | Correct API contract to match mounted MLS routes | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T18:08:20Z | 9d0df85eab84e013b5caaba5c55be123292d86ce | autor Git: soareluna2025 | Verify exact MLS source-to-target fixture identity | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T18:08:37Z | 0dc2ac5b00e18767151df92866b589e07f225c32 | autor Git: soareluna2025 | Test exact MLS fixture identity reconciliation | instalare VPS: NEVERIFICABILĂ fără SSH
- 2026-12-08T18:47:44Z | 461016eadaedef5480b353ebbb3a7928c06ad051 | autor Git: soareluna2025 | Fail fast on missing MLS source column privileges | instalare VPS: NEVERIFICABILĂ fără SSH

# ANEXA B — TOATE FIȘIERELE DIN DIFF-UL AGREGAT

- .github/workflows/lambda-mls-ci.yml — added; +83/-0
- .github/workflows/lambda-update-existing-install-ci.yml — added; +72/-0
- lambda-experimental/.gitignore — added; +5/-0
- lambda-experimental/README.md — modified; +75/-17
- lambda-experimental/backend/__init__.py — added; +1/-0
- lambda-experimental/backend/core/__init__.py — added; +1/-0
- lambda-experimental/backend/core/read_only_db.py — added; +54/-0
- lambda-experimental/backend/leagues/__init__.py — added; +1/-0
- lambda-experimental/backend/leagues/mls/__init__.py — added; +1/-0
- lambda-experimental/backend/leagues/mls/asa_api.py — added; +130/-0
- lambda-experimental/backend/leagues/mls/asa_reconciliation.py — added; +567/-0
- lambda-experimental/backend/leagues/mls/asa_source.py — added; +159/-0
- lambda-experimental/backend/leagues/mls/audit_api.py — added; +113/-0
- lambda-experimental/backend/leagues/mls/audit_data.py — added; +312/-0
- lambda-experimental/backend/leagues/mls/calibration_job.py — added; +224/-0
- lambda-experimental/backend/leagues/mls/engine.py — added; +241/-0
- lambda-experimental/backend/leagues/mls/learning_api.py — added; +204/-0
- lambda-experimental/backend/leagues/mls/learning_job.py — added; +25/-0
- lambda-experimental/backend/leagues/mls/preflight.py — added; +310/-0
- lambda-experimental/backend/leagues/mls/screens.py — added; +1212/-0
- lambda-experimental/backend/leagues/mls/snapshots.py — added; +181/-0
- lambda-experimental/backend/platform/__init__.py — added; +1/-0
- lambda-experimental/backend/platform/api/__init__.py — added; +1/-0
- lambda-experimental/backend/platform/api/app.py — added; +35/-0
- lambda-experimental/backend/platform/audit/__init__.py — added; +1/-0
- lambda-experimental/backend/platform/benchmarks/__init__.py — added; +0/-0
- lambda-experimental/backend/platform/benchmarks/mls_chronological.py — added; +479/-0
- lambda-experimental/backend/platform/benchmarks/mls_feature_candidates.py — added; +946/-0
- lambda-experimental/backend/platform/benchmarks/mls_feature_data.py — added; +216/-0
- lambda-experimental/backend/platform/db/__init__.py — added; +1/-0
- lambda-experimental/backend/platform/db/lambda_database.py — added; +89/-0
- lambda-experimental/backend/platform/db/lambda_preflight.py — added; +139/-0
- lambda-experimental/backend/platform/db/read_only.py — added; +41/-0
- lambda-experimental/backend/platform/sync/__init__.py — added; +0/-0
- lambda-experimental/backend/platform/sync/mls_sync.py — added; +1234/-0
- lambda-experimental/backend/tests/__init__.py — added; +1/-0
- lambda-experimental/backend/tests/test_api_app.py — added; +468/-0
- lambda-experimental/backend/tests/test_asa_api.py — added; +36/-0
- lambda-experimental/backend/tests/test_asa_reconciliation.py — added; +378/-0
- lambda-experimental/backend/tests/test_asa_source.py — added; +83/-0
- lambda-experimental/backend/tests/test_core_read_only_db.py — added; +52/-0
- lambda-experimental/backend/tests/test_deploy_setup_safety.py — added; +139/-0
- lambda-experimental/backend/tests/test_lambda_database.py — added; +76/-0
- lambda-experimental/backend/tests/test_lambda_preflight.py — added; +71/-0
- lambda-experimental/backend/tests/test_lambda_schema_postgres.py — added; +327/-0
- lambda-experimental/backend/tests/test_learning_api.py — added; +34/-0
- lambda-experimental/backend/tests/test_match_stats_status_api.py — added; +49/-0
- lambda-experimental/backend/tests/test_mls_calibration_job.py — added; +101/-0
- lambda-experimental/backend/tests/test_mls_chronological_benchmark.py — added; +211/-0
- lambda-experimental/backend/tests/test_mls_feature_candidates.py — added; +313/-0
- lambda-experimental/backend/tests/test_mls_feature_data.py — added; +133/-0
- lambda-experimental/backend/tests/test_mls_iphone_screenshot.py — added; +17/-0
- lambda-experimental/backend/tests/test_mls_lambda_engine.py — added; +138/-0
- lambda-experimental/backend/tests/test_mls_postgres_audit.py — added; +171/-0
- lambda-experimental/backend/tests/test_mls_preflight.py — added; +61/-0
- lambda-experimental/backend/tests/test_mls_screens.py — added; +200/-0
- lambda-experimental/backend/tests/test_mls_snapshots.py — added; +126/-0
- lambda-experimental/backend/tests/test_mls_sync.py — added; +449/-0
- lambda-experimental/backend/tests/test_mls_sync_reporting.py — added; +19/-0
- lambda-experimental/backend/tests/test_mls_sync_stream.py — added; +55/-0
- lambda-experimental/backend/tests/test_postgres_service.py — added; +23/-0
- lambda-experimental/backend/tests/test_read_only_db.py — added; +33/-0
- lambda-experimental/deploy/backup-lambda-db.sh — added; +28/-0
- lambda-experimental/deploy/install-lambda.sh — added; +189/-0
- lambda-experimental/deploy/rollback-existing-install.sh — added; +89/-0
- lambda-experimental/deploy/rollback-lambda.sh — added; +62/-0
- lambda-experimental/deploy/setup-isolated-postgres.sh — added; +413/-0
- lambda-experimental/deploy/sql/001-lambda-schema.sql — added; +260/-0
- lambda-experimental/deploy/sql/002-mls-calendar-2027.sql — added; +155/-0
- lambda-experimental/deploy/sql/003-mls-snapshot-job-status.sql — added; +70/-0
- lambda-experimental/deploy/sql/004-mls-match-events.sql — added; +35/-0
- lambda-experimental/deploy/sql/005-mls-rescheduled-snapshots.sql — added; +36/-0
- lambda-experimental/deploy/systemd/lambda-db-backup.service — added; +13/-0
- lambda-experimental/deploy/systemd/lambda-db-backup.timer — added; +9/-0
- lambda-experimental/deploy/systemd/lambda-mls-calibration.service — added; +33/-0
- lambda-experimental/deploy/systemd/lambda-mls-calibration.timer — added; +10/-0
- lambda-experimental/deploy/systemd/lambda-mls-learning.service — added; +31/-0
- lambda-experimental/deploy/systemd/lambda-mls-learning.timer — added; +9/-0
- lambda-experimental/deploy/systemd/lambda-mls-web.service — added; +36/-0
- lambda-experimental/deploy/systemd/lambda-sync.service — added; +24/-0
- lambda-experimental/deploy/systemd/lambda-sync.timer — added; +10/-0
- lambda-experimental/deploy/update-existing-install.sh — added; +552/-0
- lambda-experimental/docs/API_CONTRACT.md — added; +72/-0
- lambda-experimental/docs/ARCHITECTURE.md — added; +118/-0
- lambda-experimental/docs/ASA_SOURCE_INTEGRATION.md — added; +56/-0
- lambda-experimental/docs/DEPLOYMENT.md — added; +103/-0
- lambda-experimental/docs/ECUADOR_DASHBOARD_MAPPING.md — added; +10/-0
- lambda-experimental/docs/ENGINE_DECISIONS/MLS_DECISIONS.md — added; +139/-0
- lambda-experimental/docs/MLS-LAMBDA-LOGIC-CONTRACT.md — added; +113/-0
- lambda-experimental/docs/MLS_DASHBOARD_MAPPING.md — added; +40/-0
- lambda-experimental/docs/MLS_LAMBDA_V0_1.md — added; +65/-0
- lambda-experimental/docs/MULTI_LEAGUE_ENGINE_ARCHITECTURE.md — added; +123/-0
- lambda-experimental/docs/design/CAPTURI.md — added; +5/-0
- lambda-experimental/docs/design/lambda-macheta.html — added; +73/-0
- lambda-experimental/docs/design/stare-actuala-c0f09a9.png — added; +0/-0
- lambda-experimental/docs/design/tinta-fisa-meciului.png — added; +0/-0
- lambda-experimental/docs/design/tinta-pagina-echipei-varianta-A.png — added; +0/-0
- lambda-experimental/frontend/index.html — added; +429/-0
- lambda-experimental/requirements-dev.txt — added; +8/-0
- lambda-experimental/requirements.txt — added; +3/-0
- lambda-experimental/src/lambda_experimental/__init__.py — added; +3/-0
- lambda-experimental/src/lambda_experimental/registry.py — added; +153/-0
- lambda-experimental/tests/ci/update_existing_install_twice.sh — added; +444/-0
- lambda-experimental/tests/test_deployment_scripts.py — added; +253/-0
- lambda-experimental/tests/test_frontend_browser.py — added; +375/-0
- lambda-experimental/tests/test_isolated_postgres_setup.py — added; +128/-0
- lambda-experimental/tests/test_mls_calibration_job.py — added; +51/-0
- lambda-experimental/tests/test_registry.py — added; +57/-0
- lambda-experimental/tests/test_repository_safety.py — added; +81/-0
- lambda-experimental/tests/test_snapshot_backup_restore.py — added; +156/-0
- pytest.ini — added; +2/-0

# ANEXA C — WORKFLOW-URI ȘI CAPTURI

- Lambda Experimental CI: run 48134468162, SHA 461016eadaedef5480b353ebbb3a7928c06ad051, FAILURE.
- Lambda Existing Install Updater Integration CI: run 48134468155, SHA 461016eadaedef5480b353ebbb3a7928c06ad051, SUCCESS.
- Artefact capturi: lambda-iphone-screenshots, ID 16200502731.
- Capturile CI sunt mock-uri; nu sunt capturi live și nu au fost adăugate în docs/audit.
- Nu există capturi reale de pe VPS în acest audit.

# ANEXA D — COMENZI EXECUTATE

Pe VPS: NICIUNA. Nu am acces SSH/remote shell și nu am executat comenzi în Elefant, Lambda PostgreSQL, AlohaScan, PM2, Nginx, firewall sau systemd.

Operații locale asupra artefactului CI:
- unzip -l /mnt/data/lambda-iphone-screenshots.zip
- unzip -oq /mnt/data/lambda-iphone-screenshots.zip -d /tmp/lambda-audit-shots
- find /tmp/lambda-audit-shots -maxdepth 2 -type f
- verificare dimensiuni PNG prin Python/Pillow.

Operații GitHub read-only:
- citire branch și SHA;
- citire tree recursiv;
- citire commit list filtrat lambda-experimental;
- compare între commitul de fundație și SHA auditat;
- citire fișiere de cod, SQL, systemd, scripturi, documentație și teste;
- citire workflow runs, jobs și logs;
- descărcare artefact CI.

Singura operație de scriere în repository după audit este acest fișier de raport. Nu s-au modificat cod, date, schema bazei, servicii, timere sau instalarea VPS.
