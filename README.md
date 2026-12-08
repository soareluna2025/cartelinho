# CARTELINHO — REGULI, METODOLOGIE ȘI BAZA DE DATE

## 1. Regula de acces și limitele de lucru

- Cartelinho este singurul repository în care pot citi, crea, modifica, reorganiza sau șterge conținut, în baza permisiunii generale acordate de utilizator.
- Nu accesez niciun alt repository GitHub fără confirmarea clară și explicită a utilizatorului, dată înainte de acces. Confirmarea de citire nu permite modificări.
- Permisiunea pentru Cartelinho poate include acces la VPS-ul Vultr numai prin releul SSH dedicat, documentat în `ops/vultr-readonly-relay/README.md`, inițial strict read-only și limitat prin Tailscale + cheie SSH cu comandă forțată.
- Releul poate executa numai comenzile read-only explicit permise de wrapper-ul instalat pe VPS; nu oferă shell interactiv, forwarding generic, acces root sau comenzi arbitrare.
- Comenzile de bootstrap sau schimbările de configurare pe VPS se execută de utilizator prin Termius, una câte una, după explicație și aprobare. Releul read-only nu înlocuiește această aprobare pentru modificări.
- Pentru analiza bazei de date folosim implicit numai SQL de citire (`SELECT`). Orice scriere sau modificare necesită cerere și aprobare explicită separată.
- Nu includ parole, connection string-uri, tokenuri sau alte secrete în acest document ori în comenzile oferite.

## 2. Scopul analizei

Piața urmărită este **Over 0.5 goluri în meci**: trebuie să se marcheze cel puțin un gol de către oricare dintre echipe. Nu este piața „ambele echipe marchează”.

Toate meciurile propuse de utilizator trebuie contabilizate. Niciun eveniment nu este considerat analizat dacă nu a fost verificat efectiv. Nu inventăm date, nu completăm artificial eșantioane și nu favorizăm echipe cunoscute, ligi populare sau cote atractive.

## 3. Metodologia de selecție

### 3.1. Identificarea și verificarea datelor

Pentru fiecare eveniment confirmăm, când sunt disponibile:
- `fixture_id`;
- numele și `team_id` pentru gazdă și oaspete;
- competiția și `league_id`;
- data, ora și fusul orar;
- statutul evenimentului.

Verificăm echipele cu nume apropiate, inclusiv rezerve, U21/U19 și formații feminine. Nu ghicim ID-uri. Detectăm duplicatele după ID-ul meciului; dacă lipsește, după echipe, competiție și dată.

Controlul calității include identitatea, sezonul, statutul meciurilor istorice, scorurile, actualizarea sursei, duplicatele, valorile lipsă și volumul real al eșantionului. Fiecare analiză primește o calitate a datelor:
- **Ridicată** — datele esențiale sunt confirmate și coerente.
- **Medie** — există limitări minore, declarate.
- **Scăzută** — lipsesc date relevante sau există neconcordanțe.
- **Insuficientă** — identitatea ori datele esențiale nu pot fi confirmate; nu formulăm verdict ferm.

Lipsa unei statistici complementare nu este automat un argument sportiv contra. Conflictele dintre surse rămân vizibile. Pentru evaluarea pre-meci nu folosim informații apărute după start.

### 3.2. Extragerea standard 10+10 — o singură căutare

Pentru fiecare meci, extragem:
- ultimele 10 meciuri încheiate **acasă** ale gazdei;
- ultimele 10 meciuri încheiate **în deplasare** ale oaspetelui.

Aceasta este căutarea standard. Nu executăm separat o căutare pentru ultimele 5, deoarece ultimele 5 sunt deja incluse în setul de 10.

Pentru fiecare echipă calculăm din aceleași 10 rezultate:
- indicatorii pentru ultimele 5 meciuri;
- indicatorii pentru toate ultimele 10 meciuri;
- numărul real de meciuri disponibile;
- scorurile individuale și datele;
- golurile marcate și primite;
- meciurile cu/fără gol marcat;
- meciurile cu/fără gol primit;
- media golurilor marcate și primite;
- frecvența marcării și frecvența primirii.

Frecvența de marcare = meciuri în care echipa a marcat cel puțin un gol / meciuri analizate × 100.
Frecvența de primire = meciuri în care echipa a primit cel puțin un gol / meciuri analizate × 100.

Nu confundăm marcarea cu primirea unui gol. Dacă sunt disponibile mai puțin de 10 meciuri eligibile, raportăm eșantionul real. Dacă sunt disponibile între 5 și 9, calculăm separat indicatorii pentru ultimele 5 și pentru întregul eșantion disponibil. Dacă sunt mai puțin de 5, raportăm doar eșantionul disponibil și semnalăm limita.

### 3.3. Compararea formei pe 5 și 10 meciuri

Comparația se face în interiorul aceleiași extrageri de 10 meciuri:
- ultimele 5 arată forma foarte recentă;
- toate cele 10 oferă o perspectivă mai amplă.

Cele două intervale se raportează separat, nu se adună și nu sunt tratate ca eșantioane independente. O diferență mare între forma scurtă și cea extinsă trebuie explicată. Nu este necesară o a doua interogare SQL pentru intervalul de 5 meciuri.

### 3.4. Forma generală recentă

Verificăm ultimele 5 meciuri încheiate ale fiecărei echipe, indiferent de teren. Notăm scorurile, golurile marcate, meciurile fără gol și eventualele serii sau schimbări de formă.

### 3.5. Confruntările directe — H2H

Analizăm toate confruntările directe disponibile și raportăm:
- numărul total de meciuri;
- numărul cu cel puțin un gol și numărul de 0-0;
- frecvența empirică Over 0.5 și mărimea eșantionului;
- cea mai recentă confruntare și vechimea istoricului;
- întâlnirile din anul calendaristic curent, cu date și scoruri.

Dacă echipele s-au întâlnit de cel puțin două ori în același an, verificăm explicit dacă rezultatele repetă un tipar asemănător, în special 0-0 sau scoruri cu puține goluri. Comparăm semnalul cu forma actuală 5+5 și 10+10.

**H2H este un semnal complementar, nu o regulă automată de eliminare.** Două rezultate asemănătoare merită atenție, dar nu demonstrează că următorul meci se va repeta. Orice procent H2H este însoțit de numărul confruntărilor.

### 3.6. Context și date complementare

Când există informații fiabile și comparabile, verificăm xG/xGA, ocazii, absențe confirmate, schimbări importante de lot/antrenor și context competițional. Aceste date completează rezultatele efective, nu le înlocuiesc. Dacă lipsesc, le marcăm indisponibile.

### 3.7. Căutarea activă a argumentelor contra

Nu ne oprim la indicatorii favorabili. Verificăm:
- echipe fără gol marcat în mai multe meciuri recente;
- deteriorarea atacului în ultimele 5 față de ultimele 10;
- adversar cu apărare solidă pe terenul relevant;
- serii recente de 0-0 sau H2H repetat cu puține goluri;
- absențe ofensive confirmate ori schimbări tactice relevante;
- contradicții între eșantioane, competiții sau surse.

Pentru fiecare risc notăm dovada concretă, eșantionul, severitatea (**majoră / moderată / minoră**) și impactul asupra verdictului. Riscurile nu devin automat praguri noi de eliminare.

Semnale de atenție deja definite:
- o echipă nu a marcat în cel puțin 3 din ultimele 5 meciuri relevante;
- frecvența de marcare este sub 60% în eșantionul relevant de 10;
- există o scădere clară în ultimele 5 față de cele 10;
- H2H recent include 0-0 sau repetă un tipar cu puține goluri;
- atacul ambelor echipe este slab în eșantioanele relevante;
- eșantioanele sunt insuficiente, datele sunt contradictorii sau există absențe ofensive importante confirmate.

Acestea sunt semnale de analizat, nu eliminări automate.

### 3.8. Verdict și nivel de susținere

Fiecare eveniment primește un verdict:
- **Favorabil** — indicatorii principali susțin Over 0.5, iar riscurile sunt limitate.
- **Favorabil cu rezerve** — există susținere, dar și un risc concret.
- **Neconcludent** — indicatorii sunt amestecați sau datele insuficiente.
- **Slab susținut** — argumente insuficiente ori riscuri importante.
- **Date insuficiente** — identitatea, scorurile sau eșantionul nu permit evaluarea responsabilă.

În lista finală folosim niveluri calitative:
- **FOARTE BUN** — susținere statistică solidă;
- **BUN** — argumente favorabile, cu unele rezerve;
- **MODERAT** — semnale mixte sau riscuri vizibile;
- **SLAB** — susținere insuficientă.

Nivelurile descriu calitatea susținerii și riscurile. Nu sunt probabilități matematice și nu garantează un gol. Nu le atribuim automat doar prin conversia unui scor sau a unei frecvențe.

Frecvențele istorice sunt **empirice** și se raportează împreună cu numărul de meciuri. Estimările euristice se etichetează drept orientative. Probabilități predictive se pot afirma numai pentru un model definit, testat retrospectiv și validat pe date separate. Nu există un punctaj ponderat din 100 aprobat; nu îl folosim până când formula nu este definită, testată și validată.

### 3.9. Clasament și selecția finală

Clasăm meciurile după forța argumentelor și nivelul riscurilor, nu după reputație sau cote. Explicăm diferențele importante și nu prezentăm diferențe mici ca certitudini matematice.

**Decizia finală aparține exclusiv utilizatorului.** Un verdict favorabil, un nivel bun sau poziția în clasament nu înseamnă aprobare automată. În `FINALE.md` intră numai meciurile pe care utilizatorul le confirmă explicit.

### 3.10. Liste mari

Metodologia este aceeași pentru 2 până la peste 1.000 de meciuri. Procesăm în loturi succesive când volumul o cere. Păstrăm numărul primit, duplicatele, analizatele, cele în așteptare, cele excluse și candidații. Nu declarăm lotul complet până când toate intrările nu sunt reconciliate.

### 3.11. Evaluarea post-meci

După încheiere, verificăm scorul final și notăm separat:
- rezultatul Over 0.5: câștigat dacă există cel puțin un gol, pierdut la 0-0;
- dacă riscul principal s-a materializat;
- ce a anticipat corect analiza și ce a contrazis-o;
- cauza probabilă a diferenței: date, eșantion, interpretare, eveniment imprevizibil sau risc deja identificat.

Nu rescriem analiza și verdictul pre-meci. Rapoartele de performanță includ întotdeauna numitorul și separă rezultatele după verdict, calitatea datelor, competiție și perioadă numai când există eșantion suficient. O rată observată nu este probabilitate predictivă.

## 4. Baza de date analizată prin Termius

### 4.1. Context tehnic cunoscut

- Serverul VPS este accesat de utilizator prin aplicația Termius.
- Directorul aplicației inspectate: `/root/scannerv2`.
- Baza PostgreSQL: `elefant`.
- Versiune observată la inspecție: PostgreSQL 14.24 pe Ubuntu 22.04.
- Aplicația Node.js folosește pachetul `pg`; pool-ul este definit în `api/db.js`.
- Aceste detalii descriu structura cunoscută la ultima inspecție, nu garantează că serverul sau schema nu s-au schimbat ulterior.

### 4.2. Tabele cunoscute și rolul lor

| Tabel | Rol în analiză |
|---|---|
| `fixtures` | Programul curent și evenimente viitoare; fixture, ligă, sezon, echipe, dată, statut și scor când este disponibil |
| `fixtures_history` | Istoricul meciurilor și rezultatelor; ID-uri, echipe, scoruri, dată, competiție și statut |
| `teams` | Dicționarul echipelor și identificatorii lor |
| `leagues` | Competiții, țări, nivel și fus orar |
| `form_stats` | Indicatori de formă pe echipă, competiție și sezon |
| `h2h` | Înregistrări ale confruntărilor directe |
| `teams_stats` | Statistici agregate ale echipelor pe competiție/sezon, inclusiv acasă/deplasare |
| `match_stats` | Statistici la nivel de meci și echipă, precum șuturi, posesie, cornere și xG, dacă sunt disponibile |
| `odds` | Cote pe eveniment, bookmaker și piață |
| `predictions` | Predicții și indicatori calculați de sistem |
| `prematch_data` | Date pre-meci asociate prin `fixture_id`, `stage` și `data_type` |

Pot exista și alte tabele. Aceasta este harta tabelelor cunoscute, nu o inventariere exhaustivă a întregii scheme.

### 4.3. Chei și relații de lucru

- `fixture_id` identifică meciul.
- `team_id` identifică echipa.
- `league_id` identifică competiția.
- Pentru istoricul unei echipe, căutăm în `fixtures_history` atât în `home_team_id`, cât și în `away_team_id`.
- Pentru meciurile de acasă filtrăm `home_team_id`; pentru deplasare filtrăm `away_team_id`.
- Pentru H2H căutăm perechea în ambele ordini: A acasă cu B oaspete și B acasă cu A oaspete.
- La ultima inspecție nu au fost identificate constrângeri FOREIGN KEY declarate pentru setul principal de tabele verificat. JOIN-urile trebuie validate explicit; nu presupunem integritate referențială automată.
- Preferăm JOIN-uri prin ID-uri, nu doar prin nume. Verificăm dacă JOIN-ul multiplică rândurile și dacă agregarea păstrează granularitatea corectă.

### 4.4. Traseul datelor pentru analiza noastră

1. Programul zilei și evenimentele viitoare: pornim din `fixtures`.
2. Identitatea echipelor: verificăm `teams` și ID-urile.
3. Competiția: verificăm `leagues` prin `league_id`.
4. Forma istorică 5+5, 10+10 și ultimele 5 generale: extragem din `fixtures_history`.
5. H2H: verificăm perechea în `fixtures_history`; tabelul `h2h` poate fi complementar după verificarea actualizării și structurii sale.
6. Indicatori agregați: consultăm `form_stats` și `teams_stats`, verificând sezonul, competiția și actualizarea.
7. Statistici de meci: consultăm `match_stats`, asociind prin `fixture_id` și `team_id`.
8. Context pre-meci: consultăm `prematch_data`, verificând `stage`, `data_type` și momentul colectării.
9. Cotele și predicțiile: `odds` și `predictions` se folosesc numai când sunt relevante și se separă de rezultatele istorice observate.

### 4.5. Reguli pentru extragerea istoricului

- Pentru istoricul principal includem meciurile `FT` și `PEN` numai când scorul final este completat; excludem `AWD`, deoarece scorul poate fi atribuit administrativ.
- Extragerea standard este 10 acasă pentru gazdă și 10 deplasare pentru oaspete; din aceleași rezultate calculăm separat indicatorii pentru ultimele 5 și pentru toate cele 10.
- Nu executăm interogări separate pentru 5 și 10 în analiza acasă/deplasare.
- Forma generală folosește ultimele 5 apariții ale fiecărei echipe, indiferent de teren.
- Eșantioanele rămân separate și se ordonează după dată descrescător; la egalitate folosim un criteriu stabil precum `fixture_id`.
- Dacă sunt disponibile mai puține meciuri, raportăm numărul real.
- Afișăm scorurile individuale, adversarul, data, competiția și terenul pentru verificare.
- Verificăm duplicatele, valorile NULL, statutul și concordanța dintre scoruri, totaluri și medii.
- Estimările de număr de rânduri din catalogul PostgreSQL nu sunt numărători exacte.


### 4.6. Biblioteca de comenzi SQL reutilizabile

Comenzile de mai jos sunt construite și testate în consola PostgreSQL a bazei `elefant`. Se execută după conectarea la PostgreSQL, nu direct la promptul shell Linux. Fiecare comandă este read-only. Înlocuim valorile exemplificative cu ID-urile confirmate pentru echipele analizate.

**SQL-00 — Inspectarea coloanelor tabelelor principale**  
Stare: executată. A confirmat structura coloanelor din `fixtures_history`, `teams` și `leagues`.

```sql
SELECT table_name, ordinal_position, column_name, data_type FROM information_schema.columns WHERE table_schema = 'public' AND table_name IN ('fixtures_history','teams','leagues') ORDER BY table_name, ordinal_position;
```

**SQL-01 — Căutarea echipei și identificarea ID-ului**  
Stare: testată cu Barcelona; ID-ul echipei principale a fost confirmat ca `529`. Înlocuim textul Barcelona cu numele căutat și verificăm echipele cu nume asemănătoare înainte de a folosi un ID.

```sql
SELECT team_id, name, country FROM public.teams WHERE name ILIKE '%Barcelona%' ORDER BY name;
```

**SQL-02 — Ultimele 10 meciuri acasă și indicatorii pentru ultimele 5/10**  
Stare: testată cu Barcelona, ID `529`; au fost returnate 10 meciuri, cu 5/5 Over 0.5 în ultimele 5 și 10/10 în ultimele 10. Înlocuim `529` cu ID-ul confirmat al gazdei analizate.

```sql
WITH ultimele AS (SELECT fixture_id, match_date, home_team_name, away_team_name, home_goals, away_goals, ROW_NUMBER() OVER (ORDER BY match_date DESC, fixture_id DESC) AS nr FROM public.fixtures_history WHERE home_team_id = 529 AND status_short IN ('FT','PEN') AND home_goals IS NOT NULL AND away_goals IS NOT NULL ORDER BY match_date DESC, fixture_id DESC LIMIT 10) SELECT nr, match_date, home_team_name, away_team_name, home_goals, away_goals, CASE WHEN home_goals + away_goals > 0 THEN 'OVER 0.5' ELSE '0-0' END AS rezultat, COUNT(*) FILTER (WHERE nr <= 5) OVER () AS meciuri_ultimele_5, COUNT(*) FILTER (WHERE nr <= 5 AND home_goals + away_goals > 0) OVER () AS over05_ultimele_5, COUNT(*) OVER () AS meciuri_ultimele_10, COUNT(*) FILTER (WHERE home_goals + away_goals > 0) OVER () AS over05_ultimele_10 FROM ultimele ORDER BY nr;
```

Notă: numărătorile pentru intervalele 5 și 10 sunt repetate pe fiecare rând pentru a rămâne vizibile alături de rezultate. Procentul empiric se calculează ca `over05 / meciuri × 100`. Dacă sunt mai puțin de 10 meciuri eligibile, interogarea returnează eșantionul disponibil; numitorul afișat arată volumul real.


**SQL-03 — Ultimele 10 meciuri în deplasare și indicatorii pentru ultimele 5/10**  
Stare: testată cu Barcelona, ID `529`; au fost returnate 10 meciuri, cu 5/5 Over 0.5 în ultimele 5 și 10/10 în ultimele 10. Înlocuim `529` cu ID-ul confirmat al echipei oaspete analizate.

```sql
WITH ultimele AS (SELECT fixture_id, match_date, home_team_name, away_team_name, home_goals, away_goals, ROW_NUMBER() OVER (ORDER BY match_date DESC, fixture_id DESC) AS nr FROM public.fixtures_history WHERE away_team_id = 529 AND status_short IN ('FT','PEN') AND home_goals IS NOT NULL AND away_goals IS NOT NULL ORDER BY match_date DESC, fixture_id DESC LIMIT 10) SELECT nr, match_date, home_team_name, away_team_name, home_goals, away_goals, CASE WHEN home_goals + away_goals > 0 THEN 'OVER 0.5' ELSE '0-0' END AS rezultat, COUNT(*) FILTER (WHERE nr <= 5) OVER () AS meciuri_ultimele_5, COUNT(*) FILTER (WHERE nr <= 5 AND home_goals + away_goals > 0) OVER () AS over05_ultimele_5, COUNT(*) OVER () AS meciuri_ultimele_10, COUNT(*) FILTER (WHERE home_goals + away_goals > 0) OVER () AS over05_ultimele_10 FROM ultimele ORDER BY nr;
```

**SQL-04 — Ultimele 5 meciuri generale, indiferent de teren**  
Stare: testată cu Barcelona, ID `529`; au fost returnate 5 meciuri, cu 5/5 Over 0.5. Înlocuim `529` cu ID-ul confirmat al echipei analizate.

```sql
WITH ultimele AS (SELECT fixture_id, match_date, home_team_name, away_team_name, home_goals, away_goals, ROW_NUMBER() OVER (ORDER BY match_date DESC, fixture_id DESC) AS nr FROM public.fixtures_history WHERE (home_team_id = 529 OR away_team_id = 529) AND status_short IN ('FT','PEN') AND home_goals IS NOT NULL AND away_goals IS NOT NULL ORDER BY match_date DESC, fixture_id DESC LIMIT 5) SELECT nr, match_date, home_team_name, away_team_name, home_goals, away_goals, CASE WHEN home_goals + away_goals > 0 THEN 'OVER 0.5' ELSE '0-0' END AS rezultat, COUNT(*) OVER () AS meciuri_ultimele_5, COUNT(*) FILTER (WHERE home_goals + away_goals > 0) OVER () AS over05_ultimele_5 FROM ultimele ORDER BY nr;
```

Notă: interogarea include meciurile în care echipa a fost fie gazdă, fie oaspete. Se afișează eșantionul efectiv; dacă există mai puțin de 5 meciuri eligibile, numitorul reflectă numărul disponibil.

**SQL-05 — Toate confruntările directe (H2H)**  
Stare: testată cu Barcelona (`529`) și Atletico Madrid (`530`). Au fost returnate toate cele 25 de confruntări disponibile: 24 Over 0.5 și un singur 0-0, adică 96,00% (24/25). Meciul 0-0 identificat: Barcelona – Atletico Madrid, 2021-05-08. Înlocuim ambele ID-uri cu ID-urile confirmate pentru perechea analizată. Interogarea nu limitează istoricul la 5 sau 10 meciuri.

```sql
WITH h2h AS (SELECT fixture_id, match_date, home_team_name, away_team_name, home_goals, away_goals FROM public.fixtures_history WHERE ((home_team_id = 529 AND away_team_id = 530) OR (home_team_id = 530 AND away_team_id = 529)) AND status_short IN ('FT','PEN') AND home_goals IS NOT NULL AND away_goals IS NOT NULL) SELECT match_date, home_team_name, away_team_name, home_goals, away_goals, CASE WHEN home_goals + away_goals > 0 THEN 'OVER 0.5' ELSE '0-0' END AS rezultat, COUNT(*) OVER () AS total_h2h, COUNT(*) FILTER (WHERE home_goals + away_goals > 0) OVER () AS over05_h2h, ROUND(100.0 * COUNT(*) FILTER (WHERE home_goals + away_goals > 0) OVER () / NULLIF(COUNT(*) OVER (), 0), 2) AS procent_over05 FROM h2h ORDER BY match_date DESC, fixture_id DESC;
```

Notă: procentul este frecvența empirică din H2H, nu probabilitatea predictivă a următorului meci. Dacă nu există confruntări eligibile, interogarea returnează zero rânduri; nu se interpretează ca 0% Over 0.5.

**SQL-06 — H2H din anul calendaristic curent**  
Stare: testată cu Barcelona (`529`) și Atletico Madrid (`530`), pentru anul 2026. Au fost returnate 7 confruntări, toate Over 0.5: 7/7, 100,00%, fără niciun 0-0. Înlocuim ambele ID-uri cu ID-urile confirmate pentru perechea analizată. Intervalul folosește anul calendaristic UTC, de la 1 ianuarie inclusiv până la 1 ianuarie al anului următor exclusiv.

```sql
WITH h2h AS (SELECT fixture_id, match_date, home_team_name, away_team_name, home_goals, away_goals FROM public.fixtures_history WHERE ((home_team_id = 529 AND away_team_id = 530) OR (home_team_id = 530 AND away_team_id = 529)) AND match_date >= TIMESTAMPTZ '2026-01-01 00:00:00+00' AND match_date < TIMESTAMPTZ '2027-01-01 00:00:00+00' AND status_short IN ('FT','PEN') AND home_goals IS NOT NULL AND away_goals IS NOT NULL) SELECT match_date, home_team_name, away_team_name, home_goals, away_goals, CASE WHEN home_goals + away_goals > 0 THEN 'OVER 0.5' ELSE '0-0' END AS rezultat, COUNT(*) OVER () AS total_h2h_2026, COUNT(*) FILTER (WHERE home_goals + away_goals > 0) OVER () AS over05_2026, ROUND(100.0 * COUNT(*) FILTER (WHERE home_goals + away_goals > 0) OVER () / NULLIF(COUNT(*) OVER (), 0), 2) AS procent_over05 FROM h2h ORDER BY match_date DESC, fixture_id DESC;
```

Notă: pentru un alt an, actualizăm ambele limite ale intervalului. Procentul reprezintă frecvența empirică în H2H din acel an, nu probabilitatea predictivă a următorului meci. Dacă nu există confruntări eligibile, interogarea returnează zero rânduri.

Biblioteca SQL-00–SQL-08 este documentată și testată cu rezultatele consemnate în fiecare secțiune.



**SQL-07 — Statistici Over 0.5 în ultimele 10 meciuri generale**  
Stare: testată cu Barcelona (ID `529`). Rezultatul verificat: 10 meciuri, 10 Over 0.5, 0 rezultate 0-0, frecvență 100,00%, media golurilor totale 4,80, media golurilor marcate de echipă 3,30 și media golurilor primite 1,50. Interogarea folosește ultimele 10 meciuri eligibile indiferent de teren și returnează un singur rând cu indicatorii calculați. Înlocuim ID-ul cu ID-ul confirmat al echipei analizate.

```sql
WITH ultimele AS (SELECT fixture_id, home_team_id, home_goals, away_goals FROM public.fixtures_history WHERE (home_team_id = 529 OR away_team_id = 529) AND status_short IN ('FT','PEN') AND home_goals IS NOT NULL AND away_goals IS NOT NULL ORDER BY match_date DESC, fixture_id DESC LIMIT 10) SELECT COUNT(*) AS total_meciuri, COUNT(*) FILTER (WHERE home_goals + away_goals > 0) AS over05, COUNT(*) FILTER (WHERE home_goals + away_goals = 0) AS egaluri_00, ROUND(100.0 * COUNT(*) FILTER (WHERE home_goals + away_goals > 0) / NULLIF(COUNT(*),0),2) AS procent_over05, ROUND(AVG(home_goals + away_goals),2) AS media_goluri_totale, ROUND(AVG(CASE WHEN home_team_id = 529 THEN home_goals ELSE away_goals END),2) AS media_goluri_marcate, ROUND(AVG(CASE WHEN home_team_id = 529 THEN away_goals ELSE home_goals END),2) AS media_goluri_primite FROM ultimele;
```

Notă: numitorul este numărul efectiv de meciuri eligibile, până la maximum 10. Dacă nu există meciuri eligibile, agregarea returnează total 0, iar procentul rămâne NULL. Frecvența istorică și mediile descriptive nu sunt probabilități predictive. Pentru comparație corectă, folosim aceeași definiție FT/PEN și excludem rezultatele administrative AWD.


**SQL-08 — Controlul calității datelor pentru meciurile FT/PEN**  
Stare: testată pe baza de date. Rezultatul verificat: 438.140 de meciuri FT/PEN; zero scoruri lipsă, zero scoruri negative, zero date lipsă, zero ID-uri de echipe lipsă, zero cazuri cu aceeași echipă gazdă și oaspete și zero ID-uri de meci duplicate. Comanda returnează un singur rând cu toate cele șapte verificări. Este un control de integritate a câmpurilor și identificatorilor, nu o confirmare independentă a corectitudinii sportive a fiecărui rezultat.

```sql
SELECT COUNT(*) AS total_meciuri, COUNT(*) FILTER (WHERE home_goals IS NULL OR away_goals IS NULL) AS scoruri_lipsa, COUNT(*) FILTER (WHERE home_goals < 0 OR away_goals < 0) AS scoruri_negative, COUNT(*) FILTER (WHERE match_date IS NULL) AS date_lipsa, COUNT(*) FILTER (WHERE home_team_id IS NULL OR away_team_id IS NULL) AS id_echipe_lipsa, COUNT(*) FILTER (WHERE home_team_id = away_team_id) AS echipe_identice, COUNT(*) - COUNT(DISTINCT fixture_id) AS meciuri_duplicate FROM public.fixtures_history WHERE status_short IN ('FT','PEN');
```

Notă: verificarea duplicatelor se face în interiorul setului FT/PEN. Pentru auditul global al tabelului, inclusiv alte statusuri, se rulează separat verificarea unicității pe toate rândurile. Rezultatele NULL la scoruri sunt numărate separat de scorurile negative; comparațiile SQL cu NULL nu sunt considerate negative.

### 4.7. Verificări de integritate deja executate

Acestea sunt verificări de validare efectuate în sesiunea de lucru, nu înlocuiesc comenzile analitice reutilizabile:

- În `fixtures_history` au fost observate 438.134 rânduri `FT`, 6 `PEN` și 2 `AWD`.
- Pentru cele 438.140 de rânduri `FT`/`PEN`: zero scoruri NULL și zero scoruri negative.
- Cele două rânduri `AWD` aveau scoruri 0–3 și 3–0; au fost identificate ca rezultate administrative și excluse din metodologia principală.
- `fixture_id` era unic în toate cele 438.142 de rânduri verificate.
- Pentru cele 438.140 de rânduri `FT`/`PEN`: zero date NULL, zero ID-uri de echipă NULL și zero cazuri în care gazda și oaspetele aveau același ID.

### 4.8. Siguranța comenzilor SQL

Pentru analiză folosim implicit numai interogări `SELECT` (inclusiv CTE-uri care se termină în SELECT). Nu executăm `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `ALTER`, `DROP`, `CREATE` sau proceduri cu efecte secundare fără cerere și aprobare explicită. Nu modificăm schema, datele, indexurile, serviciile, joburile automate sau fișierele aplicației în timpul unei analize.

Dacă o coloană sau o relație nu este confirmată, inspectăm schema în mod read-only înainte de a scrie interogarea. Nu presupunem că descrierea de aici înlocuiește verificarea live.

## 5. Formatul de lucru în conversație

- Utilizatorul trimite meciurile; le numărăm și confirmăm lista primită.
- Analiza se desfășoară conform metodologiei de mai sus, fără să sărim peste verificările relevante.
- Prezentăm argumentele pro, argumentele contra, eșantioanele, calitatea datelor și verdictul.
- Utilizatorul decide ce meciuri intră în FINALE.
- Când utilizatorul cere „lista de azi” sau lista finală, o redactez direct în chat, într-un format curat, cronologic și ușor de copiat. Nu este necesară o pagină web, un dashboard sau un link extern.

## 6. Cele două fișiere ale repository-ului

- `README.md` — acest document: toate regulile, metodologia și harta bazei de date.
- `FINALE.md` — lista activă a meciurilor aprobate explicit de utilizator.

Nu păstrăm registru separat de analiză, template separat, dashboard, pagini web, workflow automat sau arhive zilnice.

## 7. Regula definitivă pentru FINALE

- În FINALE intră numai meciurile aprobate explicit de utilizator.
- Meciurile rămân în listă până când utilizatorul cere în mod clar o rundă nouă și confirmă ștergerea listei active.
- Nu există resetare automată la schimbarea datei.
- Nu arhivăm lista, nu creăm copii zilnice și nu mutăm automat meciurile în alt fișier.
- Nu ștergem și nu modificăm lista finală doar pentru că a început o nouă zi.
- Regulile și metodologia din README rămân permanente.

**Principiu final:** Cartelinho este un spațiu simplu, cu regulile într-un singur README și cu selecțiile aprobate într-un singur fișier FINALE. Analiza și lista zilei se prezintă direct în chat.


# ACC, MPS ȘI AUDIT SQL-09–SQL-45
Actualizare documentară: 4 decembrie 2026. Toate verificările SQL din această secțiune sunt read-only.

## ACC — Analiza calendarului și a contextului
ACC este obligatorie pentru ambele echipe. Se examinează ultimele 10 meciuri încheiate înaintea partidei-țintă (acasă și deplasare combinate înainte de ordonare), partida-țintă și până la 3 evenimente viitoare disponibile. Se raportează competiția, adversarul, terenul, data/ora și intervalul în zile dintre evenimente. Contextul include densitatea calendarului, recuperarea, deplasările, miza competițiilor, valoarea/profunzimea lotului, minutele jucătorilor, probabilitatea rotației, primul 11 probabil și tendințele antrenorului. Rotația se clasifică drept confirmată/probabilă/posibilă/necunoscută; nu este dedusă automat dintr-un meci important ulterior. Minutele indică încărcarea, dar nu demonstrează singure oboseala. Impactul se notează favorabil/neutru/nefavorabil/incert.

Validarea statisticilor individuale pentru testul Barcelona (529) – Celta (538):
- Barcelona: statistici individuale disponibile în 8/10 meciuri; lipsesc fixture-urile 1635702 și 1570413.
- Celta: disponibile în 9/10; lipsește fixture-ul 1644376.
- Verificările au confirmat asocierea ID-urilor jucătorilor cu echipele și loturile 2026 pentru cei 50 de jucători verificați.
- Variațiile de nume/poziție se rezolvă prin agregare după `player_id`; înregistrările cu zero minute nu sunt apariții efective. Se păstrează separat totalul minutelor din ultimele 10 și minutele din ultimele 3 partide.
Aceste verificări confirmă coerența internă a legăturilor inspectate, nu validitatea externă a fiecărei înregistrări.

## MPS — Miza și presiunea clasamentului
Pentru ambele echipe se verifică poziția, punctele, meciurile jucate, W/D/L, golurile marcate/primite, golaverajul și distanțele față de pozițiile relevante. Se analizează separat consecințele victoriei, egalului și înfrângerii. Miza poate produce inițiativă ofensivă sau prudență; nu garantează goluri. Nu se deduc praguri de retrogradare/calificare fără formatul competiției și program complet. Dacă programul viitor este incomplet, nu calculăm meciurile rămase ori punctele necesare pentru obiectivele de final de sezon. Absența unui rând din baza de date nu înseamnă absența meciului din competiție.

## Biblioteca SQL-09–SQL-45: scop și rezultate validate
- **SQL-09A/09B:** căutare după nume pentru descoperire, apoi verificarea meciului prin `fixture_id` și ID-urile ambelor echipe. Numele nu sunt identificatori suficienți.
- **SQL-10:** validarea structurală a partidei și identificatorilor.
- **SQL-11:** extragerea clasamentului curent; selectarea unui rând per echipă trebuie să țină cont de grupul/instantaneul corect.
- **SQL-12:** compararea `fixtures` cu `fixtures_history`; s-a confirmat că meciuri încheiate pot rămâne NS în `fixtures`. Pentru rezultate încheiate, `fixtures_history` este sursa de referință.
- **SQL-13 (ACC):** validată pentru Barcelona–Celta. Combină meciurile anterioare acasă/deplasare înainte de a selecta ultimele 10 per echipă, include ținta și până la 3 evenimente viitoare, calculează intervalele în zile și atașează competiția din `leagues`. Testul fixture 1570476 a returnat 24 rânduri: 10 anterioare + ținta + un eveniment viitor pentru fiecare echipă. Prima partidă din fereastră nu are interval calculabil față de predecesorul aflat în afara ferestrei. Codul integral nu a putut fi recuperat textual aici și nu este reconstruit ca și cum ar fi original.
- **SQL-14–SQL-24:** validare tehnică a structurii statisticilor jucătorilor, acoperirii pe meci, minutelor, variațiilor de nume/poziție, asocierii echipă–meci și apartenenței la lot. Rezultatele și limitările ACC sunt consemnate în secțiunea ACC de mai sus. Codurile complete individuale nu sunt reproduse dacă nu au fost recuperate exact.
- **SQL-25:** inspectarea structurii `standings`; 32 coloane, inclusiv rank, points, played, W/D/L, goluri, indicatori acasă/deplasare și updated_at.
```sql
SELECT ordinal_position, column_name, data_type
FROM information_schema.columns
WHERE table_schema='public' AND table_name='standings'
ORDER BY ordinal_position;
```
- **SQL-26:** inspectarea structurii `leagues`.
- **SQL-27:** verificarea ultimei actualizări standings pe competiție/sezon; actualizarea recentă nu dovedește singură completitudinea programului.
- **SQL-28:** La Liga 2026: 40 rânduri, 20 echipe distincte, 20 rânduri suplimentare.
- **SQL-29:** două grupuri de clasament: `La Liga` (18 septembrie) și `Primera División` (4 decembrie).
- **SQL-30:** încercare de selectare a ultimului rând per echipă; rezultat neclar, nefolosit ca validare finală.
- **SQL-31:** filtrul explicit `group_name='Primera División'` a returnat 20 de echipe, câte un rând per echipă; acesta este filtrul validat pentru clasamentul curent.
- **SQL-32:** scenarii de puncte: Barcelona locul 1, 42p/15m; Celta locul 15, 13p/14m; Real Madrid locul 2, 36p; Celta la egalitate de puncte cu locurile 16 și 17, iar locul 18 avea 12p.
- **SQL-33:** aritmetica punctelor confirmată: Barcelona 14×3=42; Celta 2×3+7=13; W/D/L corespunde meciurilor jucate.
- **SQL-34:** eșuată; `fixtures` nu are coloană `status`. Nu se reutilizează.
- **SQL-35:** inspecția a confirmat coloanele reale `status_short` și `status_long` în `fixtures`.

### SQL-36–SQL-45: auditul calendarului și MPS
**SQL-36 — Distribuția statusurilor din fixtures, La Liga 2026**
```sql
SELECT status_short,status_long,COUNT(*) AS meciuri,
       MIN(match_date) AS primul_meci,MAX(match_date) AS ultimul_meci
FROM public.fixtures
WHERE league_id=140 AND season=2026
GROUP BY status_short,status_long ORDER BY status_short;
```
Rezultat: 106 meciuri, toate NS/Not Started, între 24 mai și 7 decembrie 2026. Statusul din `fixtures` nu poate fi folosit singur pentru a deduce meciurile deja jucate.

**SQL-37:** interogarea a grupat separat gazdele și oaspeții și a inclus partide din august–noiembrie deja încheiate, din cauza statusurilor NS neactualizate. Rezultatul nu este valid pentru numărarea calendarului viitor.

**SQL-38 — Barcelona/Celta începând cu 4 decembrie**
```sql
SELECT fixture_id,match_date,home_team_id,home_team_name,
       away_team_id,away_team_name,status_short,status_long,
       home_goals,away_goals
FROM public.fixtures
WHERE league_id=140 AND season=2026
  AND (home_team_id IN (529,538) OR away_team_id IN (529,538))
  AND match_date >= '2026-12-04 00:00:00+00'
ORDER BY match_date;
```
Rezultat: un singur rând, fixture 1570476, Barcelona–Celta, 5 decembrie 2026 20:00 UTC, NS. Nu dovedește completitudinea sezonului.

**SQL-39 — Meciuri în fixtures_history pentru Barcelona/Celta**
```sql
SELECT team_id,team_name,COUNT(*) AS meciuri_istoric,
       MAX(match_date) AS ultimul_meci,
       COUNT(*) FILTER (WHERE status_short='FT') AS ft,
       COUNT(*) FILTER (WHERE status_short IN ('AET','PEN')) AS aet_pen
FROM (
  SELECT home_team_id AS team_id,home_team_name AS team_name,match_date,status_short
  FROM public.fixtures_history
  WHERE league_id=140 AND season=2026 AND home_team_id IN (529,538)
  UNION ALL
  SELECT away_team_id,away_team_name,match_date,status_short
  FROM public.fixtures_history
  WHERE league_id=140 AND season=2026 AND away_team_id IN (529,538)
) AS h
GROUP BY team_id,team_name ORDER BY team_id;
```
Rezultat: Barcelona 15 FT, ultimul 2 decembrie 20:30 UTC; Celta 14 FT, ultimul 29 noiembrie 17:30 UTC; zero AET/PEN pentru ambele. Numerele corespund clasamentului.

**SQL-40:** structura `fixtures_history` are 17 coloane: ID, fixture/league/season, ID și nume echipe, scoruri FT/HT, status_short, match_date, arbitru și formații. Nu are `round` sau `status_long`.

**SQL-41 — Programul imediat**
```sql
SELECT fixture_id,match_date,home_team_name,away_team_name,status_short,status_long
FROM public.fixtures
WHERE league_id=140 AND season=2026
  AND match_date >= '2026-12-04 17:49:00+00'
ORDER BY match_date;
```
Rezultat: 10 partide între 4 și 7 decembrie, toate NS; include Barcelona–Celta pe 5 decembrie.

**SQL-42 — Partide după 7 decembrie**
```sql
SELECT COUNT(*) AS meciuri_dupa_7_dec,
       MIN(match_date) AS primul_meci,MAX(match_date) AS ultimul_meci
FROM public.fixtures
WHERE league_id=140 AND season=2026
  AND match_date > '2026-12-07 23:59:59+00';
```
Rezultat: 0. Indică program incomplet în baza inspectată, nu absența partidelor din calendarul oficial.

**SQL-43:** reinspectarea structurii `standings`; aceeași structură de 32 de coloane ca SQL-25.

**SQL-44 — Instantaneele standings**
```sql
SELECT group_name,COUNT(*) AS randuri,
       COUNT(DISTINCT updated_at) AS actualizari,
       MIN(updated_at) AS prima_actualizare,
       MAX(updated_at) AS ultima_actualizare,
       COUNT(DISTINCT team_id) AS echipe
FROM public.standings
WHERE league_id=140 AND season=2026
GROUP BY group_name ORDER BY prima_actualizare;
```
Rezultat: `La Liga` — 20 rânduri/20 echipe, actualizat 18 septembrie; `Primera División` — 20 rânduri/20 echipe, actualizat 4 decembrie. Sunt două instantanee, nu istoric etapă cu etapă.

**SQL-45 — Distribuția meciurilor jucate în clasamentul curent**
```sql
SELECT played,COUNT(*) AS echipe,MIN(played) AS minim,MAX(played) AS maxim
FROM public.standings
WHERE league_id=140 AND season=2026
  AND group_name='Primera División'
GROUP BY played ORDER BY played;
```
Comanda a fost oferită, dar nu a fost executată înainte de oprirea sesiunii. Nu există rezultat validat.

## Concluzii validate — Barcelona–Celta, 5 decembrie 2026
- Fixture 1570476; La Liga league_id 140, sezon 2026; Barcelona 529 – Celta Vigo 538; 20:00 UTC; status NS.
- Clasamentul curent `Primera División`, actualizat la 4 decembrie: Barcelona locul 1, 42p, 15m, 14V-0E-1Î, goluri 58–17 (+41); Celta locul 15, 13p, 14m, 2V-7E-5Î, goluri 12–14 (-2).
- Real Madrid era locul 2 cu 36p. Celta avea același punctaj cu echipele de pe locurile 16 și 17; locul 18 avea 12p.
- Istoricul confirmă 15 rezultate FT pentru Barcelona și 14 pentru Celta.
- `fixtures` conține 106 rânduri pentru sezon și toate sunt NS, inclusiv partide deja încheiate. În intervalul 4–7 decembrie există 10 partide; după 7 decembrie nu există înregistrări.
- `standings` are 20 echipe în instantaneul curent, dar doar două instantanee datate (18 septembrie și 4 decembrie), nu istoric complet.
- Programul viitor din baza de date este incomplet; nu se calculează meciurile rămase sau punctele necesare pentru obiectivele de final de sezon prin presupunere.

## Reguli de acuratețe documentară
SQL-34 a eșuat; SQL-37 a produs o numărătoare nevalidă pentru programul viitor; SQL-45 nu a fost executată. Pentru comenzile SQL-09–SQL-24 și SQL-26–SQL-35, această completare păstrează scopul și constatările validate, dar nu inventează codul integral când acesta nu a putut fi recuperat exact. Nicio modificare nu a fost făcută în PostgreSQL, VPS sau aplicație în timpul sincronizării.

## 8. Procedura obligatorie: „VERIFICĂ FINALE”

Când utilizatorul spune **„verifică FINALE”**, aplicăm automat procedura de mai jos. Nu oferim o verificare superficială bazată doar pe programul meciurilor sau pe o singură pagină de rezultate.

### 8.1. Lista de verificat
1. Citim lista activă completă din `FINALE.md` și numărăm toate selecțiile. Verificăm fiecare meci, fără omisiuni.
2. Păstrăm exact perechea de echipe, competiția și data din FINALE; verificăm să nu confundăm echipele similare, rezervele sau alte competiții.
3. Convertim toate orele la fusul orar local al utilizatorului (implicit Germania: Europe/Berlin, CET/CEST) și precizăm explicit fusul orar și momentul verificării.
4. Pentru fiecare partidă căutăm separat statutul cel mai recent: FT, LIVE (cu scor și minut/perioadă), NS/programat, amânat, suspendat, abandonat sau neconfirmat.

### 8.2. Surse de verificare și ordinea de consultare
Folosim mai multe surse, nu ne bazăm exclusiv pe rezultatele motorului de căutare sau pe o singură aplicație. Ordinea practică de consultare:

**Surse principale pentru scoruri live și status**
- [Sofascore](https://www.sofascore.com/) — scor live, minut, perioadă, evenimente și status.
- [Flashscore](https://www.flashscore.com/) — scoruri live, status, program și rezultate finale.
- [FotMob](https://www.fotmob.com/) — minut, scor, cronologie și informații despre meci.
- [LiveScore](https://www.livescore.com/) — scoruri live și program.
- [ESPN Soccer](https://www.espn.com/soccer/) — rezultate, program și confirmări suplimentare, în special pentru competițiile acoperite.

**Surse secundare pentru confirmare și context**
- [Soccerway](https://int.soccerway.com/) — program, rezultate și identificarea competiției.
- [WorldFootball.net](https://www.worldfootball.net/) — rezultate și arhivă de meciuri.
- [Sky Sports Football](https://www.skysports.com/football) și [BBC Sport Football](https://www.bbc.com/sport/football) — confirmări editoriale pentru competițiile acoperite.
- Site-ul oficial al ligii, federației sau clubului — prioritar pentru amânări, suspendări, abandonuri, sancțiuni și rezultat oficial.
- [Google Search](https://www.google.com/) — numai ca instrument de descoperire rapidă a paginilor relevante, nu ca dovadă unică a scorului sau statusului.

Pentru meciurile din competiții mai puțin acoperite de sursele globale, căutăm și site-ul oficial al competiției/federației și surse sportive locale credibile. Nu presupunem că toate platformele acoperă în timp real fiecare ligă.

### 8.3. Confirmare încrucișată și prospețimea informației
- Pentru un status LIVE sau FT căutăm, pe cât posibil, confirmare în cel puțin două surse independente.
- Verificăm data și ora actualizării. O pagină indexată, un rezultat de căutare sau un scor fără minut/oră nu este automat o informație actuală.
- Preferăm pagina evenimentului propriu-zis, nu doar lista generală de meciuri.
- Dacă sursele diferă, căutăm încă o sursă și verificăm cronologia. Nu alegem arbitrar scorul care pare mai plauzibil.
- Pentru FT, verificăm că meciul este marcat explicit ca încheiat și că scorul final corespunde; dacă există prelungiri sau lovituri de departajare, distingem scorul după 90 de minute de rezultatul după AET/PEN, după regulile competiției.
- Pentru LIVE, indicăm scorul, minutul și perioada exact așa cum apar în sursă. Dacă minutul nu este disponibil sau actualizarea este întârziată, declarăm acest lucru.
- Pentru NS, confirmăm ora programată și faptul că nu a început încă la momentul verificării. Un program afișat nu dovedește că partida este încă NS dacă ora de start a trecut.
- Dacă nu putem obține confirmare suficient de recentă, folosim eticheta **NECONFIRMAT / DE REVERIFICAT**. Nu transformăm o captură mai veche în status actual.
- Nu inventăm scoruri, minute, ore, fusuri orare sau rezultate. Nu declarăm un meci FT doar fiindcă ora programată a trecut.

### 8.4. Formatul obligatoriu al răspunsului
Răspunsul se prezintă direct în conversație, clar și cronologic, în secțiuni distincte:
1. **Meciuri terminate (FT)** — fiecare cu scor final.
2. **Meciuri LIVE** — fiecare cu scor, minut/perioadă și ora ultimei confirmări.
3. **Urmează să înceapă (NS/programate)** — fiecare cu ora locală a utilizatorului.
4. **Neconfirmate / amânate / suspendate / abandonate** — separat, cu explicația incertitudinii sau a statusului special.

La început precizăm **data, ora locală și fusul orar al verificării**. La final oferim o reconciliere: numărul total din FINALE = FT + LIVE + NS + alte statusuri/neconfirmate. Niciun meci nu rămâne ascuns sau omis; dacă nu poate fi încadrat, apare explicit la neconfirmate.

Atașăm citări/linkuri pentru afirmațiile despre scoruri și statusuri, astfel încât utilizatorul să poată verifica sursele. Nu prezentăm sursele consultate ca și cum toate ar fi confirmat fiecare meci; indicăm doar sursele care susțin informația respectivă.

### 8.5. Principiul de calitate
Prioritatea este **acuratețea și actualitatea, nu viteza răspunsului**. Verificăm în profunzime fiecare selecție și comunicăm deschis orice limită a datelor. Este preferabil să scriem „neconfirmat” decât să prezentăm o informație veche, contradictorie sau presupusă ca fiind actuală. Această procedură se aplică de fiecare dată când utilizatorul cere „verifică FINALE”.

