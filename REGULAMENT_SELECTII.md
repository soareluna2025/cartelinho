# REGULAMENTUL ANALIZEI EVENIMENTELOR — OVER 0.5 GOLURI

**Versiune:** 2.0  
**Scop:** evaluarea consecventă a evenimentelor pentru piața Over 0.5 goluri în meci.

## 1. Obiectiv și domeniu

Piața analizată este **Over 0.5 goluri în meci**: meciul trebuie să conțină cel puțin un gol, indiferent de echipa care înscrie. Nu este piața „ambele echipe marchează”.

Regulamentul se aplică fiecărui eveniment primit, indiferent dacă lista conține 2, 10, 100 sau peste 1.000 de meciuri. Ordinea operațiunilor este definită în `WORKFLOW_ANALIZA.md`.

## 2. Principii obligatorii

1. Aplicăm aceleași criterii tuturor evenimentelor.
2. Nu favorizăm echipe cunoscute, ligi populare sau cote atractive.
3. Nu decidem pe baza unui singur indicator.
4. Separăm datele observate, estimările și interpretarea.
5. Nu inventăm date lipsă și nu completăm artificial eșantioane.
6. Confirmăm identitatea echipelor și ID-urile înainte de extragerea statisticilor.
7. Folosim numai informații disponibile înainte de start pentru evaluarea pre-meci.
8. Verificăm scorurile individuale, totalurile și mediile.
9. Nu numărăm de două ori același eveniment.
10. Orice schimbare de metodologie se documentează și se aplică uniform.

## 3. Identificarea evenimentului

Înainte de analiză confirmăm, în măsura în care sunt disponibile:
- fixture_id;
- numele și team_id pentru gazdă și oaspete;
- competiția și league_id;
- data, ora și fusul orar;
- statutul evenimentului.

Dacă identitatea sau ID-urile nu pot fi confirmate, evenimentul rămâne „în așteptare — identificare”. Nu ghicim ID-uri pe baza unor nume asemănătoare. Verificăm echipele de rezerve, U21/U19, feminine și formațiile cu denumiri apropiate.

## 4. Etapa I — Filtrul inițial 5 + 5

Acesta este filtrul standard de triere și păstrează metoda de lucru folosită în selecțiile inițiale.

Pentru fiecare eveniment extragem separat:
- ultimele 5 meciuri încheiate acasă ale gazdei;
- ultimele 5 meciuri încheiate în deplasare ale oaspetelui.

Pentru fiecare echipă înregistrăm:
- numărul real de meciuri disponibile;
- scorurile individuale și datele;
- golurile marcate și primite;
- meciurile cu gol marcat și fără gol marcat;
- meciurile cu gol primit și fără gol primit;
- media golurilor marcate și primite.

**Frecvența de marcare** = meciuri în care echipa a marcat cel puțin un gol / meciuri analizate × 100.

**Frecvența de primire** = meciuri în care echipa a primit cel puțin un gol / meciuri analizate × 100.

Nu confundăm frecvența de marcare a unei echipe cu frecvența de primire a adversarului. Pentru Over 0.5 este suficient ca una dintre echipe să înscrie, dar analiza trebuie să arate clar care echipă oferă argumentul ofensiv.

Dacă sunt disponibile mai puțin de 5 meciuri eligibile, folosim eșantionul real și marcăm limitarea. Nu extrapolăm.

## 5. Etapa II — Verificarea extinsă 10 + 10

Pentru candidații care trec de filtrul inițial sau pentru evenimentele pe care utilizatorul cere să le aprofundăm, extragem:
- ultimele 10 meciuri acasă ale gazdei;
- ultimele 10 meciuri în deplasare ale oaspetelui.

Calculăm aceiași indicatori ca la etapa 5+5 și comparăm cele două eșantioane.

Interpretare:
- dacă 5+5 și 10+10 susțin aceeași tendință, avem confirmare suplimentară;
- dacă eșantionul scurt este mult mai bun decât cel extins, semnalăm posibilă supraevaluare a formei recente;
- dacă eșantionul scurt este mai slab decât cel extins, verificăm dacă există o deteriorare recentă;
- dacă eșantioanele sunt mici sau incomplete, reducem nivelul de încredere.

Eșantioanele 5 și 10 sunt prezentate distinct. Nu le adunăm și nu le tratăm ca eșantioane independente.

## 6. Etapa III — Forma generală recentă

Verificăm ultimele 5 meciuri încheiate ale fiecărei echipe, indiferent de teren.

Înregistrăm scorurile, golurile marcate, meciurile fără gol și eventualele serii recente. Această etapă identifică schimbări de formă care pot să nu apară încă în eșantionul specific acasă/deplasare.

## 7. Etapa IV — Confruntările directe (H2H)

Pentru perechea de echipe analizăm toate confruntările directe disponibile în istoricul verificat.

Înregistrăm:
- numărul total de confruntări;
- meciurile cu cel puțin un gol;
- meciurile 0-0;
- frecvența empirică Over 0.5;
- data celei mai recente confruntări;
- vechimea eșantionului și distribuția pe ani;
- confruntările din anul calendaristic curent;
- rezultatele exacte ale întâlnirilor recente.

Formula frecvenței empirice H2H:
**H2H Over 0.5 (%) = confruntări cu cel puțin un gol / total confruntări valide × 100.**

### 7.1. Repetarea confruntărilor în același an

Dacă echipele s-au întâlnit de două sau mai multe ori în același an:
1. afișăm toate rezultatele și datele;
2. verificăm dacă rezultatele au un tipar asemănător;
3. semnalăm explicit repetarea scorurilor fără gol sau a meciurilor cu puține goluri;
4. verificăm dacă meciurile au avut contexte diferite (competiție, teren, lot), numai dacă informația este disponibilă;
5. comparăm semnalul cu forma actuală 5+5 și 10+10.

**Regulă fermă:** H2H este un semnal suplimentar de confirmare sau risc. Nu elimină automat un eveniment și nu anulează singur forma actuală. Două rezultate asemănătoare merită atenție, dar nu demonstrează că următorul meci se va repeta.

Un procent H2H de 100% din două meciuri nu are aceeași greutate ca 100% din 15–20 de meciuri. Raportăm întotdeauna procentul împreună cu numărul de confruntări.

## 8. Etapa V — Apărarea adversarului și contextul complementar

Evaluăm:
- cât de des adversarul primește gol pe terenul relevant;
- media golurilor primite;
- consistența defensivă;
- xG/xGA, dacă sunt disponibile și comparabile;
- absențe importante confirmate;
- schimbări importante de lot sau antrenor;
- context competițional relevant, numai pe bază de informații verificate.

Datele complementare nu înlocuiesc scorurile efective. Dacă lipsesc, marcăm „indisponibil”; nu inventăm și nu presupunem.

## 9. Semnale de risc

Următoarele sunt semnale care impun atenție și explicație, nu eliminări automate:
- una dintre echipe nu a marcat în cel puțin 3 din ultimele 5 meciuri relevante;
- frecvența de marcare este sub 60% în eșantionul relevant de 10;
- există o scădere clară în ultimele 5 față de eșantionul extins;
- H2H recent conține rezultate 0-0 sau repetă un tipar cu puține goluri;
- atacul ambelor echipe este slab în eșantioanele relevante;
- eșantioanele sunt insuficiente;
- datele sunt contradictorii sau identitatea evenimentului este incertă;
- există absențe ofensive importante confirmate.

Pentru fiecare risc precizăm datele concrete care îl susțin și efectul asupra concluziei. Nu transformăm un semnal izolat într-o regulă de eliminare neaprobată.

## 10. Verdictul standard

Fiecare eveniment primește una dintre următoarele etichete:

| Verdict | Semnificație |
|---|---|
| **Favorabil** | Indicatorii principali susțin Over 0.5, iar riscurile identificate sunt limitate. |
| **Favorabil cu rezerve** | Există susținere, dar și un risc concret care trebuie luat în calcul. |
| **Neconcludent** | Indicatorii sunt amestecați sau nu există suficiente date pentru o concluzie solidă. |
| **Slab susținut** | Datele oferă argumente insuficiente sau riscuri importante pentru Over 0.5. |
| **Date insuficiente** | Identitatea, scorurile sau eșantionul nu permit o evaluare responsabilă. |

Verdictul trebuie justificat prin argumente pro, riscuri, calitatea datelor și motivul principal al concluziei.

## 11. Stele și procente

Stelele pot fi folosite în `FINALE` ca **rating comparativ**, nu ca probabilitate:

- ★★★★★ — susținere statistică foarte puternică;
- ★★★★☆ — susținere bună, cu unele rezerve;
- ★★★☆☆ — susținere mixtă sau risc vizibil;
- ★★☆☆☆ — susținere slabă;
- ★☆☆☆☆ — susținere foarte slabă.

Stelele trebuie să fie coerente cu verdictul și să aibă justificare. Ele nu garantează un gol.

Procentele pot fi prezentate numai dacă este clar ce reprezintă:
- frecvențele istorice observate se etichetează drept **frecvențe empirice** și se însoțesc de numărul de meciuri;
- estimările euristice se etichetează explicit drept estimări orientative, nu probabilități calibrate;
- probabilitățile predictive pot fi prezentate ca atare numai dacă provin dintr-un model definit, testat retrospectiv și validat pe date separate, fără data leakage.

Nu inventăm procente doar pentru a ordona meciurile. Dacă diferențele nu pot fi susținute numeric, folosim ordonare calitativă și explicăm criteriul.

## 12. Punctaj ponderat

Nu există în prezent un sistem de punctaj din 100 aprobat și validat. Nu calculăm și nu afișăm un asemenea punctaj ca metodă oficială.

Un sistem ponderat poate fi introdus ulterior numai după:
1. definirea exactă a formulei;
2. calcularea exclusiv din date pre-meci;
3. backtest pe un eșantion suficient;
4. evaluare pe perioade/date separate;
5. verificarea calibrării și a stabilității;
6. documentarea versiunii și a limitărilor.

Până atunci, verdictul este bazat pe indicatorii observați și argumentarea transparentă.

## 13. Fișa obligatorie pentru fiecare eveniment

Fiecare analiză aprofundată trebuie să includă:
1. identificarea evenimentului și ID-urile;
2. forma gazdei în ultimele 5 și, când se aplică, 10 meciuri acasă;
3. forma oaspetelui în ultimele 5 și, când se aplică, 10 deplasări;
4. forma generală recentă a ambelor echipe;
5. scorurile individuale și totalurile verificate;
6. H2H complet disponibil, H2H din anul curent și tipare repetate;
7. capacitatea defensivă relevantă;
8. date complementare și indisponibilități;
9. argumente pro și riscuri;
10. verdictul standard și justificarea.

Formatul de completare este în `TEMPLATE_ANALIZA.md`.

## 14. Selecția preliminară și lista finală

- `Selectii.md` păstrează lista de evenimente analizate, datele, verificările, observațiile, clasamentele și motivele pentru care un eveniment intră sau nu intră în selecția preliminară.
- `FINALE` păstrează numai evenimentele aprobate pentru lista operațională a zilei.
- Selecția preliminară nu este automat selecția finală.
- Un rating sau un clasament nu aprobă automat un eveniment.
- Nu eliminăm din documentarea lotului evenimentele care nu au intrat în FINALE; păstrăm motivul și stadiul lor.

## 15. Validare și controlul calității

Pentru a verifica eficiența metodologiei:
- păstrăm verdictul și datele așa cum erau cunoscute înainte de start;
- după terminarea meciului, înregistrăm separat rezultatul real;
- calculăm rata Over 0.5 pe categorii și pe verdict;
- evaluăm separat competițiile, perioadele și dimensiunea eșantionului;
- nu modificăm retrospectiv analiza inițială pentru a o face să pară corectă;
- schimbăm metodologia numai după testare documentată.

Rezultatul unui singur meci nu validează și nu infirmă singur o metodă.

## 16. Statutul documentului

Aceasta este versiunea operațională de referință. Filtrul inițial 5+5, verificarea extinsă 10+10, analiza formei generale și H2H sunt etape distincte. Nu se introduc praguri automate noi fără testare și documentare.

**Principiu final:** toate evenimentele sunt tratate consecvent; datele sunt verificabile; riscurile sunt vizibile; concluzia nu depășește ceea ce pot susține datele.
