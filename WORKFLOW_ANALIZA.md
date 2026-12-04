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

### Etapa 0.5 — Controlul calității datelor

Înainte de calcule, verificăm pentru fiecare eveniment și pentru fiecare sursă statistică:
- identitatea exactă a echipelor, competiția, sezonul și `fixture_id`, acolo unde există;
- data și ora meciului, fusul orar și statutul actualizat al evenimentului;
- dacă meciurile istorice sunt încheiate și au scoruri confirmate;
- data/ora ultimei actualizări a sursei și dacă informația era disponibilă înainte de start;
- duplicate, scoruri lipsă, înregistrări contradictorii sau meciuri atribuite greșit;
- numărul real de partide eligibile față de numărul solicitat.

Atribuim calitatea datelor: **ridicată**, **medie**, **scăzută** sau **insuficientă**, cu motiv concret. Nu confundăm lipsa datelor cu un semnal sportiv negativ. Dacă o neconcordanță poate schimba concluzia, evenimentul rămâne în așteptare până la clarificare. Nu calculăm frecvențe pe date neverificate.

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

### Etapa 5.5 — Căutarea activă a argumentelor contra

După indicatorii favorabili, facem o verificare separată, deliberată, pentru a găsi motive care pot contrazice selecția:
- echipe fără gol marcat, în special serii recente și în eșantionul relevant;
- scădere recentă a producției ofensive față de eșantionul extins;
- adversar cu apărare solidă pe terenul relevant;
- mai multe rezultate 0-0 sau scoruri cu puține goluri în forma recentă ori H2H;
- absențe confirmate care afectează atacul sau schimbări tactice relevante;
- diferențe mari între competiții, nivelul adversarilor sau datele provenite din surse diferite.

Fiecare semnal trebuie legat de rezultate, date și eșantion. Îl clasificăm ca risc **major**, **moderat** sau **minor**, explicând efectul asupra verdictului. Nu îl transformăm automat într-un prag nou de eliminare.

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
- **Selectii.md**: registrul activ al analizelor pentru ziua/lotul curent; se golește numai când utilizatorul comandă închiderea rundei;
- **FINALE.md**: lista activă a meciurilor aprobate explicit de utilizator; rămâne neschimbată până la curățarea explicită.

Nu transferăm automat un meci în FINALE doar pentru că a primit un rating bun. Utilizatorul decide selecția finală. Nu arhivăm FINALE și nu o resetăm automat la schimbarea datei.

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

## 5. Evaluarea retrospectivă după meci

După ce evenimentul s-a încheiat:
1. înregistrăm scorul final și statutul confirmat;
2. stabilim rezultatul pieței: Over 0.5 câștigat (cel puțin un gol) sau pierdut (0-0);
3. păstrăm separat verdictul, argumentele, riscurile și calitatea datelor din analiza pre-meci;
4. comparăm ce s-a anticipat cu ce s-a întâmplat și notăm dacă riscul identificat s-a materializat;
5. clasificăm abaterea, când este posibil: eroare de date, eșantion insuficient, semnal interpretat greșit, eveniment imprevizibil sau rezultat compatibil cu riscul deja notat;
6. actualizăm centralizatorul de performanță fără să rescriem analiza inițială.

Urmărim rezultatele pe verdict, calitatea datelor, competiție și perioadă. Raportăm întotdeauna numărul de selecții și numărul de rezultate disponibile. O rată observată nu este probabilitate predictivă și nu validează singură metodologia.

## 6. Formatul rezultatului

Pentru fiecare lot, raportăm:
1. lista evenimentelor și ID-urile;
2. rezultatul filtrului inițial 5+5;
3. candidații pentru verificare extinsă;
4. calitatea datelor și eventualele neconcordanțe;
5. riscurile H2H și întâlnirile repetate din același an;
6. concluzia fiecărui meci;
7. clasamentul motivat;
8. situația evenimentelor neanalizate și motivul;
9. ce intră în Selectii.md și ce este aprobat pentru FINALE.

Folosește structura din `TEMPLATE_ANALIZA.md`.

## 7. Documentele de referință

- `README.md` — limitele repository-ului și regulile de colaborare.
- `WORKFLOW_ANALIZA.md` — ordinea operațională de lucru.
- `REGULAMENT_SELECTII.md` — criteriile metodologice și interpretarea lor.
- `TEMPLATE_ANALIZA.md` — formatul standard pentru evenimente și loturi.
- `Selectii.md` — registrul activ al analizelor pentru ziua/lotul curent.
- `FINALE.md` — lista activă a selecțiilor aprobate explicit.
- `coduri/` — instrumente SQL reutilizabile, read-only.

**Regula finală:** nicio partidă nu se pierde, nicio statistică nu se inventează și nicio concluzie nu este mai puternică decât datele care o susțin.


## 8. Închiderea unei zile și pregătirea următoarei

Această etapă se execută numai la cererea explicită a utilizatorului.

1. Înainte de curățare, afișăm clar că vor fi șterse conținutul activ din `FINALE.md` și registrul de analiză din `Selectii.md`.
2. Utilizatorul pornește acțiunea GitHub `Curăță ziua activă`, introduce data noii runde și confirmă exact textul solicitat de formular.
3. Acțiunea golește `FINALE.md` și `Selectii.md`, păstrând în ele doar șabloanele goale pentru noua zi.
4. Nu se creează fișiere de arhivă, copii, exporturi automate sau directoare cu zile vechi.
5. Regulile, metodologia, șabloanele, README-ul și codurile reutilizabile nu sunt atinse.
6. Dacă utilizatorul nu confirmă, nimic nu se șterge.

**FINALE nu se golește la schimbarea datei.** Data nouă poate fi introdusă în interfață, dar lista veche rămâne până la confirmarea expresă a curățării.
