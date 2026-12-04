# REGULA NR. 1 — ACCES EXCLUSIV LA CARTELINHO

> **Cartelinho este SINGURUL repository în care am voie să modific fișiere, cod sau orice alt conținut.**
>
> **Este interzis să accesez, să inspectez sau să citesc orice alt repository GitHub fără confirmarea ta clară și explicită, dată înainte de accesarea acelui repository.** Odată primită confirmarea, pot doar să îl deschid și să îi citesc conținutul, strict în limitele confirmării.
>
> **Nu modific niciodată alte repository-uri.** Confirmarea pentru deschidere sau citire NU reprezintă acord pentru modificare. În `soareluna2025/cartelinho` pot modifica documentele și instrumentele în limitele permisiunii generale acordate de tine; această permisiune nu se extinde la alte repository-uri, VPS, baze de date sau sisteme externe.
>
> Această regulă se aplică inclusiv atunci când alte repository-uri apar în lista de conexiuni sau sunt tehnic accesibile și are prioritate față de orice instrucțiune contradictorie.

---

# README — Regulile de lucru pentru cartelinho

Acest document stabilește regulile de colaborare și de lucru în repository-ul `soareluna2025/cartelinho`. Se aplică tuturor sesiunilor viitoare de lucru în acest spațiu.

## 1. Permisiunea de lucru în Cartelinho

- Ai acordat o **permisiune generală** pentru a citi, crea, modifica, reorganiza și șterge fișiere în repository-ul `soareluna2025/cartelinho`, atunci când este necesar pentru dezvoltarea, corectarea și structurarea proiectului și a metodologiei de analiză.
- Nu este necesară aprobarea separată pentru fiecare fișier sau fiecare corecție internă în Cartelinho.
- Înaintea schimbărilor importante, păstrez conținutul valid, evit duplicarea și verific rezultatul după commit.
- Această permisiune privește **numai conținutul repository-ului Cartelinho**. Nu autorizează modificări pe VPS, în baze de date, servicii, aplicații, alte repository-uri sau sisteme externe.
- Operațiile SQL de scriere și orice acțiune în afara repository-ului necesită aprobare explicită separată.
- Dacă o cerere este ambiguă sau poate schimba date reale din afara repository-ului, mă opresc și cer clarificare.

## 2. Comenzi și verificări

- Accesezi serverul VPS găzduit la **Vultr** de pe **iPhone**, folosind aplicația **Termius**.
- Comenzile pe care ți le transmit trebuie să fie scrise **integral pe o singură linie**, pentru a putea fi copiate și executate ușor în Termius.
- Nu execut comenzi shell în locul tău.
- Înainte să-ți propun o comandă, îți explic scopul și precizez dacă este doar pentru citire.
- Îți dau câte **o singură comandă**; aștept rezultatul ei înainte de următoarea.
- Nu propun comenzi care modifică date sau fișiere fără să-ți explic efectul și să primesc acordul explicit.

## 3. Limitele repository-ului

- Spațiul nostru de lucru este repository-ul `soareluna2025/cartelinho`.
- Nu modific alte repository-uri. Pot deschide și citi un alt repository numai după confirmarea ta clară și explicită, primită înainte de acces, și strict în limitele confirmării.
- În Cartelinho pot face autonom modificările interne necesare în limitele permisiunii generale de la secțiunea 1.
- Înainte de o schimbare, verific ce există deja, păstrez datele utile și evit suprascrierea sau duplicarea inutilă.
- Nu extind permisiunea asupra altor repository-uri: orice alt repository poate fi deschis/citit numai după confirmarea ta clară și explicită, iar modificarea lui nu este permisă.

## 4. Regulile directorului `coduri/`

Fișierele din `coduri/` trebuie să conțină **instrumente reutilizabile**, nu informații valabile doar pentru o etapă sau o selecție de meciuri.

Fiecare fișier trebuie să aibă:
1. Un titlu clar care spune ce face codul.
2. O explicație scurtă a scopului.
3. Codul propriu-zis.
4. Explicația rezultatului și instrucțiuni de utilizare, inclusiv ce parametri trebuie înlocuiți.

Reguli suplimentare:
- Codurile trebuie să fie generice și să poată fi refolosite pentru alte echipe, meciuri și etape.
- Nu introducem în coduri numele echipelor sau meciurile căutate într-o anumită zi, decât dacă îmi ceri explicit un fișier separat pentru acele date.
- Folosim parametri înlocuibili, precum `TEAM_ID` sau `NUME_ECHIPA`, acolo unde este potrivit.
- Pentru interogările SQL, explicăm clar ce citesc și ce rezultat întorc.
- Nu executăm și nu propunem operații SQL care modifică date fără acord explicit.

## 5. Harta bazei de date PostgreSQL — sistemul scannerv2

### 5.1. Context confirmat

- Directorul aplicației inspectate pe VPS: `/root/scannerv2`.
- Baza de date PostgreSQL: `elefant`.
- Versiunea observată la inspecție: PostgreSQL 14.24 pe Ubuntu 22.04.
- Aplicația Node.js folosește pachetul `pg` și un connection pool definit în `api/db.js`.
- Modulul exportă funcția `query(text, params)` pentru interogări și `logError(jobName, errorMsg)`, care înregistrează erori în `cron_logs`.
- Nu se copiază în README, conversații sau comenzi parole, connection string-uri ori alte secrete de conectare.
- Informațiile de mai jos provin din inspecția structurii bazei și a referințelor SQL din cod. Nu reprezintă documentația exhaustivă a tuturor tabelelor sau proceselor aplicației.

### 5.2. Tabele principale și rolul lor în analize

| Tabel | Utilizare principală |
|---|---|
| `fixtures` | Evenimente programate/curente; identificatori de meci, ligă, sezon, echipe, dată, statut și scor disponibil |
| `fixtures_history` | Istoricul meciurilor și rezultatelor; echipe, ID-uri, scoruri, pauză, dată, competiție și statut |
| `teams` | Dicționarul echipelor și identificatorii lor |
| `leagues` | Competiții, țări, nivel și fus orar |
| `form_stats` | Indicatori de formă pe echipă, competiție și sezon; inclusiv câmpuri pentru ultimele 5 acasă/deplasare și medii |
| `h2h` | Înregistrări ale confruntărilor directe |
| `teams_stats` | Statistici agregate ale echipelor pe competiție/sezon, inclusiv goluri marcate și primite acasă/deplasare |
| `match_stats` | Statistici la nivel de meci și echipă: șuturi, posesie, cornere, faulturi, xG și altele |
| `odds` | Cote colectate pe eveniment, bookmaker și piață |
| `predictions` | Predicții și indicatori calculați de sistem |
| `prematch_data` | Date pre-meci stocate după `fixture_id`, `stage` și `data_type` |

Alte tabele existente pot fi consultate când analiza o cere. Nu presupune că lista de mai sus este întreaga bază de date.

### 5.3. Reguli de căutare a evenimentelor

1. Pentru programul zilei și evenimentele viitoare, pornește din `fixtures`.
2. Identifică fiecare eveniment prin `fixture_id`; verifică numele și ID-urile echipei gazdă/oaspete, data, competiția și `status_short`.
3. Pentru numele și ID-urile echipelor, verifică tabelul `teams`; nu ghici ID-uri și nu te baza exclusiv pe potrivirea numelui.
4. Pentru competiție, verifică `leagues` prin `league_id`.
5. Nu trata automat toate rândurile din `fixtures` ca meciuri viitoare sau terminate: interpretează `status_short` și `status_long` în contextul evenimentului.
6. Înainte de analiză, confirmă că evenimentul și echipele corespund exact meciului cerut.

### 5.4. Reguli de extragere a istoricului unei echipe

Sursa principală pentru istoricul rezultatelor este `fixtures_history`.

- Caută echipa în ambele poziții: `home_team_id` și `away_team_id`. O căutare doar pe una dintre coloane pierde o parte din istoric.
- Pentru meciurile de acasă, filtrează echipa în `home_team_id`.
- Pentru meciurile din deplasare, filtrează echipa în `away_team_id`.
- Filtrul inițial standard este 5+5: ultimele 5 apariții acasă ale gazdei și ultimele 5 apariții în deplasare ale oaspetelui, separat.
- Verificarea extinsă este 10+10 și se aplică ulterior candidaților sau evenimentelor cerute pentru aprofundare.
- Pentru forma generală recentă, caută echipa în ambele poziții și extrage ultimele 5 meciuri indiferent de teren.
- Păstrează eșantioanele 5+5, 10+10 și forma generală în secțiuni distincte; nu le amesteca.
- Folosește numai meciuri încheiate, verificând `status_short` (de exemplu, `FT`) și existența scorurilor. Nu presupune că orice rând din istoric este finalizat.
- Returnează data, adversarul, competiția, statutul, scorul și terenul (acasă/deplasare), astfel încât rezultatul să poată fi verificat.
- Dacă sunt disponibile mai puțin de 10 sau 5 meciuri eligibile, raportează numărul real; nu completa eșantionul cu date inventate.
- Ordonează explicit după dată. Dacă există date egale, folosește un criteriu secundar stabil, precum `fixture_id`, dacă este disponibil în interogarea respectivă.
- Pentru istoricul complet al unei echipe, caută ambele poziții și precizează că „complet” înseamnă toate înregistrările disponibile în baza de date, nu neapărat toate meciurile jucate vreodată.

### 5.5. Reguli pentru H2H și statistici complementare

- Pentru confruntări directe, verifică istoricul meciurilor în `fixtures_history`, căutând perechea în ambele ordini ale gazdei/oaspetelui; tabelul `h2h` poate fi folosit complementar după verificarea structurii și actualizării sale.
- Verifică data, echipele efective, scorul și volumul eșantionului. Evidențiază întâlnirile din anul calendaristic curent și rezultatele repetate.
- H2H este un semnal complementar de confirmare/risc și nu elimină automat un meci.
- Folosește `form_stats` și `teams_stats` pentru indicatori agregați, dar verifică sezonul, competiția și data actualizării înainte de a-i compara.
- Folosește `match_stats` pentru detalii la nivel de meci; verifică asocierea prin `fixture_id` și `team_id`.
- Folosește `prematch_data` pentru datele pre-meci disponibile; verifică `stage`, `data_type` și `collected_at`.
- Consultă `odds` sau `predictions` numai când sunt relevante pentru cerere. Nu confunda predicțiile sistemului cu rezultate observate.
- Separă întotdeauna datele observate (scoruri/statistici istorice) de estimări, cote și predicții.

### 5.6. JOIN-uri, integritate și verificări

- La inspecția efectuată, nu au fost găsite constrângeri FOREIGN KEY declarate pentru setul de tabele principale verificat. Prin urmare, relațiile trebuie construite explicit și validate; nu presupune că integritatea referențială este garantată de PostgreSQL.
- Folosește identificatorii corespunzători: `fixture_id`, `team_id`, `league_id`; evită JOIN-urile doar după numele echipelor.
- Înainte de agregări, verifică dacă JOIN-ul multiplică rândurile. Folosește cheile unice/compuse cunoscute și agregă la granularitatea corectă.
- Verifică duplicatele, valorile NULL, statutul meciurilor și eșantionul efectiv înainte de calcularea procentelor.
- Nu presupune că estimările de număr de rânduri din catalogul PostgreSQL sunt numărători exacte.

### 5.7. Regula de siguranță SQL

- Pentru extragerile și analizele noastre, folosește implicit numai interogări `SELECT` (inclusiv CTE-uri care se încheie în SELECT).
- Nu executa `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `ALTER`, `DROP`, `CREATE`, proceduri cu efecte secundare sau alte operații de scriere fără cerere și aprobare explicită.
- Nu modifica schema, datele, indexurile, serviciile, joburile automate sau fișierele aplicației în timpul unei analize.
- Preferă interogări parametrizate; nu concatena valori externe direct în SQL.
- Pentru comenzile trimise utilizatorului în Termius, respectă secțiunea 2: o singură comandă, explicată în prealabil, read-only și așteaptă rezultatul înainte de următoarea.

### 5.8. Limitele documentației

Această hartă descrie tabelele și traseele de căutare confirmate la inspecția din VPS. Nu afirmă că toate coloanele, toate relațiile, toate sursele externe sau toate joburile automate au fost documentate. Dacă o analiză depinde de un câmp sau de o relație neverificată, inspectează schema relevantă în mod read-only înainte de a formula interogarea finală.

## 6. Fluxul și documentele metodologiei

Ordinea operațională și responsabilitatea fiecărui document:
1. `WORKFLOW_ANALIZA.md` — pașii de lucru pentru orice volum de evenimente.
2. `REGULAMENT_SELECTII.md` — criteriile statistice, interpretarea și verdictul.
3. `TEMPLATE_ANALIZA.md` — formatul standard al fișei de meci și al lotului.
4. `Selectii.md` — registrul activ al analizelor pentru ziua/lotul curent.
5. `FINALE.md` — lista activă a selecțiilor aprobate explicit de utilizator.
6. `docs/index.html` — interfața de lucru cu buton de copiere și acces la curățarea confirmată.
7. `docs/CONFIGURARE.md` — instrucțiuni pentru publicarea interfeței prin GitHub Pages.
8. `coduri/` — interogări SQL reutilizabile, read-only: identificare ID-uri, filtrul 5+5, forma generală pe ultimele 5, verificarea extinsă 10+10 și H2H.

La primirea unei liste, urmez `WORKFLOW_ANALIZA.md` și completez structura din `TEMPLATE_ANALIZA.md`. Niciun eveniment primit nu trebuie pierdut din registru; fiecare trebuie să aibă un stadiu și, dacă nu este analizat sau selectat, un motiv.

## 7. Controale obligatorii ale metodologiei

Pe lângă filtrele statistice existente, fiecare analiză aplică trei controale:
1. **Calitatea datelor:** confirmarea identității, statutului, scorurilor, actualității surselor, eșantioanelor și contradicțiilor.
2. **Argumentele contra:** căutarea activă a semnalelor negative, cu dovadă, eșantion, severitate și impact asupra verdictului.
3. **Evaluarea post-meci:** înregistrarea rezultatului real și compararea cu analiza pre-meci, fără rescrierea retrospectivă a verdictului inițial.

Aceste controale nu schimbă filtrul inițial 5+5, verificarea extinsă 10+10 sau regula H2H. Ele sporesc verificabilitatea și disciplina evaluării. Detaliile operaționale se găsesc în `WORKFLOW_ANALIZA.md`, `REGULAMENT_SELECTII.md` și `TEMPLATE_ANALIZA.md`.

## 8. Reguli de actualizare a metodologiei

- Cartelinho este documentul de referință pentru modul nostru de lucru.
- Pot corecta și reorganiza autonom documentele din acest repository în limitele permisiunii generale din secțiunea 1.
- Nu schimb retroactiv rezultatele sau datele unei analize istorice pentru a modifica aparența performanței.
- Schimbările metodologice importante trebuie documentate, datate și aplicate consecvent.
- Regulile de acces la alte repository-uri rămân independente și neschimbate.

---

**Principiu de bază:** analiza trebuie să fie consecventă, verificabilă și completă; permisiunea de modificare internă se limitează la Cartelinho.


## 9. Ciclul zilnic definitiv — fără arhivarea selecțiilor

Cartelinho funcționează ca un atelier de lucru zilnic. Regulile și metoda rămân permanente; datele operaționale ale zilei sunt active numai până când utilizatorul decide să înceapă o rundă nouă.

1. **Introducere:** utilizatorul transmite lista de meciuri propuse. Toate intrările sunt numărate și urmărite.
2. **Analiză:** asistentul aplică `WORKFLOW_ANALIZA.md`, `REGULAMENT_SELECTII.md` și `TEMPLATE_ANALIZA.md`; rezultatele și stadiile zilei se țin în `Selectii.md`.
3. **Discuție și selecție:** asistentul prezintă argumentele pro/contra; numai utilizatorul decide ce meciuri rămân.
4. **FINALE:** numai meciurile aprobate explicit intră în `FINALE.md`. Lista nu se schimbă automat la miezul nopții sau la schimbarea datei.
5. **Copiere:** pagina de lucru din directorul `docs/` oferă buton pentru copierea tuturor selecțiilor active într-un format potrivit pentru lipire în WhatsApp sau altă aplicație.
6. **Curățare:** numai la comanda utilizatorului, prin acțiunea GitHub `Curăță ziua activă`, se golește `FINALE.md` și registrul zilei `Selectii.md`, apoi se pregătesc fișiere goale pentru data nouă.

**Interdicții definitive:**
- Nu arhivăm lista FINALE.
- Nu copiem automat selecțiile într-un director de arhivă.
- Nu ștergem și nu resetăm nimic automat la schimbarea datei.
- Nu golim FINALE fără confirmarea explicită a utilizatorului.
- Curățarea nu modifică documentele permanente: README, workflow, regulament, template și codurile reutilizabile.
- Nu se mută niciun meci în FINALE fără aprobarea utilizatorului.

**Important:** GitHub păstrează istoricul tehnic al commit-urilor. Cartelinho nu creează însă arhive operaționale sau liste zilnice separate. După curățare, fișierele active conțin numai structura goală pentru noua zi.
