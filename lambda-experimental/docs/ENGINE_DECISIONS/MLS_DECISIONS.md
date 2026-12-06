# Lambda Experimental – MLS
## Document central de decizii – reguli consolidate

**Scop:** dezvoltarea și rafinarea unui motor matematic Lambda independent pentru Major League Soccer (MLS), folosit ca primul laborator pentru arhitectura multi-campionat.

**Produsul NU este un sistem de ponturi, predicții, cote sau recomandări.** Produsul este motorul Lambda, procesul său de învățare continuă și instrumentele prin care îi observăm și evaluăm evoluția.

**Regulă fundamentală:** proiectul Lambda Experimental nu modifică AlohaScan. Baza PostgreSQL `elefant` este utilizată exclusiv pentru citire.

---

## 1. Surse și colectarea datelor

1. În etapa actuală, sursa de date permisă este baza PostgreSQL existentă `elefant`, citită exclusiv cu rolul `cartelinho_reader`, prin fișierul protejat `/opt/lambda-experimental/.pgpass` și tranzacții read-only.
2. Datele noi pot ajunge în baza existentă numai prin fluxurile AlohaScan deja existente; Lambda nu execută apeluri directe API-Football și nu modifică fluxurile AlohaScan.
3. Este interzisă utilizarea site-ului oficial MLS, a domeniilor și subdomeniilor sale, a API-urilor sale sau a oricăror date obținute anterior din aceste surse. Interdicția este permanentă pentru proiectul curent și prevalează asupra documentației mai vechi.
4. Nu se folosesc cod, registre, snapshot-uri sau mecanisme de recuperare care colectează ori reutilizează date provenite din sursele oficiale MLS interzise.
5. Orice sursă externă suplimentară, inclusiv ASA, necesită verificarea provenienței și aprobarea explicită înainte de utilizare. Nu este activă în etapa curentă.
6. Perioada prioritară de analiză include sezoanele 2024, 2025, 2026 și sezoanele viitoare, fără a elimina istoricul valid disponibil.
7. Răspunsurile originale și versiunile normalizate se păstrează separat numai în spațiul propriu Lambda și numai dacă există o sursă aprobată pentru acele date.
8. Diferențele dintre surse nu se corectează automat; se păstrează și se înregistrează proveniența.
9. Datele lipsă rămân lipsă. Nu se inventează echipe, poziții, scoruri, serii, statistici sau valori.
10. Identitatea meciului se stabilește pe baza echipelor, datei și orei, cu păstrarea identificatorilor disponibili.
11. Loturile, accidentările, suspendările, arbitrii, statisticile individuale, stadionul, suprafața, altitudinea și condițiile de joc pot fi cercetate numai dacă există o sursă permisă și validată; altfel rămân necunoscute.
12. Se folosește un singur motor MLS pentru sezonul regulat și playoff-uri, cu date și analize segmentate.
13. Datele recente pot primi ponderi diferite față de cele vechi; metoda și ponderea trebuie măsurate și validate, nu presupuse.
14. Fiecare înregistrare primește informații despre calitate și completitudine, cu evidența lipsurilor, contradicțiilor, duplicatelor și istoricului.
15. Dacă o sursă aprobată nu funcționează, indisponibilitatea se înregistrează și se reîncearcă ulterior; nu se trece automat la o sursă interzisă.
16. Se păstrează versiunile datelor, marcajele temporale și modificările istorice în spațiul propriu Lambda, fără scrieri în baza AlohaScan.
17. Datele live se colectează numai printr-un flux aprobat și numai în limitele permise de acel flux.
18. Se construiesc indicatori Lambda proprii din datele brute. Valorile externe, precum xG, rămân câmpuri distincte și nu sunt redenumite sau tratate automat drept Lambda.

## 2. Motorul Lambda și învățarea continuă

19. Obiectivul central este definirea, calcularea, testarea și rafinarea funcției Lambda pentru campionatul respectiv.
20. Definiția matematică exactă a Lambda, unitățile, intrările, transformările și ieșirile trebuie documentate explicit înainte de implementarea formulei. Nu se inventează și nu se presupune că Lambda este identică cu xG.
21. Se pot cerceta mai multe metode matematice, dar fiecare experiment trebuie să aibă ipoteză, versiune, set de date, parametri și rezultate reproductibile.
22. Învățarea este strict izolată pe campionat. Motorul MLS folosește numai date MLS; nici parametrii, nici observațiile altui campionat nu sunt amestecate în el.
23. Automatizarea zilnică preia datele noi disponibile din sursa permisă, le validează, actualizează setul de învățare și execută experimentele aprobate pentru motorul acelui campionat.
24. Fiecare rundă de învățare păstrează un snapshot al datelor, momentul de referință, versiunea codului, formula Lambda, parametrii și raportul complet.
25. Motorul păstrează o versiune de referință și poate testa versiuni candidate în paralel. O candidată nu înlocuiește versiunea activă doar pentru că a fost executată mai recent.
26. Evaluarea se face cronologic, folosind numai informațiile care erau disponibile la momentul fiecărui calcul. Datele viitoare nu pot influența calculele sau evaluarea trecutului.
27. Schimbarea parametrilor este permisă numai în cadrul unui experiment înregistrat. Fiecare schimbare trebuie să indice ce parametru s-a modificat, motivul și efectul măsurat.
28. O versiune nouă poate fi promovată numai dacă îmbunătățirea este demonstrată pe date care nu au fost folosite la ajustarea ei și dacă trece verificările de stabilitate și calitate.
29. Se păstrează toate versiunile, parametrii, datele folosite, rezultatele, respingerile și motivele promovării sau revenirii la versiunea anterioară.
30. Se monitorizează separat stabilitatea Lambda, variația parametrilor, sensibilitatea la date, comportamentul pe sezoane, echipe și faze ale competiției.
31. Meciurile abandonate sau întrerupte se tratează individual și nu intră automat în setul de învățare.
32. Pentru analiza golurilor se folosesc golurile din timpul regulamentar și prelungirile regulamentare; extra-time și loviturile de departajare rămân separate.
33. Duplicatele se compară după echipe, dată și oră. ID-urile externe se păstrează ca proveniență, nu ca identificator primar.
34. Schimbările de antrenor, transferurile, disponibilitatea jucătorilor, oboseala, tactica, stadionul, vremea și diferențele dintre conferințe pot fi cercetate ca factori. Niciun factor nu intră în formula activă fără testare și dovadă măsurată.
35. Sezonul regulat și playoff-urile se analizează separat în rapoarte; alegerea parametrilor comuni sau separați se face numai pe baza rezultatelor experimentelor.
36. Meciurile amicale și alte competiții nu intră în setul de învățare Lambda MLS.
37. Datele statistice incomplete se completează numai din surse aprobate și validate, păstrând proveniența. Informațiile inexistente rămân lipsă.
38. Nicio valoare lipsă nu este înlocuită cu zero fără justificare matematică explicită.
39. Nicio versiune nu se auto-promovează fără evaluare reproductibilă și praguri definite.
40. Automatizarea trebuie să poată raporta și „nicio îmbunătățire”; nu este obligată să schimbe formula sau parametrii în fiecare zi.

## 3. Backend, frontend și observabilitate

41. Backend-ul gestionează sursele aprobate, validarea, seturile de învățare, versiunile Lambda, experimentele, evaluările și automatizarea zilnică.
42. Frontend-ul afișează starea reală a motorului și istoricul activității sale. Nu afișează date inventate sau rezultate simulate ca fiind reale.
43. Dashboardul complet al motorului va putea afișa valoarea/valorile Lambda calculate și evoluția lor, formula și versiunea activă, parametrii, ultima rundă de învățare, comparația dintre versiunea activă și candidate, calitatea/proveniența datelor și activitatea proceselor.
44. Panourile surselor arată numai surse permise, cu ultima colectare, acoperire, diferențe și erori.
45. Stările LIVE, STALE, STOPPED, UNAVAILABLE, ERROR și NOT VALIDATED trebuie diferențiate. Starea de sănătate a API-ului nu înseamnă că motorul învață sau funcționează.
46. Backend-ul și frontend-ul comunică printr-un contract API comun, cu identificator de motor pentru fiecare operație și rezultat.
47. Fiecare campionat viitor va avea propriul motor, propriile date, parametri, experimente, versiuni și dashboard; fundația comună nu amestecă procesul de învățare.
48. În etapa actuală de ecrane, Lambda total, Lambda pe echipă și Lambda pe meci rămân `—`. Motorul și învățarea nu sunt pornite sau expuse de API-ul ecranelor până la aprobarea și validarea etapei respective.

## 4. Reguli tehnice obligatorii

- Proiectul este separat în `/opt/lambda-experimental/`.
- Codul, testele și documentația proiectului se păstrează în repository-ul Cartelinho, în `lambda-experimental/`.
- Codul specific unui campionat se păstrează în `backend/leagues/<league>/`; componentele comune rămân în `backend/core/`.
- AlohaScan și fișierele sale rămân neatinse.
- PostgreSQL `elefant` este sursă read-only prin rolul dedicat `cartelinho_reader`, cu parola citită din `/opt/lambda-experimental/.pgpass`.
- Nu se execută INSERT, UPDATE, DELETE, UPSERT, TRUNCATE, DDL, migrații sau modificări de permisiuni în baza existentă.
- Nu se caută, citește sau folosește `POSTGRES_URL` ori credențiale AlohaScan. Nu se accesează credențiale din PM2 sau fișierele AlohaScan.
- Nu se execută apeluri directe API-Football și nu se dublează apelurile efectuate de Aloha.
- Nu se expun coloane interne ale bazei, parole, chei API sau stringuri private de conectare în frontend ori în repository.
- Fiecare campionat viitor va fi adăugat numai după finalizarea și validarea motorului anterior și la selectarea explicită a utilizatorului.
- Figma este referința vizuală, iar Vultr este ținta de găzduire.
- Nicio instalare, modificare sau pornire de serviciu și nicio expunere publică nu se face fără aprobare explicită.

**Stare:** obiectivul este un motor Lambda independent și învățare continuă pe campionat; fără ponturi, predicții, cote sau selecții.
