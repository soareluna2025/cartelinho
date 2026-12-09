# Lambda — arhitectură completă și inventarul unui meci de fotbal

> **Document de referință al proiectului Lambda**  
> Repository: `soareluna2025/cartelinho`  
> Director: `lambda-experimental/docs/`  
> Ramură de documentare: `feat/lambda-stage2-isolated-db`  
> Statut: arhitectură propusă + inventar de date + delimitarea implementării existente.  
>
> Acest document reunește două materiale complementare: inventarul celor 227 de tipuri de informații care pot descrie un meci de fotbal și arhitectura matematică și tehnică propusă pentru Lambda. Arhitectura descrisă ca propunere nu trebuie confundată cu funcționalități deja implementate sau aprobate pentru producție.

---

# Partea I — Arhitectura completă Lambda

## 1. Scopul proiectului

Lambda este un motor matematic independent, destinat estimării intensității ofensive a celor două echipe într-un meci de fotbal, înainte de începerea partidei.

Pentru fiecare meci, motorul urmărește să calculeze două valori:

- `λ_home`: numărul mediu de goluri pe care este estimat să le marcheze echipa gazdă;
- `λ_away`: numărul mediu de goluri pe care este estimat să le marcheze echipa oaspete.

Valoarea totală este:

`λ_total = λ_home + λ_away`

Lambda nu trebuie să copieze automat xG-ul unui furnizor. El trebuie să-și calculeze propriile valori λ din istoricul eligibil al meciurilor, din forța ofensivă și defensivă a echipelor și din mediul statistic al competiției. Datele xG de la furnizori pot fi analizate separat și pot deveni caracteristici ale unor modele experimentale numai după verificarea provenienței, acoperirii și disponibilității lor istorice.

Lambda este un motor pre-meci. Nu folosește scorul în desfășurare, evenimentele live sau informații apărute după momentul predicției pentru a calcula valoarea inițială a acelui meci.

## 2. Principiile fundamentale

1. **Separarea responsabilităților:** Elefant este memoria centrală a fotbalului; Lambda are propriul motor și propria bază operațională.
2. **O singură sursă centrală pentru istoricul fotbalistic:** Lambda citește datele comune din Elefant, fără să construiască o copie paralelă a întregului istoric.
3. **Independența matematică:** Lambda își calculează propriii coeficienți și propriile valori λ.
4. **Predicție strict pre-meci:** fiecare predicție folosește numai informațiile eligibile la momentul stabilit înainte de kickoff.
5. **Învățare după meci:** rezultatele și statisticile nou apărute pot îmbunătăți estimările viitoare, dar nu pot modifica retroactiv predicția înghețată pentru partida încheiată.
6. **Trasabilitate:** fiecare predicție trebuie să poată fi asociată cu versiunea modelului, coeficienții și limita temporală a datelor folosite.
7. **Fără valori inventate:** când istoricul sau acoperirea sunt insuficiente, rezultatul trebuie marcat indisponibil, nu înlocuit cu o estimare fabricată.
8. **Validare înainte de activare:** o formulă sau un parametru experimental nu devine activ doar pentru că obține un rezultat bun pe un eșantion retrospectiv.

## 3. Arhitectura generală

Sistemul este format din trei componente logice distincte:

- baza centrală de fotbal **Elefant**;
- baza operațională **Lambda**;
- motorul matematic **Lambda Engine**.

### Fluxul general de date

```mermaid
flowchart TD
    E["Elefant — baza centrală de fotbal"]
    H["Istoric eligibil: meciuri, echipe, competiții, rezultate și statistici"]
    LDB["Baza operațională Lambda"]
    C["Coeficienți de echipă"]
    K["Coeficienți de competiție"]
    P["Parametri și versiuni de model"]
    ENG["Lambda Engine"]
    PRE["Calcul pre-meci: λ_home și λ_away"]
    PR["Predicții și snapshot-uri în Elefant"]
    POST["Meci încheiat: rezultat și statistici noi"]
    NEXT["Recalcularea coeficienților pentru predicțiile viitoare"]

    E --> H
    H --> ENG
    ENG <--> LDB
    LDB --> C
    LDB --> K
    LDB --> P
    ENG --> PRE
    PRE --> PR
    E --> POST
    POST --> H
    POST --> NEXT
    NEXT --> LDB
```

Diagrama descrie arhitectura logică propusă. Ea nu afirmă că toate componentele sunt deja implementate în această formă.

### 3.1. Elefant — baza centrală de fotbal

Elefant păstrează datele fotbalistice comune proiectelor care au nevoie de ele. În funcție de acoperirea surselor, acestea pot include:

- meciuri, echipe, competiții, sezoane și stadioane;
- programul meciurilor și starea acestora;
- rezultate, scoruri și minute de joc;
- jucători, loturi, formații și participarea jucătorilor;
- goluri, șuturi, pase, posesie, dueluri, faze fixe și evenimente;
- statistici de echipă și de jucător;
- xG și alți indicatori furnizați de surse externe;
- coordonate, date de tracking și indicatori derivați, atunci când sunt disponibili;
- predicții și rezultatele evaluării acestora, conform contractului comun de date.

Elefant este sursa comună de istoric. Lambda citește din această bază informațiile necesare motorului său. Nu trebuie să copieze toate aceste date în baza operațională proprie.

**Regulă de acces:** Lambda citește Elefant. Nu modifică tabelele, schema sau datele Aloha/Elefant. Orice scriere aferentă Lambda se face în baza operațională Lambda sau în tabelele comune de predicții numai dacă există un contract explicit și o autorizare separată.

### 3.2. Baza operațională Lambda

Ținta arhitecturală propusă este ca baza operațională Lambda să păstreze exclusiv informațiile necesare funcționării și configurării modelului matematic:

- coeficienții calculați pentru echipe;
- coeficienții statistici ai competițiilor;
- parametrii și configurațiile versiunilor de model.

Ea nu trebuie să devină o a doua bază de date de fotbal. Nu este locul în care se duplică întregul istoric al meciurilor, jucătorilor, golurilor, șuturilor, posesiei sau evenimentelor.

Această structură reprezintă **ținta propusă**, nu descrierea integrală a bazei izolate existente în prezent. Implementarea actuală din repo păstrează și date sincronizate, snapshot-uri și înregistrări experimentale. O eventuală reorganizare către modelul operațional minimal este o sarcină distinctă și necesită aprobare explicită.

### 3.3. Lambda Engine

Motorul:

1. citește din Elefant istoricul eligibil pentru competiția și echipele analizate;
2. determină mediile de referință ale competiției;
3. calculează coeficienții ofensivi și defensivi ai echipelor;
4. regularizează valorile atunci când eșantioanele sunt mici;
5. salvează coeficienții și parametrii curenți în baza operațională Lambda;
6. combină coeficienții pentru a calcula `λ_home` și `λ_away` pentru un meci viitor;
7. transmite/salvează predicția în structura centrală de predicții, conform contractului de integrare;
8. după încheierea partidei, folosește rezultatul nou pentru recalibrări viitoare, fără să rescrie valorile pre-meci deja înghețate.

## 4. Structura propusă a bazei operaționale Lambda

Schema de mai jos este un model logic de referință. Numele și tipurile SQL exacte trebuie confirmate înainte de migrare sau implementare.

### 4.1. `lambda.team_coefficients`

Păstrează coeficienții calculați pentru o echipă, într-o competiție și într-un sezon.

| Câmp | Rol |
|---|---|
| `team_id` | Identificatorul echipei din Elefant |
| `competition_id` | Identificatorul competiției din Elefant |
| `season_id` | Identificatorul sezonului din Elefant |
| `attack_home` | Forța ofensivă a echipei în meciurile de acasă |
| `attack_away` | Forța ofensivă a echipei în deplasare |
| `defense_home` | Forța defensivă a echipei în meciurile de acasă |
| `defense_away` | Forța defensivă a echipei în deplasare |
| `attack_overall` | Indicator ofensiv general, dacă este validat |
| `defense_overall` | Indicator defensiv general, dacă este validat |
| `model_version` | Versiunea formulei care a generat coeficienții |
| `calculated_at` | Momentul calculării coeficienților |
| `data_cutoff_at` | Limita temporală a datelor eligibile folosite |

Identificatorii `team_id`, `competition_id` și `season_id` sunt referințe către entitățile din Elefant. Ei permit asocierea coeficienților cu echipele și competițiile fără duplicarea înregistrărilor descriptive.

Dacă bazele sunt fizic separate, integritatea acestor referințe trebuie verificată la nivelul aplicației; nu trebuie presupus că pot exista chei străine PostgreSQL între baze independente.

Coeficienții curenți pot fi recalculați și înlocuiți. Istoricul fiecărei predicții și valorile folosite la momentul ei trebuie păstrate în sistemul central de predicții, nu deduse ulterior din coeficienții curenți.

### 4.2. `lambda.competition_coefficients`

Păstrează mediul statistic al competiției, separat pe sezon atunci când datele permit.

| Câmp | Rol |
|---|---|
| `competition_id` | Identificatorul competiției din Elefant |
| `season_id` | Identificatorul sezonului din Elefant |
| `avg_home_goals` | Media golurilor marcate de gazde |
| `avg_away_goals` | Media golurilor marcate de oaspeți |
| `avg_total_goals` | Media totală a golurilor pe meci |
| `home_advantage` | Indicator al avantajului terenului propriu, dacă este estimat separat |
| `matches_count` | Numărul meciurilor eligibile folosite |
| `calculated_at` | Momentul calculării |
| `data_cutoff_at` | Limita temporală a datelor eligibile folosite |

Scopul este ca motorul să țină cont de diferențele dintre mediile competițiilor. Mediul statistic al MLS nu trebuie presupus identic cu cel din Serie A, Bundesliga sau alt campionat.

Mediile gazdelor și oaspeților includ deja diferența observată dintre teren propriu și deplasare. Dacă se introduce suplimentar un factor separat de avantaj al terenului propriu, acesta trebuie să reprezinte doar efectul rezidual și să fie testat astfel încât avantajul să nu fie numărat de două ori.

### 4.3. `lambda.model_parameters`

Păstrează parametrii configurației matematice.

| Parametru | Rol |
|---|---|
| `history_window` | Numărul maxim de observații istorice luate în calcul |
| `prior_strength` | Puterea regularizării către media competiției |
| `minimum_team_samples` | Numărul minim de observații necesare pentru coeficienții echipei |
| `minimum_league_samples` | Numărul minim de meciuri pentru o bază statistică validă a competiției |
| `recency_decay` | Regula de reducere a ponderii observațiilor vechi |
| `attack_weight` | Ponderea componentei ofensive, dacă modelul o cere |
| `defense_weight` | Ponderea componentei defensive, dacă modelul o cere |
| `opponent_adjustment` | Configurația ajustării în funcție de forța adversarilor |
| `home_advantage_weight` | Ponderea ajustării reziduale pentru teren propriu |
| `regularization` | Configurația regularizării suplimentare |
| `model_version` | Identificatorul versiunii formulei |
| `effective_from` | Momentul de la care configurația este valabilă |
| `calculated_at` | Momentul calculării sau publicării configurației |

Parametrii nu trebuie considerați optimi doar pentru că au fost aleși inițial. Ei trebuie calibrați prin backtesting cronologic și comparați cu un reper simplu.

## 5. Coeficienții matematici ai echipelor

Coeficienții descriu forța relativă a echipei în mediul competiției. Convenția trebuie să fie consecventă:

- coeficient ofensiv mai mare decât 1: atac peste media de referință;
- coeficient ofensiv mai mic decât 1: atac sub media de referință;
- coeficient defensiv mai mare decât 1: apărare mai puternică decât media, adică echipa primește mai puține goluri;
- coeficient defensiv mai mic decât 1: apărare mai slabă decât media.

### 5.1. Atac

O estimare brută a atacului pe teren propriu poate fi construită din raportul dintre golurile marcate de echipă acasă pe meci și media golurilor marcate de gazde în competiție:

`Attack_home_raw = GF_home_per_match / League_home_average`

Pentru deplasare:

`Attack_away_raw = GF_away_per_match / League_away_average`

### 5.2. Apărare

Pentru a păstra convenția în care un coeficient mai mare înseamnă apărare mai puternică:

`Defense_home_raw = League_away_average / GA_home_per_match`

`Defense_away_raw = League_home_average / GA_away_per_match`

În implementarea exactă, numitorii și mediile de referință trebuie alese consecvent cu rolul de teren și cu formula finală.

### 5.3. Regularizare pentru eșantioane mici

O echipă cu puține meciuri nu trebuie să primească un coeficient extrem doar pe baza a două sau trei rezultate.

O rată regularizată poate folosi:

`Rate_smoothed = (Observed_total + k × Competition_average) / (n + k)`

Unde:

- `Observed_total` este totalul observat pentru categoria respectivă;
- `n` este numărul observațiilor;
- `Competition_average` este rata de referință a competiției;
- `k` este puterea priorului, exprimată în echivalent de meciuri.

Cu cât `k` este mai mare, cu atât estimarea echipei este atrasă mai puternic către media competiției. Valoarea lui `k` trebuie validată, nu aleasă arbitrar.

### 5.4. Recența datelor

Meciurile recente pot avea relevanță mai mare decât cele vechi. O variantă de ponderare exponențială este:

`w_i = 2^(-t_i / h)`

Unde `t_i` reprezintă vechimea observației, iar `h` este timpul de înjumătățire al ponderii.

Ferestrele istorice și half-life-ul trebuie comparate în backtesting. Nu trebuie presupus că o fereastră mai scurtă este automat mai bună.

## 6. Calcularea valorilor λ pentru un meci

După calcularea coeficienților echipelor și ai competiției, motorul combină atacul unei echipe cu apărarea adversarului.

O formulă conceptuală de pornire este:

`λ_home = μ_home × A_home / D_away`

`λ_away = μ_away × A_away / D_home`

Unde:

- `μ_home`: media de referință a golurilor gazdelor în competiție;
- `μ_away`: media de referință a golurilor oaspeților în competiție;
- `A_home`: coeficientul ofensiv al gazdelor acasă;
- `A_away`: coeficientul ofensiv al oaspeților în deplasare;
- `D_home`: coeficientul defensiv al gazdelor acasă;
- `D_away`: coeficientul defensiv al oaspeților în deplasare.

Formula este o bază explicativă, nu o formulă finală validată. Definiția exactă a coeficienților și a mediilor trebuie să fie algebric compatibilă. Nu trebuie amestecate ratele brute, ratele regularizate și coeficienții relativi fără normalizare.

### Exemplu strict ilustrativ

Să presupunem, doar pentru a demonstra mecanismul, că o competiție are o medie de referință de 1,60 goluri pentru gazde și 1,25 pentru oaspeți. Atacul gazdelor, atacul oaspeților și coeficienții defensivi ai adversarilor sunt apoi combinați cu aceste medii prin formula aleasă.

Valorile rezultate sunt estimări matematice, nu scoruri garantate. Exemplul nu reprezintă o predicție reală pentru o partidă anume.

### 6.1. Interpretarea lui λ

λ reprezintă rata medie estimată a golurilor, nu numărul exact de goluri care va fi marcat și nici probabilitatea directă de câștig.

Într-un model Poisson simplu, după validarea ipotezelor:

`P(X = k) = e^(-λ) × λ^k / k!`

Această distribuție poate transforma λ într-o distribuție de probabilitate pentru numărul de goluri. Totuși, adecvarea distribuției Poisson, independența relativă a golurilor celor două echipe și eventualele ajustări pentru scoruri mici trebuie testate separat.

## 7. Datele folosite și limita temporală

Pentru fiecare predicție trebuie stabilită o limită temporală clară.

- Pentru un meci viitor, sunt eligibile numai datele care existau înainte de momentul de referință al predicției.
- Pentru backtesting, fiecare meci istoric trebuie tratat ca și cum predicția ar fi fost făcută înainte de kickoff.
- Rezultatul partidei analizate nu poate intra în istoricul folosit pentru predicția aceleiași partide.
- Informațiile apărute după kickoff nu pot fi folosite retroactiv în snapshot-ul pre-meci.
- O valoare xG preluată ulterior dintr-o sursă nu dovedește automat că acea valoare era disponibilă la momentul predicției istorice.

Două marcaje temporale sunt importante pentru coeficienți:

- `calculated_at`: când a calculat motorul coeficienții;
- `data_cutoff_at`: până la ce moment au fost eligibile datele-sursă.

Aceste câmpuri permit auditarea și detectarea scurgerilor de informații din viitor.

### 7.1. Snapshot-ul pre-meci

Pentru fiecare predicție trebuie păstrată o înregistrare imuabilă sau insert-only care să conțină cel puțin:

- identificatorul meciului;
- momentul predicției;
- `λ_home`, `λ_away` și `λ_total`;
- versiunea formulei;
- identificatorii/configurația coeficienților folosiți;
- `data_cutoff_at`;
- statutul și disponibilitatea estimării.

După kickoff, snapshot-ul nu se rescrie. Când partida este încheiată, rezultatul real poate fi asociat separat pentru evaluare.

## 8. Învățarea și actualizarea modelului

Învățarea este un proces repetat, nu o modificare arbitrară a formulei după fiecare rezultat.

Fluxul logic:

```mermaid
flowchart TD
    A["Meciurile și statisticile noi sunt înregistrate în Elefant"]
    B["Verificarea statusului, identității și calității datelor"]
    C["Selectarea observațiilor eligibile până la data-limită"]
    D["Recalcularea mediilor competiției"]
    E["Recalcularea coeficienților echipelor"]
    F["Salvarea coeficienților și parametrilor în baza Lambda"]
    G["Calcularea predicțiilor pentru meciurile viitoare"]
    H["Înghețarea snapshot-urilor pre-meci"]
    I["Evaluarea predicțiilor după încheierea meciurilor"]
    A --> B --> C --> D --> E --> F --> G --> H
    H --> I
    I --> A
```

Actualizarea rezultatelor permite evaluarea erorilor și îmbunătățirea viitoarelor estimări. Ea nu înseamnă că motorul trebuie să-și schimbe automat formula activă după fiecare rundă.

## 9. Calibrare și validare statistică

Toate componentele matematice trebuie comparate prin teste cronologice.

### 9.1. Separarea temporală

Datele trebuie împărțite în perioade în ordine temporală:

- antrenare pe date mai vechi;
- calibrarea parametrilor pe o perioadă anterioară perioadei de test;
- evaluare pe o perioadă ulterioară, care nu a fost folosită la alegerea parametrilor.

Nu se amestecă aleatoriu meciuri din trecut și viitor în seturile de antrenare și testare.

### 9.2. Parametri de testat

Pot fi comparate, între altele:

- ferestre istorice de 10, 20 sau 30 de meciuri;
- diferite valori ale priorului;
- half-life-uri diferite;
- numărul minim de observații pe echipă;
- numărul minim de meciuri ale competiției;
- ajustarea în funcție de forța adversarilor;
- ponderile atacului și apărării;
- avantajul rezidual al terenului propriu;
- regularizarea și tratarea promovărilor/echipelor noi.

Valorile trebuie selectate pe datele anterioare testului și raportate cu dimensiunea eșantionului și incertitudinea statistică.

### 9.3. Măsurarea performanței

Pentru predicția numărului de goluri se pot utiliza:

- Poisson deviance;
- log-loss pentru distribuțiile de goluri, acolo unde este potrivit;
- calibrarea distribuției predictive;
- erori medii și distribuția reziduurilor;
- comparația pereche pe aceleași meciuri cu un reper simplu.

O rată de câștig sau o precizie procentuală nu este, singură, o măsură suficientă pentru calitatea estimării λ.

### 9.4. Promovarea unei formule

O formulă experimentală devine activă numai după:

1. ipoteză și documentarea modificării;
2. verificarea surselor și a acoperirii;
3. backtesting cronologic fără leakage;
4. comparație pe aceleași partide cu formula activă și cu un reper;
5. teste automate;
6. verificarea stabilității pe competiții și sezoane;
7. aprobare explicită.

Nu se promovează automat un candidat doar pentru că a avut o devianță mai mică pe un eșantion restrâns.

## 10. Interfața Lambda — structura informațională

Această secțiune descrie organizarea funcțională cunoscută a interfeței. Nu reprezintă o solicitare de redesign și nu autorizează adăugarea de elemente vizibile.

### 10.1. Intrarea în aplicație

Pagină de intrare/identitate vizuală Lambda, cu simbolul Λ și denumirea LAMBDA. Rolul ei este să introducă aplicația și să conducă utilizatorul către selecția competiției.

### 10.2. Selectarea țării și a competiției

Pagina prezintă țările și competițiile disponibile. În implementarea documentată, SUA este o intrare activă pentru MLS. Italia apare cu Serie A și Serie B ca opțiuni pregătite/placeholder, nu ca motoare de competiție active.

Selectarea unei competiții trebuie să deschidă numai un motor care este efectiv înregistrat și are date eligibile. O competiție neimplementată nu trebuie prezentată ca și cum ar avea un calcul Lambda funcțional.

### 10.3. Pagina competiției MLS

Pagina MLS centralizează informațiile competiției, inclusiv mediile istorice descriptive disponibile, indicatorii Lambda calculați și accesul la clasamente și echipe.

Trebuie păstrată distincția dintre:
- statisticile istorice descriptive, cum ar fi media golurilor reale;
- valorile λ calculate pentru meciuri;
- pozițiile oficiale din clasamentul competiției.

O medie istorică de goluri nu trebuie afișată sau interpretată ca predicție pentru un meci viitor.

### 10.4. Clasamentele MLS

Sunt două perspective diferite:

- **MLS TOTAL:** toate cele 30 de echipe, ordonate după indicatorul Lambda al echipei atunci când istoricul este suficient;
- **MLS WEST / MLS EAST:** pozițiile oficiale în conferințele de Vest și Est.

Clasamentul Lambda exprimă un indicator matematic al forței ofensive estimate. Clasamentul oficial exprimă poziția sportivă în competiție. Cele două nu trebuie confundate și nici unul nu trebuie să îl rescrie pe celălalt.

Dacă valoarea unei echipe nu poate fi calculată, ea trebuie marcată ca indisponibilă și nu trebuie inventată.

### 10.5. Profilul echipei

Pagina echipei reunește:

- numele și identitatea echipei;
- indicatorul Lambda al echipei;
- următoarele trei meciuri programate;
- ultimele cinci meciuri încheiate;
- valorile λ ale echipei și ale adversarilor, atunci când există snapshot-uri pre-meci valide;
- separarea clară între informația istorică și estimarea pentru meciurile viitoare.

Valorile λ pentru un meci trebuie să fie asociate acelui meci și versiunii de model folosite. Nu se deduc dintr-un indicator general al echipei dacă nu există o predicție specifică partidei.

### 10.6. Pagina individuală a meciului

Pagina meciului prezintă contextul și datele disponibile pentru partida selectată:

- echipele, scorul sau ora programată;
- λ pentru gazde, total și oaspeți, dacă există o estimare pre-meci validă;
- informațiile generale ale meciului;
- evenimentele înregistrate;
- statisticile meciului;
- forma recentă a celor două echipe;
- confruntările directe (H2H), dacă există date valide.

Pentru meciurile încheiate, scorul și statisticile reale trebuie diferențiate vizual și semantic de valorile λ calculate înainte de kickoff. Rezultatul real nu trebuie confundat cu estimarea inițială.

### 10.7. Reguli generale ale interfeței

- Datele indisponibile se afișează ca indisponibile, nu ca zero.
- O valoare istorică nu este prezentată ca predicție.
- O valoare experimentală nu este prezentată ca formulă activă.
- Statistica unui furnizor trebuie să-și păstreze proveniența.
- Interfața nu trebuie să sugereze acoperire pentru competiții care nu au motor activ.
- Descrierea de aici documentează structura cunoscută; nu autorizează schimbări de UI.

## 11. Surse de date și proveniență

Sursele trebuie evaluate în funcție de competiție, tipul datelor, acoperire, licență și disponibilitate istorică.

### 11.1. ASA — competiții din SUA și Canada

American Soccer Analysis este sursă prioritară de evaluat pentru competițiile nord-americane în care are acoperire, inclusiv MLS și alte competiții americane/canadiene acoperite de seturile sale de date.

Datele ASA, inclusiv xG, trebuie păstrate cu proveniența și licența lor. Existența unui câmp xG nu înseamnă automat că el intră în formula Lambda activă.

### 11.2. OpenPlay — istoric de evenimente și xG

OpenPlay este o sursă prioritară de evaluat pentru seturi istorice gratuite disponibile prin GitHub, în special pentru evenimente, xG, coordonate și acoperirea competițiilor europene și internaționale.

Datele sunt distribuite în principal ca fișiere istorice, inclusiv Parquet, și pot fi consumate prin instrumente precum Python sau DuckDB. Nu trebuie descris ca un API live dacă accesul efectiv este prin fișiere istorice.

Atribuirea licenței, inclusiv CC BY 4.0 acolo unde se aplică setului folosit, trebuie păstrată.

### 11.3. Alte surse posibile

- **StatsBomb Open Data:** competiții și sezoane istorice selectate, evenimente și coordonate, xG pentru șuturi și date 360 pentru unele partide.
- **Understat:** date istorice de shot xG pentru anumite ligi; accesul și condițiile de utilizare trebuie verificate.
- **OpenLigaDB:** sursă suplimentară pentru program și rezultate din Germania, fără aceeași profunzime de evenimente și xG.
- **11footy Dataset:** set istoric SQLite/CSV pentru competiții europene și internaționale; licența CC BY-NC 4.0 impune atenție la utilizarea comercială.

Nicio sursă nu trebuie considerată universală. Pentru fiecare set se documentează competițiile, sezoanele, câmpurile, rata de acoperire, calitatea, licența și metoda de reconciliere cu identificatorii din Elefant.

## 12. Separarea Lambda de Aloha

- Aloha și Lambda sunt proiecte distincte, cu motoare și logică de calcul independente.
- Elefant este baza centrală de fotbal comună.
- Lambda citește datele din Elefant și nu modifică baza sursă.
- Lambda păstrează în propria bază operațională coeficienții și parametrii modelului, conform țintei arhitecturale.
- Predicțiile și rezultatele lor se păstrează în sistemul central de predicții, conform contractului de integrare.
- O modificare Lambda nu trebuie să schimbe codul, schema sau datele Aloha.
- Nu se efectuează deploy, migrare, recalculare sau schimbare de formulă fără instrucțiune și aprobare explicită.

## 13. Starea implementării existente versus arhitectura propusă

Această distincție este esențială. Documentația nu trebuie să transforme o intenție arhitecturală în afirmația falsă că funcționalitatea există deja.

### 13.1. Fapte observate în repo la momentul redactării

- Proiectul Lambda este în `lambda-experimental/`.
- Ramura examinată este `feat/lambda-stage2-isolated-db`.
- Motorul de competiție implementat este MLS, cu `league_id=253`.
- Baza PostgreSQL Lambda este izolată de baza centrală Elefant.
- Codul actual sincronizează date de meci în baza izolată Lambda.
- Motorul MLS activ folosește goluri istorice și coeficienți separați acasă/deplasare; ASA xG și xG din statisticile Elefant sunt păstrate ca surse experimentale separate, nu sunt intrări ale formulei active.
- Contractul logic observat descrie versiunea `mls-lambda-w20-p8-v1`.
- Formula curentă folosește maximum 20 de observații și un prior de 8 meciuri; cere minimum 3 observații în fiecare categorie de atac/apărare și minimum 30 de meciuri de ligă.
- Calculul istoric exclude meciurile din aceeași zi UTC și din viitor, ca regulă conservatoare împotriva leakage-ului.
- Există logică pentru snapshot-uri pre-meci, evaluare și experimente shadow.
- Interfața și API-ul descrise în README sunt orientate în prezent către MLS.

Acestea sunt detalii ale implementării existente, nu dovada că setările statistice sunt optime.

### 13.2. Ținta arhitecturală propusă

- Baza operațională Lambda să fie redusă la coeficienți de echipă, coeficienți de competiție și parametri de model.
- Istoricul fotbalistic să fie citit din Elefant, nu duplicat integral în Lambda.
- Predicțiile și rezultatele să rămână în sistemul central de predicții.
- Fiecare predicție să păstreze valorile λ, versiunea modelului și limita temporală a datelor.
- Formula să fie validată cronologic înainte de promovare.
- Interfața existentă să fie păstrată neschimbată în lipsa unei aprobări separate.

### 13.3. Neconcordanță de versiune documentară

README-ul proiectului menționează modelul v2 în unele explicații, în timp ce contractul logic MLS și contractul API identifică formula activă drept `mls-lambda-w20-p8-v1`. Înainte ca o versiune să fie declarată definitivă, această neconcordanță trebuie reconciliată în documentația și codul proiectului. Nu se presupune că eticheta v2 este formula activă doar pe baza README-ului.

## 14. Ordinea recomandată a etapelor viitoare

Aceasta este o propunere de organizare, nu o autorizare de implementare:

1. Confirmarea contractului de citire din Elefant: tabele, identificatori, câmpuri, fusuri orare și reguli de calitate.
2. Confirmarea structurii țintă a bazei operaționale Lambda.
3. Clarificarea versiunii formulei active și a diferențelor dintre documentație și cod.
4. Definirea exactă a formulei și a convențiilor coeficienților.
5. Construirea unui benchmark cronologic reproductibil.
6. Compararea parametrilor și a surselor suplimentare pe aceleași meciuri.
7. Auditarea integrității temporale și a provenienței datelor.
8. Aprobarea separată a oricărei migrări sau schimbări a motorului.
9. Verificarea interfeței existente fără adăugarea de elemente neaprobate.

---

# Partea a II-a — Inventarul unui meci de fotbal

## 15. Scopul inventarului

Inventarul descrie 227 de tipuri de informații care pot caracteriza un meci de fotbal. El separă identitatea partidei, rezultatul, echipele și jucătorii, evenimentele, statisticile agregate, indicatorii avansați, coordonatele și datele de tracking.

**Important:** inventarul este orientativ. Nu toate câmpurile sunt disponibile pentru fiecare competiție sau furnizor. Unele sunt date brute, altele sunt evenimente individuale, statistici agregate sau indicatori derivați care pot fi calculați. Datele de tracking necesită surse specializate.

## A. Identitatea și organizarea meciului

1. ID-ul meciului.
2. ID-ul competiției.
3. ID-ul sezonului.
4. Numele competiției.
5. Țara.
6. Etapa sau runda.
7. Grupa.
8. Turul sau returul.
9. Data meciului.
10. Ora de început.
11. Fusul orar.
12. Stadionul.
13. ID-ul stadionului.
14. Orașul.
15. Țara stadionului.
16. Numărul spectatorilor.
17. Arbitrul principal.
18. Arbitrii asistenți.
19. Arbitrul VAR.
20. Starea meciului.

## B. Rezultatul și timpul de joc

21. Scorul gazdelor.
22. Scorul oaspeților.
23. Scorul la pauză.
24. Scorul după 90 de minute.
25. Scorul după prelungiri.
26. Rezultatul loviturilor de departajare.
27. Câștigătoarea.
28. Minutele de prelungire din prima repriză.
29. Minutele de prelungire din a doua repriză.
30. Durata efectivă a jocului.
31. Începutul și sfârșitul fiecărei reprize.
32. Pauzele și întreruperile.

## C. Echipe și formații

33. ID-ul echipei gazdă.
34. ID-ul echipei oaspete.
35. Antrenorul gazdelor.
36. Antrenorul oaspeților.
37. Formația inițială.
38. Formația tactică.
39. Primul 11.
40. Rezervele.
41. Căpitanul.
42. Poziția fiecărui jucător.
43. Numărul de pe tricou.
44. Schimbările de formație în timpul meciului.

## D. Jucători și participarea lor

45. ID-ul jucătorului.
46. Numele.
47. Vârsta sau data nașterii.
48. Naționalitatea.
49. Poziția.
50. Minutele jucate.
51. Minutele intrării pe teren.
52. Minutele ieșirii de pe teren.
53. Titular sau rezervă.
54. Statutul de jucător eliminat.
55. Accidentări.
56. Absențe.
57. Suspendări.

## E. Goluri și faze decisive

58. Goluri.
59. Autorul golului.
60. Jucătorul care oferă pasa decisivă.
61. Minutul golului.
62. Secunda evenimentului.
63. Goluri din penalty.
64. Autogoluri.
65. Goluri anulate.
66. Motivul anulării.
67. Goluri din lovituri libere.
68. Goluri din cornere.
69. Goluri din contraatac.
70. Goluri după acțiuni poziționale.

## F. Șuturi și ocazii

71. Numărul total de șuturi.
72. Șuturi pe poartă.
73. Șuturi pe lângă poartă.
74. Șuturi blocate.
75. Șuturi în bară sau transversală.
76. Șuturi din interiorul careului.
77. Șuturi din afara careului.
78. Poziția X a șutului.
79. Poziția Y a șutului.
80. Distanța față de poartă.
81. Unghiul șutului.
82. Jucătorul care a șutat.
83. Piciorul folosit.
84. Lovitura cu capul.
85. Situația atacului.
86. Șut din penalty.
87. Șut după centrare.
88. Șut după pasă filtrantă.
89. Șut după recuperare.
90. Șut după fază fixă.
91. Rezultatul șutului.
92. Poziția în care mingea a ajuns în poartă.

## G. xG și indicatori avansați

93. xG pentru fiecare șut.
94. xG total al echipei gazdă.
95. xG total al echipei oaspete.
96. xG pe jucător.
97. xG din penalty.
98. xG fără penalty.
99. xGOT.
100. xA.
101. xPoints.
102. Goluri așteptate raportate la golurile reale.
103. Diferența dintre xG și goluri.
104. Calitatea ocaziilor mari.
105. Probabilitatea de gol în funcție de context.

## H. Pase și construcția atacului

106. Numărul total de pase.
107. Pase reușite.
108. Pase greșite.
109. Procentajul de precizie.
110. Pase lungi.
111. Pase scurte.
112. Pase verticale.
113. Pase progresive.
114. Pase în ultima treime.
115. Pase în careu.
116. Pase-cheie.
117. Pase decisive.
118. Centrări.
119. Centrări reușite.
120. Pase filtrante.
121. Pase între liniile adverse.
122. Pase înapoi.
123. Pase laterale.
124. Pase sub presiune.

## I. Dribling și posesie

125. Driblinguri încercate.
126. Driblinguri reușite.
127. Driblinguri nereușite.
128. Jucători depășiți.
129. Atingeri ale mingii.
130. Atingeri în careul advers.
131. Pierderi de posesie.
132. Recuperări ale posesiei.
133. Durata posesiei.
134. Posesie în propria jumătate.
135. Posesie în jumătatea adversă.
136. Posesie în ultima treime.

## J. Apărare și recuperare

137. Tackling-uri.
138. Tackling-uri reușite.
139. Intercepții.
140. Degajări.
141. Blocaje.
142. Dueluri câștigate.
143. Dueluri pierdute.
144. Dueluri aeriene.
145. Dueluri la sol.
146. Recuperări.
147. Recuperări în jumătatea adversă.
148. Presiuni asupra adversarului.
149. Presiuni reușite.
150. Faulturi defensive.
151. Greșeli care duc la șut.
152. Greșeli care duc la gol.

## K. Portari

153. Parade.
154. Șuturi înfruntate.
155. Goluri primite.
156. Goluri prevenite.
157. xGOT înfruntat.
158. Ieșiri pe centrări.
159. Degajări cu piciorul.
160. Pase ale portarului.
161. Precizia paselor.
162. Distribuții lungi.
163. Poziționarea portarului.
164. Poziția portarului în momentul șutului.

## L. Faze fixe

165. Cornere.
166. Lovituri libere.
167. Auturi.
168. Penalty-uri.
169. Lovituri libere directe.
170. Lovituri libere indirecte.
171. Șuturi din faze fixe.
172. Ocazii create din faze fixe.
173. Goluri din faze fixe.

## M. Disciplină și incidente

174. Faulturi.
175. Faulturi suferite.
176. Cartonașe galbene.
177. Cartonașe roșii.
178. Al doilea galben.
179. Eliminări directe.
180. Offside-uri.
181. Proteste.
182. Întreruperi.
183. Accidentări.
184. Intervenții VAR.
185. Decizii VAR.
186. Schimbări de jucători.

## N. Dimensiunea tactică

187. Bloc defensiv.
188. Linie defensivă.
189. Înălțimea presiunii.
190. Intensitatea presiunii.
191. Contraatacuri.
192. Atacuri poziționale.
193. Tranziții defensive.
194. Tranziții ofensive.
195. Zone de atac.
196. Zone de recuperare.
197. Zone de presiune.
198. Lățimea echipei.
199. Distanța dintre linii.
200. Ocuparea spațiilor.

## O. Coordonate și tracking

201. Coordonatele mingii.
202. Coordonatele fiecărui jucător.
203. Poziția portarilor.
204. Poziția fundașilor.
205. Distanța dintre jucători.
206. Viteza jucătorilor.
207. Distanța alergată.
208. Sprinturi.
209. Accelerații.
210. Decelerații.
211. Poziționarea echipei.
212. Hărți de căldură.
213. Traiectoria mingii.
214. Traiectoria jucătorilor.

## P. Indicatori statistici derivați

215. PPDA.
216. Field tilt.
217. Expected threat (xT).
218. Packing.
219. Progressive carries.
220. Deep completions.
221. Secvențe de atac.
222. Atacuri periculoase.
223. Momentum.
224. Calitatea presiunii.
225. Eficiența tranzițiilor.
226. Eficiența atacurilor.
227. Eficiența defensivă.

---

## 16. Cum trebuie folosit inventarul în proiectul Lambda

Inventarul este un catalog al informațiilor posibile, nu o listă de câmpuri care trebuie toate importate în baza operațională Lambda.

Rolul lui este să ajute la:

- verificarea câmpurilor deja disponibile în Elefant;
- identificarea surselor externe care pot completa informațiile lipsă;
- evaluarea acoperirii pe competiție și sezon;
- alegerea caracteristicilor care pot îmbunătăți modelul;
- separarea datelor brute de statisticile agregate și indicatorii calculați;
- documentarea provenienței fiecărui câmp;
- evitarea duplicării inutile a datelor în Lambda.

Pentru fiecare caracteristică folosită de motor trebuie să se cunoască definiția, sursa, acoperirea, momentul disponibilității și regulile de tratare a valorilor lipsă.

Prezența unui element în inventar nu înseamnă că Lambda îl folosește în formula activă. O caracteristică devine input al modelului numai după verificare, testare cronologică și aprobare.

## 17. Regula finală de interpretare

**Inventarul descrie ce informații pot exista despre un meci. Arhitectura Lambda descrie cum sunt organizate și folosite aceste informații pentru a calcula coeficienți și valori λ pre-meci.**

Elefant rămâne memoria centrală a fotbalului. Baza operațională Lambda păstrează configurația matematică și coeficienții modelului, conform arhitecturii țintă. Lambda Engine citește istoricul eligibil, calculează estimările și păstrează trasabilitatea fiecărei predicții. Rezultatele meciurilor încheiate pot îmbunătăți predicțiile viitoare, dar nu pot rescrie trecutul.

---

## Documente tehnice complementare

Acest document principal trebuie citit împreună cu documentele tehnice existente, care descriu implementarea și contractele observate:

- [README Lambda](../README.md)
- [Contractul logic MLS — implementarea observată](MLS-LAMBDA-LOGIC-CONTRACT.md)
- [Contractul API Lambda](API_CONTRACT.md)
- [Inventarul original în format text](../../docs/inventarul-unui-meci-de-fotbal.txt)

Documentul de față reunește inventarul în format Markdown și arhitectura completă propusă. Fișierul original TXT este păstrat ca sursă istorică și nu este modificat.
