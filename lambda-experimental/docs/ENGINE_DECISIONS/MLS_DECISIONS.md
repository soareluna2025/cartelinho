# Lambda MLS — reguli curente de proiect

Acest document înlocuiește deciziile MLS anterioare care contrazic regulile de
mai jos.

## Scop
Lambda este un produs construit în jurul unor motoare independente pe
campionat. Obiectivul fiecărui motor este să apropie valoarea Lambda de
realitatea observată prin date, calcul, verificare și învățare. MLS este primul
campionat.

## Interfața din etapa curentă
- Ecran de intrare: `Λ LAMBDA`.
- Alegerea campionatului: Major League Soccer (MLS).
- MLS: Lambda total `—`, apoi MLS Vest, MLS Est și MLS Cup.
- Clasamentele Vest/Est respectă ordinea reală din sursa de date verificată.
- MLS Cup este afișat vertical: Vest, Finală, Est, inclusiv seriile și scorurile
  numai când acestea sunt susținute de date reale.
- Pagina echipei afișează numele, Lambda `—` și ultimele cinci meciuri
  încheiate, cu datele disponibile.
- Nicio formulă, învățare sau valoare calculată nu se afișează în această etapă.

## Surse și limite
1. Singura bază permisă este PostgreSQL `elefant`, prin rolul
   `cartelinho_reader`, cu parola citită din
   `/opt/lambda-experimental/.pgpass`.
2. Accesul la bază este exclusiv SELECT, într-o tranzacție read-only.
3. Sunt permise numai tabelele necesare din baza existentă, după verificarea
   schemei reale.
4. Este interzisă utilizarea site-ului oficial MLS, a domeniilor sale,
   subdomeniilor, API-urilor sau a datelor obținute anterior din aceste surse.
5. Nu se fac apeluri directe API-Football. Datele noi pot ajunge în baza
   existentă prin fluxurile AlohaScan, care rămân nemodificate.
6. Nu se inventează echipe, poziții, scoruri, serii sau date. Câmpurile lipsă
   sunt reprezentate prin `—`.
7. Nu se comit parole, credențiale, IP-uri sau stringuri private de conectare.

## Izolare
- Lambda rămâne separat de AlohaScan.
- Nu se modifică repository-ul, procesele, PM2, cron, Nginx, firewall-ul sau
  serviciile AlohaScan.
- Fiecare campionat va avea propriul modul în structura multi-league.
- Nu se amestecă date, parametri sau rezultate între campionate.

## Starea motorului
Codul motorului MLS existent poate rămâne în repository ca material pentru
etape viitoare. În etapa actuală nu se execută și nu se expun rezultatele lui.
