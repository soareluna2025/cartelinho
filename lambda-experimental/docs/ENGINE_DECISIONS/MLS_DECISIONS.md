# Lambda Experimental – MLS
## Document central de decizii – Versiunea 1.1

**Scop:** dezvoltarea și rafinarea unui motor matematic Lambda independent pentru Major League Soccer (MLS), folosit ca prim laborator pentru arhitectura multi-campionat.

**Produsul NU este un sistem de ponturi, predicții, cote sau recomandări.** Produsul este motorul Lambda, procesul său de învățare continuă și instrumentele prin care îi observăm și evaluăm evoluția.

**Regulă fundamentală:** proiectul Lambda Experimental nu modifică AlohaScan. Baza PostgreSQL `elefant` este utilizată exclusiv pentru citire.

---

## 1. Surse și colectarea datelor

1. Cele trei surse – PostgreSQL existent, API-ul oficial MLS și American Soccer Analysis (ASA) – sunt utilizate pentru comparație și validare reciprocă.
2. Perioada prioritară: sezoanele 2024, 2025, 2026 și toate sezoanele viitoare.
3. Se colectează datele disponibile din cele trei surse, în limitele accesului, licențelor și cotelor fiecărei surse.
4. Frecvența colectării este adaptivă, în funcție de limitele fiecărei surse.
5. PostgreSQL existent este citit exclusiv; datele externe se arhivează separat în Lambda Experimental.
6. Răspunsurile originale se păstrează nemodificate, împreună cu versiunile normalizate.
7. Diferențele dintre surse nu se corectează automat; se păstrează și se înregistrează.
8. Datele lipsă se completează automat din alte surse, cu păstrarea provenienței. Dacă nu există informații, valoarea rămâne lipsă.
9. Identitatea meciului se stabilește pe baza echipelor, datei și orei, cu păstrarea identificatorilor surselor.
10. Datele despre jucători vizează lotul actual, nu întreaga carieră a fiecărui jucător.
11. Loturile se verifică zilnic și înaintea fiecărui meci, în măsura în care sursele oferă date.
12. Se colectează informațiile disponibile despre accidentări și suspendări, inclusiv cele neconfirmate, păstrând gradul de certitudine.
13. Se colectează datele disponibile despre arbitri și statisticile individuale.
14. Se colectează datele disponibile despre stadion, suprafață, dimensiuni, altitudine și condițiile de joc.
15. Se folosește un singur motor MLS pentru sezonul regulat și playoff-uri, cu date și analize segmentate.
16. Datele recente pot primi ponderi diferite față de cele vechi; metoda și ponderea trebuie măsurate și validate, nu presupuse.
17. Fiecare înregistrare și fiecare sursă primesc informații despre calitate și completitudine, cu evidența lipsurilor, contradicțiilor, duplicatelor și istoricului.
18. Dashboardul are o vedere centrală și panouri individuale pentru PostgreSQL, MLS și ASA.
19. Dacă o sursă nu funcționează, colectarea continuă din celelalte surse; indisponibilitatea se înregistrează și se reîncearcă ulterior.
20. Se păstrează versiunile datelor, marcajele temporale și modificările istorice.
21. Se colectează datele live disponibile numai în limitele și frecvența permise de fiecare sursă.
22. Frecvența live diferă în funcție de tipul informației și limitele sursei.
23. Pentru evenimentele oficiale ale meciurilor, MLS este sursa prioritară; diferențele și valorile celorlalte surse rămân arhivate.
24. Pentru informațiile oficiale despre jucători, MLS este sursa prioritară, iar ASA este sursă secundară pentru comparație și completare.
25. Se construiesc indicatori Lambda proprii din datele brute. Valorile externe, precum xG ASA, rămân câmpuri distincte și nu sunt redenumite sau tratate automat drept Lambda.

## 2. Motorul Lambda și învățarea continuă

26. Obiectivul central este definirea, calcularea, testarea și rafinarea funcției Lambda pentru campionatul respectiv.
27. Definiția matematică exactă a Lambda, unitățile, intrările, transformările și ieșirile trebuie documentate explicit înainte de implementarea formulei. Nu se inventează și nu se presupune că Lambda este identică cu xG.
28. Se pot cerceta mai multe metode matematice, dar fiecare experiment trebuie să aibă ipoteză, versiune, set de date, parametri și rezultate reproductibile.
29. Învățarea este strict izolată pe campionat. Motorul MLS folosește numai date MLS; nici parametrii, nici observațiile altui campionat nu sunt amestecate în el.
30. Automatizarea zilnică preia datele noi, le validează, actualizează setul de învățare și execută experimentele aprobate pentru motorul acelui campionat.
31. Fiecare rundă de învățare păstrează un snapshot al datelor, momentul de referință, versiunea codului, formula Lambda, parametrii și raportul complet.
32. Motorul păstrează o versiune de referință și poate testa versiuni candidate în paralel. O candidată nu înlocuiește versiunea activă doar pentru că a fost executată mai recent.
33. Evaluarea se face cronologic, folosind numai informațiile care erau disponibile la momentul fiecărui calcul. Datele viitoare nu pot influența calculele sau evaluarea trecutului.
34. Schimbarea parametrilor este permisă numai în cadrul unui experiment înregistrat. Fiecare schimbare trebuie să indice ce parametru s-a modificat, motivul și efectul măsurat.
35. O versiune nouă poate fi promovată numai dacă îmbunătățirea este demonstrată pe date care nu au fost folosite la ajustarea ei și dacă trece verificările de stabilitate și calitate.
36. Se păstrează toate versiunile, parametrii, datele folosite, rezultatele, respingerile și motivele promovării sau revenirii la versiunea anterioară.
37. Se monitorizează separat stabilitatea Lambda, variația parametrilor, sensibilitatea la date, comportamentul pe sezoane, echipe și faze ale competiției.
38. Meciurile abandonate sau întrerupte se tratează individual și nu intră automat în setul de învățare.
39. Pentru analiză se folosesc golurile din timpul regulamentar și prelungirile regulamentare; extra-time și loviturile de departajare rămân separate.
40. Duplicatele se compară după echipe, dată și oră. ID-urile externe se păstrează ca proveniență, nu ca identificator primar.
41. Ora oficială MLS este referința principală pentru ora de start; celelalte ore și modificările se păstrează în istoric.
42. Echipele nou-intrate, schimbările de antrenor, transferurile, disponibilitatea jucătorilor, oboseala, tactica, stadionul, vremea și diferențele dintre conferințe pot fi cercetate ca factori. Niciun factor nu intră în formula activă fără testare și dovadă măsurată.
43. Sezonul regulat și playoff-urile se analizează separat în rapoarte; alegerea parametrilor comuni sau separați se face numai pe baza rezultatelor experimentelor.
44. Meciurile amicale și alte competiții nu intră în setul de învățare Lambda MLS.
45. Datele statistice incomplete se completează numai din surse disponibile și validate, păstrând proveniența. Informațiile inexistente rămân lipsă.
46. Nicio valoare lipsă nu este înlocuită cu zero fără justificare matematică explicită.
47. Nicio versiune nu se auto-promovează fără evaluare reproductibilă și praguri definite.
48. Automatizarea trebuie să poată raporta și „nicio îmbunătățire”; nu este obligată să schimbe formula sau parametrii în fiecare zi.

## 3. Backend, frontend și observabilitate

49. Backend-ul gestionează sursele, arhivele, validarea, seturile de învățare, versiunile Lambda, experimentele, evaluările și automatizarea zilnică.
50. Frontend-ul afișează starea reală a motorului și istoricul activității sale. Nu afișează date inventate sau rezultate simulate ca fiind reale.
51. Dashboardul central afișează:
   - valoarea/valorile Lambda calculate și evoluția lor în timp;
   - formula și versiunea motorului active;
   - parametrii activi și istoricul modificărilor;
   - ultima rundă de învățare și rezultatul ei;
   - comparația dintre versiunea activă și versiunile candidate;
   - calitatea, completitudinea și proveniența datelor;
   - activitatea surselor, erorile, întârzierile și istoricul proceselor.
52. Panourile surselor arată separat PostgreSQL, MLS oficial și ASA, cu ultima colectare, acoperire, diferențe și erori.
53. Stările LIVE, STALE, STOPPED, UNAVAILABLE, ERROR și NOT VALIDATED trebuie diferențiate. Starea de sănătate a API-ului nu înseamnă că motorul învață sau funcționează.
54. Backend-ul și frontend-ul comunică printr-un contract API comun, cu identificator de motor pentru fiecare operație și rezultat.
55. Fiecare campionat viitor va avea propriul motor, propriile date, parametri, experimente, versiuni și dashboard; fundația comună nu amestecă procesul de învățare.

## 4. Reguli tehnice obligatorii

- Proiectul este separat în `/opt/lambda-experimental/`.
- Codul, testele și documentația proiectului se păstrează în repository-ul Cartelinho, în `lambda-experimental/`.
- AlohaScan și fișierele sale rămân neatinse.
- PostgreSQL `elefant` este sursă read-only prin rolul dedicat `cartelinho_reader`.
- Nu se execută INSERT, UPDATE, DELETE, UPSERT, TRUNCATE, DDL, migrații sau modificări de permisiuni în baza existentă.
- Nu se folosesc predicțiile Aloha sau valorile `lambda_v2` ca intrări ale noului motor.
- Nu se dublează apelurile API-Football deja efectuate de Aloha.
- Nu se expun chei API sau parole în GitHub ori frontend.
- Fiecare campionat viitor va fi adăugat numai după finalizarea și validarea motorului anterior și la selectarea explicită a utilizatorului.
- Figma este referința vizuală, iar Vultr este ținta de găzduire.
- Nicio instalare, modificare sau pornire de serviciu și nicio expunere publică nu se face fără aprobare explicită.

**Stare:** obiectivul a fost clarificat: motor Lambda independent și învățare continuă pe campionat; fără ponturi, predicții, cote sau selecții.
