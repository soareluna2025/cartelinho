# MLS Lambda — contract de calcul

**Formula activă:** `mls-lambda-w20-p8-all-phases-v2`  
**Fereastră:** 20 meciuri relevante pe rol de teren. **Prior:** 8.  
**Promovare automată:** dezactivată. Formula activă rămâne W20/P8 până la o decizie manuală.

## Date și identitate

- Sursa istorică: schema izolată `usa_mls.matches`, `league_id = 253`, statusuri încheiate `FT`, `AET`, `PEN`; faza competiției nu este criteriu de excludere.
- Identitatea echipelor este exclusiv `home_team_id` / `away_team_id`; numele sunt doar pentru afișare.
- Se folosesc golurile stocate în `home_goals` și `away_goals`; golurile din departajarea la penalty-uri nu sunt incluse.
- Nicio competiție externă, sursă oficială MLS sau apel direct API-Football nu este utilizat.
- Istoricul este citit numai cu `cartelinho_reader`, în tranzacții PostgreSQL read-only.

## Netezire și Lambda

Pentru fiecare echipă și rol de teren, rata netezită este:

`R = (G + 8 * mu) / (n + 8)`

unde `G` este suma golurilor din ultimele maximum 20 de meciuri relevante, `n` este numărul acelor meciuri, iar `mu` este media MLS corespunzătoare rolului de teren calculată din meciurile anterioare.

Lambda echipă:

`Lambda_team = (R_home_scored + R_away_scored) / 2`

Pentru un meci, se păstrează formula existentă bazată pe atacul echipei și golurile primite de adversar în rolul de teren corespunzător:

`lambda_home = mu_home * (R_home_scored / mu_home) * (R_away_conceded / mu_home)`

`lambda_away = mu_away * (R_away_scored / mu_away) * (R_home_conceded / mu_away)`

`lambda_total = lambda_home + lambda_away`

Primele 30 de meciuri MLS sunt perioada de încălzire pentru media ligii. Fiecare componentă relevantă trebuie să aibă minimum 3 observații. Dacă istoricul nu este suficient, interfața afișează `—`, nu o valoare estimată artificial.

## Cronologie fără scurgeri de date

- Fiecare meci istoric este calculat numai cu meciuri din zile calendaristice UTC strict anterioare.
- Meciurile din aceeași zi folosesc aceeași stare istorică. Scorurile zilei intră în istoric numai după calcularea întregului grup.
- Pentru un meci programat se folosesc toate rezultatele MLS încheiate înaintea zilei UTC a acelui meci, indiferent de fază.
- Lambda retroactivă pentru meciurile jucate este păstrată separat de snapshot-urile pre-meci.

## Evaluare

Metrică: Poisson deviance medie pe ambele echipe ale fiecărui meci:

`D(y, mu) = 2 * (y * ln(y / mu) - (y - mu))`

Pentru `y = 0`, termenul `y * ln(y / mu)` este zero. Valoarea mai mică este mai bună. Rezultatul motorului este comparat cu reperul simplu al mediei golurilor gazdelor și oaspeților MLS, calculat la momentul fiecărui meci. Raportul include ambele valori și diferența procentuală.

Evaluarea cronologică pe istoricul disponibil este diagnostic intern, nu validare independentă. Nicio candidată nu schimbă formula activă automat.

## Meciuri programate și snapshot-uri

- Programul provine exclusiv din `public.fixtures`, pentru cel mai nou sezon MLS disponibil în `standings`.
- Se afișează următoarele 3 meciuri cu `match_date > NOW()`, ora convertită în `Europe/Berlin`.
- Un snapshot este creat înainte de start în directorul Lambda `data/mls-usa/lambda/scheduled/<fixture_id>.json`.
- Snapshot-ul se poate actualiza cât timp meciul este încă în viitor. După start, nu se recalculează și nu se modifică.
- Calculele retroactive rămân în `data/mls-usa/lambda/historical/`, separat de snapshot-urile programate.
- Dacă programul nu poate fi citit sau nu există meciuri, UI afișează exact: **Programul nu este disponibil încă**.

## Limitări și interdicții

Nu se afișează ponturi, cote, predicții de rezultat sau recomandări. Nu se inventează date. Nu se execută scrieri sau DDL în baza `elefant`; singurele scrieri sunt fișierele de date din proiectul Lambda.
