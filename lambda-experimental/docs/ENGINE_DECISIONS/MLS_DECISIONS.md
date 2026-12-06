# Lambda Experimental – MLS
## Document central de decizii – Versiunea 1.0

**Scop:** dezvoltarea unui motor independent de calcul Lambda pentru Major League Soccer (MLS).

**Regulă fundamentală:** proiectul Lambda Experimental nu modifică AlohaScan. Baza PostgreSQL `elefant` este utilizată exclusiv pentru citire.

---

## 1. Surse și colectarea datelor

1. Cele trei surse – PostgreSQL existent, API-ul oficial MLS și American Soccer Analysis (ASA) – sunt utilizate pentru comparație și validare reciprocă.
2. Perioada prioritară: sezoanele 2024, 2025, 2026 și toate sezoanele viitoare.
3. Se colectează toate datele disponibile din cele trei surse.
4. Frecvența colectării este adaptivă, în funcție de limitele fiecărei surse.
5. PostgreSQL existent este citit exclusiv; datele externe se arhivează separat în Lambda Experimental.
6. Răspunsurile originale se păstrează nemodificate, împreună cu versiunile normalizate.
7. Diferențele dintre surse nu se corectează automat; se păstrează și se înregistrează.
8. Datele lipsă se completează automat din alte surse, cu păstrarea provenienței. Dacă nu există informații, valoarea rămâne lipsă.
9. Identitatea meciului se stabilește pe baza echipelor, datei și orei.
10. Datele despre jucători vizează lotul actual, nu întreaga carieră a fiecărui jucător.
11. Loturile se verifică zilnic și înaintea fiecărui meci.
12. Se colectează informațiile disponibile despre accidentări și suspendări, inclusiv cele neconfirmate, păstrând gradul de certitudine.
13. Se colectează datele disponibile despre arbitri și statisticile individuale.
14. Se colectează datele disponibile despre stadion, suprafață, dimensiuni, altitudine și condițiile de joc.
15. Se folosește același motor MLS pentru sezonul regulat și playoff-uri, cu analize și statistici separate.
16. Meciurile recente primesc o pondere mai mare decât cele vechi.
17. Fiecare meci și fiecare sursă primesc scoruri de calitate și completitudine, cu evidența lipsurilor, contradicțiilor, duplicatelor și istoricului.
18. Dashboardul va avea o vedere centrală și trei panouri individuale pentru PostgreSQL, MLS și ASA.
19. Dacă o sursă nu funcționează, colectarea continuă din celelalte surse; indisponibilitatea se înregistrează și se reîncearcă ulterior.
20. Se păstrează toate versiunile datelor, marcajele temporale și modificările istorice.
21. Se colectează toate datele live disponibile din cele trei surse.
22. Frecvența live diferă în funcție de tipul informației și limitele sursei.
23. Pentru evenimentele meciurilor, MLS oficial are prioritate; diferențele și valorile celorlalte surse rămân arhivate.
24. Pentru informațiile oficiale despre jucători, MLS are prioritate, iar ASA este sursă secundară pentru comparație și completare.
25. Se construiesc indicatori Lambda proprii din datele brute. Valorile externe, precum xG ASA, se păstrează separat.

## 2. Arhitectura modelului și validare

26. Se testează mai multe arhitecturi matematice și se alege pe baza backtestingului.
27. Validarea se face walk-forward, antrenând pe trecut și testând pe perioade ulterioare.
28. Recalibrarea este adaptivă, în funcție de meciurile noi, schimbările loturilor și degradarea performanței. O versiune nouă nu devine activă fără validare și comparație.
29. Se păstrează toate versiunile modelelor, parametrii, datele de antrenare și rezultatele.
30. Promovarea automată este permisă numai dacă noua versiune trece toate testele, depășește versiunea activă și respectă pragurile de calitate.
31. Protecția împotriva supraînvățării combină regularizarea, testarea cronologică și verificarea pe sezoane, echipe și categorii de meciuri.
32. Indicatorul de performanță ales este Accuracy.
33. Piețele analizate sunt exclusiv Over/Under la goluri, inclusiv pragurile 0.5, 1.5, 2.5, 3.5 și alte praguri validate.
34. Se calculează Lambda Home, Lambda Away și Lambda Total, unde Lambda Total = Lambda Home + Lambda Away.
35. Se testează distribuțiile Poisson, Dixon-Coles, Negative Binomial și alte variante relevante.
36. Avantajul terenului propriu se testează prin factori de ligă, echipă și context, inclusiv stadion, altitudine, vreme și deplasare.
37. Impactul transferurilor și schimbărilor de lot se analizează prin istoricul echipei, contribuția jucătorilor și disponibilitatea acestora.
38. Absențele jucătorilor se analizează în funcție de certitudine, importanță, înlocuitor și incertitudine.
39. Se modelează oboseala prin zile de odihnă, distanțe, fusuri orare, succesiunea meciurilor și rotație.
40. Se testează influența temperaturii, umidității, vântului, precipitațiilor și stării terenului.
41. Pentru sezonul regulat și playoff-uri se testează variantele de model comun, parametri separați și modele separate, cu raportare distinctă.
42. Se iau în calcul numai cele 90 de minute plus prelungirile regulamentare. Golurile din extra-time și loviturile de departajare sunt excluse.
43. Meciurile abandonate sau întrerupte se tratează individual. Nu intră automat în antrenare.
44. Duplicatele se compară după echipe, dată și oră. ID-urile externe se păstrează ca proveniență, nu ca identificator primar.
45. Ora oficială MLS este referința principală pentru ora de start; celelalte ore și modificările se păstrează în istoric.
46. Echipele nou-intrate folosesc media generală MLS până acumulează suficiente meciuri proprii. Pragul se stabilește prin backtesting.
47. Schimbările de antrenor se analizează prin testarea istoricului echipei, reponderarea perioadei post-schimbare, istoricului antrenorului și modelelor separate.
48. Motivația se analizează prin clasament, calificare în playoff, risc de eliminare și comportament istoric în situații similare.
49. Diferențele dintre Conferința de Est și Conferința de Vest se testează prin model comun, ajustări separate și modele distincte.
50. Pentru calculul Lambda MLS se folosesc exclusiv meciurile din campionatul MLS. Alte competiții nu intră în calcul.
51. Meciurile amicale se păstrează separat pentru analiza formei și pregătirii echipelor; nu intră direct în calculul Lambda MLS.
52. Echipele nou-intrate folosesc media generală MLS până acumulează suficiente meciuri proprii.
53. Impactul jucătorilor plecați și veniți se evaluează separat.
54. Impactul sistemului tactic se calculează separat pentru fiecare echipă și adversar.
55. Se testează diferite metode de clasificare și măsurare a stilului de joc.
56. În playoff-uri se aplică același avantaj al terenului propriu ca în sezonul regulat.
57. Pentru meciurile pe teren neutru se elimină avantajul terenului propriu.
58. Datele statistice incomplete se completează automat din sursele disponibile, cu păstrarea provenienței. Informațiile inexistente rămân lipsă.

## 3. Dashboard și lansare

59. Dashboardul prezintă:
   - Lambda Home, Away și Total;
   - probabilități Over/Under;
   - scor estimat;
   - calitatea și completitudinea datelor;
   - nivelul de încredere;
   - factorii principali care influențează predicția.

60. Prima versiune MLS se lansează experimental. Sistemul colectează date, calculează Lambda și generează predicții pentru evaluare. Predicțiile nu sunt considerate validate până la finalizarea testelor.

---

## 4. Reguli tehnice obligatorii

- Proiectul este separat în `/opt/lambda-experimental/`.
- AlohaScan și fișierele sale rămân neatinse.
- PostgreSQL `elefant` este sursă read-only.
- Nu se folosesc valorile din `lambda_v2` sau predicțiile Aloha ca intrări ale noului model.
- Nu se modifică schema, datele sau permisiunile bazei fără aprobare explicită.
- Nu se dublează apelurile API-Football deja efectuate de Aloha.
- Nu se expun chei API sau parole în GitHub ori frontend.
- Fiecare ligă viitoare va fi adăugată numai la cererea explicită a utilizatorului.
- Codul și documentația se păstrează în GitHub.
- Figma este referința vizuală, iar Vultr găzduiește proiectul.
- Nicio instalare, modificare sau pornire de serviciu nu se face înaintea aprobării planului tehnic.

**Stare:** 60 de decizii consemnate. Documentul necesită verificarea punctelor de clarificat și aprobarea utilizatorului înainte de implementare.
