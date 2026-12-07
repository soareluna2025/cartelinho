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
