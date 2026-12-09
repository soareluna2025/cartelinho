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
- E4: integrare în branch. Ratingurile sunt reconstruite cronologic pentru fiecare sursă (match_stats_xg, ASA xG) și greutate, cu țintă mixtă goluri+xG; observațiile fără xG folosesc golurile. Candidatul combinat este media egală a celor două surse numai când ambele au valori complete. La schimbarea sezonului, istoricul echipelor este micșorat cu 25% spre media ligii separată pe venue; echipele noi pornesc implicit de la media ligii prin priorul motorului. Parametrii sunt selectați pe sezonul anterior. Testele deque au fost corectate cu list(...); Testele dedicate verifică fallback-ul goluri-only, istoricul venue-specific, shrinkage-ul și existența celor trei candidați xG. CI-ul complet pentru integrare este în așteptare.
- E5: disponibile în query și testate ca factori pre-meci: diferența zilelor de odihnă, distanța de deplasare și diferența de altitudine. Absențele, cartonașele roșii și penalty-urile anterioare nu au fost integrate: branch-ul nu conține surse/tabele confirmate pentru aceste date; nu se inventează câmpuri sau join-uri. Acești factori rămân neevaluați.
- E6: benchmarkul existent scrie rezultatele experimentale exclusiv prin connect_lambda_writer în usa_mls.test_results din baza Lambda izolată, fără acces de scriere la baza sursă. Nu există în acest branch o implementare verificată de job zilnic shadow cu snapshot pre-meci înghețat și scoring post-meci; nu se declară E6 complet. Nici benchmarkul real 2024–2026 și nici instalarea pe server nu au fost executate în această sesiune.

Nu s-a rulat instalarea pe server. Nu s-a schimbat frontend-ul sau formula activă. Nu s-a atins AlohaScan.
