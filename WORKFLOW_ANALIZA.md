# WORKFLOW DE ANALIZĂ — CARTELINHO

**Scop:** procedură operațională unică pentru orice listă de evenimente Over 0.5, de la 2 la 1.000+ de meciuri.

Acest document explică ordinea de lucru. Regulile statistice detaliate sunt în `REGULAMENT_SELECTII.md`; modelele de prezentare sunt în `TEMPLATE_ANALIZA.md`; interogările reutilizabile sunt în `coduri/`.

## 1. Principiul de bază

Obiectivul pieței este **Over 0.5 goluri în meci**: cel puțin un gol înscris de oricare dintre echipe. Nu confundăm această piață cu „ambele echipe marchează”.

Nu schimbăm filtrul de selecție doar pentru că un meci este celebru, are cote atractive sau pare spectaculos. Nu inventăm praguri, procente ori date. Orice informație indisponibilă este marcată ca atare.

## 2. Fluxul obligatoriu

### Etapa 0 — Primirea și organizarea listei

La primirea programului:
1. Păstrăm toate evenimentele primite; nu eliminăm meciuri fără motiv documentat.
2. Extragem pentru fiecare: data, ora, fusul orar dacă este cunoscut, competiția, gazda, oaspetele și ID-ul evenimentului dacă este furnizat.
3. Normalizăm numele fără a schimba identitatea echipelor.
4. Detectăm duplicatele după ID-ul evenimentului; dacă ID-ul lipsește, verificăm perechea echipe–competiție–dată.
5. Marcăm meciurile amânate, începute, terminate sau cu identitate incertă.
6. Dacă lipsesc ID-uri, le identificăm prin procedura din `coduri/identificare_iduri_echipe.txt` și confirmăm denumirea, competiția și echipa corectă.

**Regulă:** numărul de intrare trebuie să fie egal cu totalul evenimentelor unice clasificate la final: analizate, în așteptare sau excluse cu motiv.

### Etapa 1 — Filtrul inițial standard: 5 + 5

Pentru fiecare eveniment:
- ultimele 5 meciuri încheiate acasă ale gazdei;
- ultimele 5 meciuri încheiate în deplasare ale oaspetelui.

Pentru fiecare eșantion verificăm scorurile individuale, numărul efectiv de meciuri, golurile marcate/primite, meciurile cu/fără gol marcat și mediile. Nu confundăm „a marcat” cu „a primit gol”.

Aceasta este etapa de triere comparabilă pentru toate evenimentele. Dacă există mai puțin de 5 meciuri, folosim eșantionul real și marcăm limitarea.

### Etapa 2 — Verificarea extinsă a formei: 10 + 10

Pentru evenimentele care rămân candidate după filtrul inițial sau pe care utilizatorul cere să le aprofundăm:
- ultimele 10 meciuri acasă ale gazdei;
- ultimele 10 meciuri în deplasare ale oaspetelui.

Comparăm rezultatele cu etapa 1. Căutăm confirmarea tendinței sau contradicții. Eșantioanele de 5 și 10 sunt prezentate separat; nu le amestecăm și nu pretindem că sunt independente.

### Etapa 3 — Forma generală recentă

Verificăm ultimele 5 meciuri încheiate ale fiecărei echipe, indiferent de teren. Scopul este să identificăm schimbări recente, serii fără gol și diferențe față de forma specifică acasă/deplasare.

### Etapa 4 — H2H

Analizăm confruntările directe disponibile:
- total H2H și numărul Over 0.5 / 0-0;
- procentul empiric și dimensiunea eșantionului;
- data celei mai recente confruntări și vechimea istoricului;
- confruntările din anul calendaristic curent;
- dacă echipele s-au întâlnit de două sau mai multe ori în același an;
- dacă rezultatele recente repetă un tipar asemănător, în special rezultate 0-0 sau scoruri cu puține goluri.

**H2H este semnal de confirmare sau risc, nu filtru automat de eliminare.** Două rezultate asemănătoare în același an trebuie menționate explicit, dar interpretate în contextul formei actuale și al loturilor. Nu extrapolăm mecanic două meciuri la următorul.

### Etapa 5 — Context și date complementare

Verificăm, când există date fiabile și relevante:
- xG / xGA și ocazii create/concedate;
- absențe ofensive sau defensive confirmate;
- schimbări importante de lot/antrenor;
- context competițional care poate modifica abordarea;
- diferențe între competiții sau niveluri de adversari.

Acestea sunt completări, nu înlocuitori ai rezultatelor efective. Dacă lipsesc, nu penalizăm automat și nu inventăm valori.

### Etapa 6 — Sinteza fiecărui meci

Pentru fiecare eveniment redactăm:
1. argumentele pro;
2. riscurile și contradicțiile;
3. calitatea și mărimea eșantioanelor;
4. concluzia privind susținerea Over 0.5;
5. statutul: **favorabil**, **favorabil cu rezerve**, **neconcludent**, **slab susținut** sau **date insuficiente**.

Nu transformăm aceste etichete în probabilități matematice. Nu folosim un scor ponderat din 100 până când formula nu este definită, testată retrospectiv și validată.

### Etapa 7 — Clasament și selecție

Clasăm evenimentele după forța argumentelor și nivelul riscurilor, nu după reputație sau cote. Explicăm de ce un meci este înaintea altuia. Diferențele mici nu sunt prezentate ca diferențe matematice certe.

Lista preliminară și lista finală sunt distincte:
- **Selectii.md**: toate evenimentele analizate, datele și raționamentul, inclusiv cele nealese;
- **FINALE**: numai evenimentele aprobate pentru lista operațională a zilei.

Nu transferăm automat un meci în FINALE doar pentru că a primit un rating bun. Utilizatorul decide selecția finală.

## 3. Lucrul cu liste mari: 2–1.000+ evenimente

Procedura rămâne aceeași; se schimbă doar organizarea volumului.

- Pentru 2–10 evenimente: analiză individuală completă, într-un singur lot dacă încape clar.
- Pentru 11–50: loturi de lucru ordonate, cu registru central al tuturor evenimentelor.
- Pentru 51–200: loturi numerotate și progres raportat; nu repetăm analiza deja validată.
- Pentru 201–1.000+: procesare în loturi succesive, cu un registru master care păstrează ID-ul, stadiul, rezultatele filtrului inițial și decizia fiecărui eveniment.

Dimensiunea lotului se adaptează volumului de date și spațiului disponibil, nu schimbă metodologia. La fiecare lot se păstrează:
- numărul inițial;
- numărul procesat;
- numărul rămas;
- evenimentele cu date lipsă;
- duplicatele;
- candidații pentru etapa următoare;
- motivele excluderii sau amânării.

Nu declarăm analiza celor 1.000 de evenimente completă până când registrul nu reconciliază toate evenimentele primite.

## 4. Reguli de acuratețe

- Folosim numai meciuri încheiate și scoruri confirmate pentru statisticile istorice.
- Verificăm identitatea echipelor și ID-urile înainte de extragere.
- Ordonăm după dată descrescător și folosim un criteriu secundar stabil, de exemplu `fixture_id`.
- Verificăm scorurile individuale față de totaluri și medii.
- Nu amestecăm acasă cu deplasare în eșantionul specific.
- Nu prezentăm un eșantion mic ca eșantion complet.
- Nu numărăm de două ori același eveniment.
- Separăm datele observate, estimările și interpretarea.
- Nu folosim informații apărute după start pentru a justifica o evaluare pre-meci.
- Dacă două surse se contrazic, semnalăm conflictul și nu alegem arbitrar varianta convenabilă.

## 5. Formatul rezultatului

Pentru fiecare lot, raportăm:
1. lista evenimentelor și ID-urile;
2. rezultatul filtrului inițial 5+5;
3. candidații pentru verificare extinsă;
4. riscurile H2H și întâlnirile repetate din același an;
5. concluzia fiecărui meci;
6. clasamentul motivat;
7. situația evenimentelor neanalizate și motivul;
8. ce intră în Selectii.md și ce este aprobat pentru FINALE.

Folosește structura din `TEMPLATE_ANALIZA.md`.

## 6. Documentele de referință

- `README.md` — limitele repository-ului și regulile de colaborare.
- `WORKFLOW_ANALIZA.md` — ordinea operațională de lucru.
- `REGULAMENT_SELECTII.md` — criteriile metodologice și interpretarea lor.
- `TEMPLATE_ANALIZA.md` — formatul standard pentru evenimente și loturi.
- `Selectii.md` — registrul analizei concrete pentru o zi/lot.
- `FINALE` — lista operațională aprobată.
- `coduri/` — instrumente SQL reutilizabile, read-only.

**Regula finală:** nicio partidă nu se pierde, nicio statistică nu se inventează și nicio concluzie nu este mai puternică decât datele care o susțin.
