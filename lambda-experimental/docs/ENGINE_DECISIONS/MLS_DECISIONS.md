# Lambda Experimental — decizii MLS

**Contractul de implementare curent (2026-12-07) înlocuiește orice prevedere mai veche din acest document sau din documentele MLS care intră în contradicție cu el.**

## Scop și izolare

Lambda este un motor matematic independent, nu un sistem de ponturi, cote, predicții de rezultat sau recomandări. Proiectul rămâne separat în `lambda-experimental/`. AlohaScan, repo-ul său, procesele, cron, Nginx, firewall-ul, porturile, serviciile și configurațiile sale nu sunt atinse.

## Surse permise și acces

1. Istoricul MLS se citește din `elefant.public.fixtures_history`, numai cu `cartelinho_reader`, prin fișierul protejat `/opt/lambda-experimental/.pgpass`.
2. Programul viitor se citește din `elefant.public.fixtures`; clasamentul și siglele se citesc din `elefant.public.standings`.
3. În baza `elefant` sunt permise exclusiv SELECT-uri în tranzacții read-only. Sunt interzise INSERT, UPDATE, DELETE, UPSERT, TRUNCATE, DDL, migrații și GRANT.
4. Nu se fac apeluri directe API-Football. Nu se utilizează site-ul, domeniile, API-urile sau datele provenite de la sursele oficiale MLS.
5. Nu se citesc credențiale AlohaScan, variabile POSTGRES_URL sau credențiale din PM2. Nicio parolă, cheie, IP sau string privat de conectare nu intră în repository.
6. Dacă SELECT pe `fixtures` este refuzat, aplicația rămâne funcțională pentru clasament și istoric și afișează „Programul nu este disponibil încă”. Orice GRANT minim este propus utilizatorului, nu executat de Lambda.

## Identitate, sezon și fusuri orare

- Echipele sunt identificate prin `team_id`; numele sunt numai pentru afișare.
- Sezonul este cel mai nou disponibil în `standings`, nu o constantă codificată.
- Conferințele sunt exact `Western Conference` și `Eastern Conference`, sortate după `rank`.
- Meciurile programate sunt următoarele 3 meciuri MLS cu `match_date > NOW()`, ora `Europe/Berlin`.
- Meciurile jucate sunt numai status FT, data `America/New_York`.
- Siglele echipelor provin din `standings.team_logo`, legate prin `team_id`, fără cercuri sau fundal și cu dimensiune uniformă.

## Motorul MLS

- Intrare: `fixtures_history`, `league_id = 253`, `status_short = 'FT'`, cu ID-urile echipelor și golurile reale.
- Formula activă: fereastră 20, prior 8.
- Lambda echipă: media dintre rata netezită de goluri marcate acasă și rata netezită de goluri marcate în deplasare.
- Lambda meci: formula existentă atac/defensivă, calculată exclusiv cu meciuri din zile calendaristice UTC strict anterioare. Meciurile aceleiași zile nu se influențează reciproc.
- Lambda total MLS: media golurilor gazdelor plus media golurilor oaspeților în cel mai nou sezon disponibil.
- Evaluare: Poisson deviance, comparată cu reperul mediei ligii. MAE nu este metrica de selecție.
- Nu există promovare automată. Formula W20/P8 rămâne activă; candidatele nu o pot înlocui automat.
- Istoricul insuficient este afișat ca `—`.

## Snapshot-uri și separarea istoricului

- Lambda pentru meciurile programate este calculată și actualizată cât timp meciul este încă în viitor; după kickoff, fișierul per fixture devine imuabil.
- Snapshot-ul existent nu se suprascrie și nu se recalculează după start.
- Lambda calculată retroactiv pentru meciurile jucate este stocată separat de snapshot-urile pre-meci.
- Datele din macheta HTML sunt doar exemplificative; nicio cifră, echipă, dată sau partidă fictivă nu este folosită în aplicație.

## Interfață

Ecranul 1 reproduce intrarea Λ LAMBDA din machetă. Ecranul 2 are un singur card MLS. Ecranul 3 afișează Lambda total MLS, MLS Vest și MLS Est; fără Cupă. Ecranul echipei afișează sigla și Lambda echipei, „Următoarele 3 meciuri”, apoi „Ultimele 5 meciuri”. Nu se afișează ponturi, cote sau recomandări.

## Server și operațiuni

Orice instalare sau pornire de serviciu se face numai prin scriptul dedicat proiectului Lambda, cu utilizator fără root, limite systemd și portul 8502. Firewall-ul rămâne nemodificat. Scriptul de revenire păstrează versiunea anterioară. Nu se instalează, activează sau pornește nimic pe server fără aprobarea explicită a utilizatorului.


---

## 5. Decizii noi — promptul de implementare LAMBDA (2026-12-07)

Această secțiune adaugă cerințele explicite din promptul de implementare din 2026-12-07. Regulile istorice de mai sus rămân păstrate. În caz de contradicție, se aplică numai modificarea explicită de mai jos, nu o înlocuire generală a documentului.

### 5.1. Baza proprie și izolarea datelor

- Se creează baza PostgreSQL separată `lambda` și rolul propriu `lambda_app`, cu limită de conexiuni și parolă generată pe server, fără afișarea parolei și fără includerea ei în repository.
- `elefant` rămâne sursă strict read-only, accesată numai cu `cartelinho_reader`. Sunt interzise orice scrieri, DDL, migrații, GRANT/REVOKE sau schimbări de ACL în `elefant`.
- Datele permise se COPIAZĂ din `elefant` în `lambda`: SELECT în sursă și INSERT în baza proprie. Nu se mută și nu se șterg date din sursă.
- Pot fi copiate numai tabelele permise explicit în prompt: `fixtures`, `fixtures_history`, `standings`, `teams`, `leagues`, `venues`, `match_stats`, `match_events`, `player_stats`, `players_season`, `squads`, `injuries`, `teams_stats`, `league_stats`. Nu se copiază predicții, modele, cote sau setări Aloha.
- Pentru drepturi SELECT lipsă se pregătește un singur bloc GRANT pentru revizuire; nu se execută în `elefant`.
- Înainte de a continua configurarea bazei proprii, se verifică efectiv dacă `lambda_app` poate scrie în `elefant`, inclusiv prin privilegiile moștenite de la `PUBLIC`. Dacă există orice cale de scriere, lucrul la Etapa 2 se oprește și problema se raportează. Nu se repară prin modificarea ACL-urilor din `elefant`.
- Aplicația citește exclusiv din `lambda`. Procesul de sincronizare este separat de identitatea aplicației.
- Schemele inițiale sunt `common` (țări, campionate, echipe, surse) și `usa_mls` (date brute per sursă, meciuri normalizate, xG, clasament, program, Lambda pre-meci, rezultate de test și jurnal de sincronizare). Fiecare campionat ulterior primește schema și motorul propriu.
- Sincronizarea zilnică este idempotentă, fără dubluri, programată după actualizarea sursei. Predicțiile pre-meci și snapshot-urile se păstrează; după startul meciului nu mai pot fi modificate.
- Se migrează datele și snapshot-urile existente. Istoricul unei echipe din altă ligă poate fi consultat numai read-only la promovare/retrogradare.
- Scripturile de actualizare și revenire funcționează peste instalarea existentă. Backup-ul bazei `lambda` este zilnic, iar datele persistente se păstrează în afara directoarelor de release.
- În această etapă se construiește numai MLS; Italia și alte ligi nu se adaugă.

### 5.2. Interfața MLS

- Ecranul principal este `Λ LAMBDA`, cu carduri pe țară extensibile și retractabile la apăsare.
- Pentru SUA se afișează Major League Soccer, MLS Vest și MLS Est, cu siglele și valorile cerute în promptul de implementare.
- Clasamentul afișează poziția, sigla, echipa și Lambda.
- Pagina echipei afișează Lambda echipei, următoarele 3 meciuri și ultimele 5.
- Siglele sunt obligatorii, fără cerc/fundal și la dimensiune uniformă. Se copiază din `teams.logo`, `leagues.logo` și `leagues.flag` din sursa permisă; se verifică toate cele 30 de echipe. Siglele lipsă se raportează, nu se inventează.
- Se păstrează stilul vizual existent. Nicio valoare demonstrativă din machete nu este prezentată ca dată reală.

### 5.3. Bancul de test și formula

- Evaluarea se face cronologic, separat pentru 2024, 2025 și 2026, fără informații din viitor.
- Metrica de selecție este Poisson deviance. Reperul fiecărui meci este media ligii din ultimele 12 luni anterioare acelui meci.
- Parametrii se aleg exclusiv din date anterioare sezonului evaluat. Rapoartele includ incertitudinea.
- Formula activă nu se schimbă automat. Se testează întâi golurile (recență, forța adversarului, prudență la eșantion mic, reportare între sezoane), apoi separat xG din `match_stats` (2023+) și ASA, apoi factorii de acasă, altitudine, distanță și odihnă.
- Pentru stadioane se caută mai întâi `teams.venue_id` și `venues`.
- Un factor rămâne numai dacă îmbunătățește rezultatele măsurate. O formulă candidată trebuie să bată reperul în toate cele trei sezoane. Activarea oricărei formule noi necesită aprobarea explicită a utilizatorului.
- Sistemul poate și trebuie să raporteze că nicio candidată nu îmbunătățește reperul.

### 5.4. Sezonul 2027

- Se verifică din date etichetele și structura sezoanelor; nu se codifică ani sau formate fixe.
- Se testează compatibilitatea cu sezonul scurt februarie–mai 2027 (14 meciuri de conferință și playoff), urmat de sezonul 2027–28 din iulie.
- MLS trebuie pregătit înainte de februarie 2027.

### 5.5. Control, documentare și livrare

- La fiecare push pe ramura de lucru, GitHub Actions rulează teste pe Python 3.10 și PostgreSQL real.
- Verificările automate trebuie să detecteze surse MLS oficiale interzise, operații de scriere asupra bazei `elefant` și secrete în repository.
- Testele CI includ capturi la lățime iPhone.
- După fiecare etapă se recitește diff-ul, se rulează testele, se corectează, se face commit și se raportează rezultatul. Testele roșii împiedică declararea etapei ca finalizată; verificările neefectuate sunt marcate „neverificat”.
- Ramurile de lucru pornesc din `feat/lambda-mls-complete`. Nu se face merge în `main`.
- Livrarea finală cere aplicație actualizată și verificată pe server, sincronizare și backup funcționale, sigle validate, rezultate ale bancului de test prezentate și confirmarea că AlohaScan a rămas neatins.
