# Lambda MLS — progres tehnic

Ultima actualizare: 2026-12-08
Branch: \`feat/lambda-stage2-isolated-db\`
Baza de lucru verificată: \`baa8c03565073fee37d3d0c43837e2cbc845f761\`
Scope: exclusiv \`lambda-experimental/\` și workflow-urile Lambda.

## E1 — Reprogramări și rollback

Stare: GATA. Ambele workflow-uri CI au fost verzi pe commitul \`32999c1b3c4707b534f56bec951a05dc3759544e\`.
- Lambda Experimental CI: SUCCESS (\`48150834542\`).
- Lambda Existing Install Updater Integration CI: SUCCESS (\`48150834584\`).
- Cheia primară \`lambda_snapshots(fixture_id)\` rămâne neschimbată; istoricul reprogramărilor este separat.
- Testul PostgreSQL verifică actualizarea snapshotului, arhivarea și blocarea modificărilor arbitrare.
- AlohaScan și baza sursă nu au fost modificate; instalarea pe server nu a fost executată.

## E2 — Clasificarea istoricului MLS cu ASA

Stare: GATA. Ambele workflow-uri CI sunt verzi pe același commit \`baa8c03565073fee37d3d0c43837e2cbc845f761\`.
- Lambda Experimental CI: SUCCESS (\`48157265420\`).
- Lambda Existing Install Updater Integration CI: SUCCESS (\`48157265404\`).
- Sursa autoritară pentru istoricul MLS este \`ASA.games.knockout_game\`; nu se folosește \`round\` pentru meciurile istorice.
- Sincronizarea ASA citește secvențial \`games\` și \`games/xgoals\` pentru 2018–2026, fără acumularea tuturor sezoanelor în memorie.
- Meci potrivit ASA: \`knockout_game=true\` => playoff; \`false\` => regular, indiferent de dată. Sunt păstrate și playoff-urile din timpul sezonului, inclusiv în 2020.
- Meci istoric fără potrivire: regular numai dacă kickoff-ul nu depășește ultimul kickoff regular ASA al sezonului și ambele echipe apar în meciurile regular ASA. Restul sunt excluse.
- Meci viitor: \`round\` dacă există; fără câmp este regular provizoriu și va fi reclasificat la apariția în ASA. Coloana sursă \`round\` este opțională.
- Controlul regular ASA se face separat pe fiecare sezon, toleranță maximă 2%. Dacă un sezon eșuează, jobul raportează eroarea și nu înlocuiește nicio clasificare istorică existentă.
- Raportul jobului include regular, playoff, excluse și nepotrivite pentru fiecare sezon. Filtrul se aplică numai calculelor; sincronizarea și ecranele păstrează toate meciurile.
- Valori de referință verificate pe server: 2024 — 493 regular / 29 playoff; 2025 — 510 / 30; 2026 — 510 / 25.
- Testul de instalare/rollback folosește fixture-uri ASA sintetice pentru toate sezoanele 2018–2026 și verifică un playoff marcat \`knockout_game=true\` deși \`round\` spune Regular Season.
- Nicio instalare nu a fost executată pe server; AlohaScan și baza sursă nu au fost modificate.

## E3 — Reper 12 luni și Poisson ajustat după adversar

Stare: implementare în branch; CI-ul pentru această etapă urmează. Formula activă rămâne \`mls-lambda-w20-p8-v1\`; nu există promovare automată.
- Reperul ligii este mobil pe ultimele 12 luni, cu medii separate pentru golurile gazdelor și oaspeților.
- Candidat nou: model Poisson simultan cu ratinguri de atac și vulnerabilitate defensivă ajustate după adversar, estimate iterativ până la convergență.
- Recency: half-life 90/180/365 zile. Shrinkage: prior de 4/8/12 pseudo-meciuri. Home advantage este păstrat prin ratele separate gazde/oaspeți.
- Selecția parametrilor folosește numai sezonul anterior celui evaluat; testele 2024, 2025 și 2026 sunt cronologice și fără rezultate viitoare.
- Toate variantele sunt evaluate pe exact același eșantion; raportul include devianță Poisson vs reper și formula activă, medii Lambda/goluri reale, benzi Lambda mică/medie/mare și ratingurile pe echipă.
- O versiune este eligibilă numai dacă bate atât reperul de 12 luni, cât și formula activă în validare și în test pentru toate cele trei sezoane. Testul este poartă finală, nu este folosit la alegerea parametrilor.
- Rezultatele rămân în benchmark/calibrare backend; nu se schimbă UI-ul sau formula activă.
- CI validează logica pe fixture-uri de test; benchmarkul 2024–2026 nu a fost executat pe baza reală de pe server în această sesiune. Nu declar un candidat superior și nu activez nicio formulă fără acel rezultat.

## Etape ulterioare
- E4: implementat în benchmarkul cronologic. Ratingul este calculat direct din ținta mixtă goluri+xG pentru fiecare greutate și sursă: Match Stats, ASA și combinat (media celor două xG doar când toate valorile sunt disponibile). xG absent/invalid revine la goluri; nu există dublă blenduire a ratingului. La tranziția de sezon, istoricul echipei este contractat 25% spre media ligii separată pe venue; echipele noi pornesc din priorul ligii. Selecția folosește exclusiv sezonul anterior. CI testează fallback, rating venue-specific, shrinkage și sursele independente.
- E5: integrate și evaluate separat: odihnă, distanță, altitudine, cartonaș roșu/second-yellow și penalty-uri din ultimul meci FT al fiecărei echipe. Evenimentele sunt citite din `usa_mls.match_events`, cu dată strict anterioară meciului; lipsa evenimentelor rămâne NULL, nu este convertită în zero. Candidații folosesc ratingul de bază pe observațiile fără valoare și nu sunt selectabili dacă validarea nu are acoperire minimă. Factorul absențe confirmate este reprezentat în motor și în audit, dar nu există un feed de absențe/accidentări verificat în sursele sincronizate; acoperirea este zero și selecția sa este blocată. Nu deducem suspendări sau accidentări din evenimente.
- E6: implementat pentru CI și instalare. Benchmarkul săptămânal expune `same_match_comparison` cu toate valorile de parametri E3/E4/E5 pe eșantionul comun: reper 12 luni, formula activă, candidat, devianță, diferență pereche vs reper și CI95, medie Lambda gazde/oaspeți, goluri reale și N. Intervalul nu este raportat pentru N=1. Jobul zilnic `learning_job` execută după recalcularea reușită `mls_shadow`: snapshot insert-only pentru formula activă și candidat mixt goluri+xG și E3 opponent-adjusted, apoi aplică ponderile E5 selectate pe validarea sezonului anterior și folosite numai dacă trec poarta de eligibilitate în toate cele trei sezoane; după FT atașează scorul real fără a rescrie valorile pre-meci și emite devianța pereche, CI95 și mediile Lambda/goluri pe rol. Configurația se încarcă din ultimul rezultat de calibrare reușit; la prima rulare se folosesc fallback-uri sigure. Tabelul izolat `usa_mls.shadow_predictions` este adăugat prin migrarea 007, cu ACL pentru lambda_sync/lambda_web. Updaterul existent cere migrarea 007 și aplică toate migrările numerotate. UI afișează atribuirea ASA: `xG: American Soccer Analysis, CC BY-SA 4.0`. Comanda de instalare rămâne `sudo bash /opt/lambda-experimental/deploy/update-existing-install.sh`.
- E6 hardening: jobul zilnic rulează sub identitatea existentă lambda_sync, dar forțează tranzacția de citire la READ ONLY (nu depinde de passfile-ul lambda_web). Candidate formula version include sursa/greutatea xG, parametrii E3, fereastra și ponderile E5. Scoring-ul shadow compară numai perechi active/candidat cu același fixture și kickoff; nu creează snapshot la sau după ora exactă a meciului. Parametrii sunt încărcați din ultimul raport de calibrare reușit și trec poarta de eligibilitate pentru toate cele trei sezoane.
- CI: testele sintetice acoperă motorul mixed-target, E5 cu evenimente pre-meci, CI pereche, snapshot-uri imutabile, scoring post-meci, migrare și integrarea în jobul zilnic. Cifrele reale 2024–2026 și evoluția predicțiilor shadow sunt produse după instalare/sincronizare pe server; nu sunt fabricate în CI. Formula activă nu este modificată și nu există promovare automată.

Nu s-a rulat instalarea pe server. Nu s-a schimbat frontend-ul sau formula activă. Nu s-a atins AlohaScan.
