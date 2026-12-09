# MLS — maparea ecranelor și API

## Ecrane

| Ecran | Conținut | Sursă |
|---|---|---|
| 1 — Intrare | Sigla Λ și wordmark LAMBDA, pe fundalul machetei | Static |
| 2 — Campionat | Un singur card MLS, sigla ligii, „Major League Soccer”, „30 echipe” | Static |
| 3 — MLS | Lambda total MLS și un singur clasament cu toate echipele sortate după Λ | `matches`, `standings` |
| 4 — Echipe MLS | Clasament comun sortat descrescător după Lambda echipă, apoi sigla și numele echipei | `standings`, `teams`, `matches` |
| 5 — Echipă | Sigla și Lambda echipei; „Următoarele 3 meciuri”; „Ultimele 5 meciuri” | `teams`, `fixtures`, `fixtures_history`, snapshot Lambda |

## API

| Rută | Comportament |
|---|---|
| `GET /api/v1/leagues` | Un singur campionat: MLS |
| `GET /api/v1/mls/overview` | Sezonul cel mai nou din standings și media golurilor gazdelor + media golurilor oaspeților în acel sezon |
| `GET /api/v1/mls/standings/west` | `group_name = 'Western Conference'`, sezonul cel mai nou, un rând per `team_id`, ordonat după `rank` |
| `GET /api/v1/mls/standings/east` | `group_name = 'Eastern Conference'`, sezonul cel mai nou, un rând per `team_id`, ordonat după `rank` |
| `GET /api/v1/mls/teams/{team_id}` | Lambda echipă, următoarele 3 meciuri și ultimele 5 meciuri |

## Sigle

Siglele echipelor provin din `teams.logo`, asociate prin `team_id` cu echipele sezonului MLS din `standings`. `standings.team_logo` nu este folosit, deoarece este gol pentru echipele MLS verificate. Nu se generează URL-uri din nume și nu se folosesc sigle-placeholder. Imaginile sunt afișate libere, fără cerc sau fundal, la dimensiuni uniforme de 32×32 px (44×44 px în cardul mare). Sigla MLS de pe ecranul 2 este `https://media.api-sports.io/football/leagues/253.png`.

## Date și fusuri orare

- Meciuri programate: `fixtures.match_date` trebuie să fie strict în viitor; sortare crescătoare; maximum 3. Afișare `Europe/Berlin`.
- Meciuri jucate: numai `fixtures_history` cu `status_short = 'FT'`; afișare `America/New_York`.
- Sezonul nu este fixat în cod. Este ales `MAX(standings.season)` din toate rândurile MLS; echipele duplicate între conferințe sunt reunite după `team_id`.
- Identitatea echipelor se bazează pe ID, nu pe nume.

## Lambda și lipsa datelor

Formula activă este W20/P8. Lambda pe echipă este media dintre rata netezită de goluri marcate acasă și cea din deplasare. Lambda pe meci folosește formula cronologică documentată în `MLS_LAMBDA_V0_1.md`. Evaluarea este Poisson deviance față de media ligii. Nu există promovare automată.

Snapshot-urile programate sunt actualizate înainte de start și devin imuabile după kickoff, în `data/mls-usa/lambda/scheduled/`. Lambda retroactivă rămâne în directorul `historical/`. Istoricul insuficient afișează `—`. Lipsa accesului sau a programului afișează exact „Programul nu este disponibil încă”.

Nicio valoare demonstrativă din machetă nu este folosită ca dată reală. Nu există secțiune de Cupă, ponturi, cote sau recomandări.
