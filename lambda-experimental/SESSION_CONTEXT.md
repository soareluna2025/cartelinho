# Lambda Experimental — Session Context

> Persistent handoff document. Read this file at the start of every work session and update it at the end.
>
> **Last updated:** 2026-12-06 (FastAPI/Uvicorn dependencies installed and verified)  
> **Repository:** `soareluna2025/cartelinho`  
> **Working branch:** `lambda-experimental-foundation`  
> **Server project path:** `/opt/lambda-experimental`

## 1. Purpose

Build Lambda Experimental as a separate, multi-league football analysis platform. It is not a replacement for AlohaScan and must remain operationally independent from AlohaScan.

First selected engine:
- `mls-usa` — Major League Soccer, USA.

No other league is currently selected or assigned an implementation order. The user will explicitly decide which league is added next and when.

Each engine has its own league-specific calculations, configuration, analysis lifecycle, outputs, health and activity. Shared platform services provide the common API, engine registry, contracts and frontend shell.

## 2. Non-negotiable safety boundaries

### AlohaScan
- Do not modify, interrupt, restart, stop, reload or reconfigure AlohaScan.
- Do not modify anything under `/root/scannerv2`.
- Do not modify Aloha files, configuration, deployment, PM2 processes, Nginx, firewall or system services.
- Never use broad/global process commands that could affect Aloha.
- Lambda must run separately under `/opt`, on its own process and port.
- If an operation could affect Aloha, stop and request explicit approval before doing it.

### Shared PostgreSQL database
- Database: `elefant` (shared with AlohaScan).
- Lambda access is strictly read-only: SELECT only.
- Prohibited: INSERT, UPDATE, DELETE, UPSERT, TRUNCATE, CREATE, ALTER, DROP, migrations, triggers, functions, schema or permission changes.
- Do not use privileged Aloha credentials unless read-only enforcement is verified.
- If a dedicated read-only role or grant change is needed, stop and request explicit approval.
- Never expose database credentials to the frontend or commit secrets to GitHub.

### Server operations
- Deployment and project files belong under `/opt/lambda-experimental`.
- Inspect before installing or changing anything.
- Do not overwrite or delete existing server content.
- Do not install packages globally or change system Python packages.
- User executes commands through Termius; every supplied shell command must be a single line.
- Keep the work incremental and report exactly what was inspected or changed.
- Do not expose Lambda publicly or change Nginx/firewall without an explicit approved plan.

## 3. Tooling and responsibilities

- **GitHub:** source of truth for Lambda code and documentation.
- **Figma:** visual design reference and UI mapping.
- **Vultr `/opt/lambda-experimental`:** separate Lambda runtime and deployment.
- **PostgreSQL `elefant`:** read-only source data.
- **Termius:** user-operated server terminal; one-line commands only.

Data flow:
`API-Football → AlohaScan PostgreSQL → Lambda Experimental → Lambda Dashboard`

API-Football is the external football-data provider feeding the existing Aloha data. Lambda's internal API is the interface consumed by its dashboard. Lambda does not replace API-Football and must not change Aloha.

## 4. Architecture and implementation status

The intended architecture is documented in:
- `lambda-experimental/docs/ARCHITECTURE.md`
- `lambda-experimental/docs/API_CONTRACT.md`
- `lambda-experimental/docs/MLS_DASHBOARD_MAPPING.md` (first selected dashboard)
- `lambda-experimental/docs/ECUADOR_DASHBOARD_MAPPING.md` (older draft; not the active first-engine mapping)

The API contract is a proposal, not an implemented service. Initial endpoints are read-only GET endpoints under `/api/v1`, including engine registry, status, overview, trend, activity, matches, match detail and events.

The frontend must call the Lambda API only; it must never connect directly to PostgreSQL.

A minimal FastAPI application skeleton exists at `lambda-experimental/backend/platform/api/main.py` with `GET /health`. Python syntax, FastAPI import/routes and OpenAPI generation have been verified. No Uvicorn service has been started; no versioned `/api/v1` endpoints, frontend, MLS calculation code, database adapter or live dashboard connection have been implemented. Do not describe proposed endpoints or features as operational.

## 5. Figma reference

Existing legacy Figma file (not yet adapted or approved as the MLS dashboard):
- **Lambda Experimental — Ecuador LigaPro**
- https://www.figma.com/design/84CAbVn7qWbiMdyC7GsmMR
- Mobile dashboard frame: `5:54`, “Lambda Dashboard — iPhone”, 390 × 844.

The frame includes header/DEMO state, Matches and Lambda KPIs, Model Status, Lambda trend, Matches list, Activity and bottom navigation.

Figma sample values and fixtures are fictitious placeholders. They must remain visibly marked DEMO until connected to verified live data. Accuracy must remain hidden or marked not validated until its method, sample and evaluation window are documented.

When editing Figma, load the required Figma skills before the corresponding Figma tool calls.

## 6. GitHub state

- Repository: `soareluna2025/cartelinho`
- Branch: `lambda-experimental-foundation`
- Foundation commit previously verified: `0cf42788f4c79ba7c6f375f1d727af24fdf093df`
- The three documentation files listed in section 4 are present on this branch.
- Session context is maintained on this branch and updated after verified milestones.
- Do not commit this work to `main` unless explicitly requested.

## 7. Vultr state and environment

Previously inspected:
- Node.js 20.20.2; npm 10.8.2.
- Python 3.10.12; pip 22.0.2.
- Git 2.34.1.
- Python packages globally present included NumPy, pandas, SciPy and psycopg2-binary.
- FastAPI, Uvicorn, Flask and asyncpg were not installed globally at the time of inspection.
- Do not alter global packages.

Current project directory:
`/opt/lambda-experimental`

The latest server-reported branch status before dependency installation was clean and synchronized with origin/lambda-experimental-foundation. The exact current HEAD after dependency installation has not yet been rechecked.

### Python virtual environment — latest verified action
Created successfully:
`/opt/lambda-experimental/.venv`

Verified:
- `.venv/bin/python --version` → Python 3.10.12
- `.venv/bin/pip --version` → pip 22.0.2 from the project-local virtual environment.

FastAPI 0.115.12, Uvicorn 0.34.3, Pydantic 2.11.5, psycopg2-binary 2.9.10 and python-dotenv 1.1.0 are installed only inside .venv. Import/version verification succeeded for the first four; python-dotenv was verified by installed package metadata.

The following dependency/configuration scan was executed; no requirements*.txt, pyproject.toml, Pipfile or package.json files were found. Git status was clean and synchronized before package installation. Historical command:
```bash
cd /opt/lambda-experimental && echo "=== DEPENDENCIES ===" && find . -path './.git' -prune -o -path './.venv' -prune -o -type f \( -name 'requirements*.txt' -o -name 'pyproject.toml' -o -name 'Pipfile' -o -name 'package.json' \) -print && echo "=== GIT STATUS ===" && git status --short
```
The scan output was received and confirmed no dependency manifest files.

## 8. Next work sequence

1. Receive and inspect the pending dependency/configuration scan and Git status.
2. Review the current repository and environment before selecting project dependencies.
3. Create a minimal FastAPI application skeleton under /opt/lambda-experimental only; do not start a service yet.
4. Inspect the existing PostgreSQL schema and data using SELECT-only queries; do not alter database permissions or objects.
5. Define the MLS season/competition scope and inspect available source data using SELECT-only queries.
6. Agree the exact MLS Lambda definitions and validation method.
7. Implement the MLS engine and connect its dashboard to the documented API.
8. Add another league only when explicitly selected by the user.
9. Verify end-to-end behavior without touching AlohaScan.

## 9. Session update protocol

At the end of every work session, update this file on the active Lambda branch with:
- session date;
- exact files created/changed;
- commands or inspections completed and their relevant results;
- current branch and commit when verified;
- packages installed and their scope (must be project-local);
- database access performed and confirmation it was SELECT-only;
- decisions made and decisions still open;
- errors or blockers;
- exact next action and the command to run, if applicable.

At the start of the next session:
1. Read this file first.
2. Verify the live Git branch/status and server state before relying on old state.
3. Continue from the recorded next action.
4. If actual server/GitHub state differs from this document, trust verified current state and update the document.

## Sesiunea 2026-12-06 — mediu Python și Git ignore

### Verificat
- `python3 -m venv --help` confirmă că modulul venv este disponibil.
- Creat mediul virtual local la `/opt/lambda-experimental/.venv`.
- Verificat executabilul din mediu: Python 3.10.12.
- Verificat pip izolat: versiunea 22.0.2 din `.venv/lib/python3.10/site-packages`.
- Căutarea fișierelor de dependențe nu a găsit `requirements*.txt`, `pyproject.toml`, `Pipfile` sau `package.json`.
- Repository-ul nu avea `.gitignore`.
- Creat `.gitignore` cu regula unică `.venv/`.
- `git check-ignore -v .venv/` confirmă că mediul virtual este ignorat de Git.
- Ultimul `git status --short` raportat înainte de adăugarea regulii arăta `?? .venv/`; după adăugarea regulii, nu a fost încă raportat un nou status.

### Pachete
- Nu s-a instalat niciun pachet pentru Lambda.
- Pachetele Python globale nu au fost modificate.
- Instalările viitoare, dacă sunt aprobate, vor fi numai în mediul izolat `.venv`.

### Protecții obligatorii
- AlohaScan rămâne complet neatins: fără modificări de fișiere, procese, PM2, Nginx, firewall sau configurări.
- Baza PostgreSQL comună se accesează exclusiv prin operații SELECT; fără scrieri sau modificări de schemă/permisiuni.
- Nu se execută operațiuni care pot afecta Aloha fără aprobarea explicită a utilizatorului.

### Următorul pas
- Verifică din nou `git status --short` și confirmă că `.venv/` nu mai apare.
- Apoi stabilește dependențele strict necesare pentru backend-ul Lambda înainte de orice instalare. Nu instala nimic până la revizuirea listei.

### Confirmare suplimentară — 2026-12-06
- După crearea regulii de ignore, `git status --short` raportează numai `?? .gitignore`.
- `git check-ignore -v .venv/` confirmă regula `.gitignore:1:.venv/`.
- Prin urmare, `.venv/` nu mai apare în status; fișierul `.gitignore` există local și este încă neînregistrat în Git.
- Următoarea operațiune planificată: sincronizarea clonei cu commitul remote recent al jurnalului, apoi înregistrarea și publicarea fișierului `.gitignore` pe branch-ul `lambda-experimental-foundation`.



## Sesiunea 2026-12-06 — publicarea regulii .gitignore

### Confirmat pe server și GitHub
- Clona locală a fost sincronizată cu branch-ul remote prin `git pull --rebase origin lambda-experimental-foundation`.
- Actualizarea remote a adus `lambda-experimental/SESSION_CONTEXT.md`, fast-forward de la `0cf4278` la `6b0df88`.
- Înainte de commit, `git status --short` raporta numai `?? .gitignore`.
- `git check-ignore -v .venv/` confirma regula `.gitignore:1:.venv/`.
- Creat commitul `f921459` cu mesajul `chore(lambda): ignore local Python virtual environment`.
- `git push origin lambda-experimental-foundation` a reușit: remote branch a avansat de la `6b0df88` la `f921459`.
- Autentificarea HTTPS GitHub a fost finalizată folosind un Fine-grained Personal Access Token. Tokenul nu este salvat în acest document și nu trebuie afișat sau transmis.

### Fișiere și impact
- Publicat `.gitignore` în rădăcina repository-ului, cu regula `.venv/`.
- Mediul virtual rămâne local și exclus din Git.
- Nu s-au instalat pachete.
- Nu s-au executat interogări sau modificări în PostgreSQL.
- AlohaScan nu a fost modificat, repornit sau întrerupt.

### Stare și următorul pas
- Branch: `lambda-experimental-foundation`.
- Ultimul commit remote confirmat: `f921459`.
- Următorul pas: continuă revizuirea dependențelor și a arhitecturii backend înainte de instalare. Prezintă lista exactă de pachete și cere aprobarea utilizatorului înainte de orice instalare în `.venv`.
- Înainte de a continua pe server, verifică `git status --short` și `git log -1 --oneline` printr-o comandă Termius pe o singură linie.


## Sesiunea 2026-12-06 — instalarea și verificarea dependențelor backend

### Acțiune executată de utilizator pe Vultr
- Comanda pip a instalat exclusiv în /opt/lambda-experimental/.venv:
  - FastAPI 0.115.12
  - Uvicorn 0.34.3
  - Pydantic 2.11.5
  - psycopg2-binary 2.9.10
  - python-dotenv 1.1.0
- Pachetele tranzitive au fost instalate în același mediu virtual.
- Prima verificare a afișat corect versiunile FastAPI, Uvicorn, Pydantic și psycopg2. Apoi s-a oprit deoarece modulul dotenv nu expune atributul __version__; aceasta nu a fost o eroare de instalare.
- Verificarea corectată prin importlib.metadata.version a confirmat toate cele cinci versiuni.
- .venv/bin/python -m pip check a returnat: No broken requirements found.

### Impact și limite
- Instalările au fost limitate la mediul virtual al proiectului Lambda.
- Nu s-au instalat sau modificat pachete Python globale.
- Nu s-a pornit Uvicorn sau vreun serviciu.
- Nu s-a accesat și nu s-a modificat PostgreSQL.
- Nu s-au creat încă fișiere de aplicație sau cod backend.
- AlohaScan nu a fost modificat, repornit, oprit sau întrerupt.

### Decizie confirmată
- Backend-ul Lambda Experimental folosește Python + FastAPI + Uvicorn, separat de backend-ul Node.js al AlohaScan.
- Protecțiile Aloha și accesul strict SELECT-only la baza comună rămân obligatorii.

### Următorul pas
- Verifică prin Termius, cu o singură comandă, branch-ul, commitul și statusul Git.
- Apoi creează incremental scheletul minim FastAPI în /opt/lambda-experimental, fără conectare la PostgreSQL și fără pornirea unui serviciu.


## Decision update — 2026-12-06: first engine is MLS

This section supersedes earlier statements in this journal that named Ecuador LigaPro or Italy Serie A as the first/second engines.

- The user explicitly selected **Major League Soccer (MLS), USA** as the first engine.
- Canonical engine ID: `mls-usa`.
- Canonical league ID: `mls`.
- Display name: `Major League Soccer`.
- No other league is currently selected or ordered. The user will decide each subsequent league and when it is added.
- GitHub documentation updated: `docs/API_CONTRACT.md`, `docs/ARCHITECTURE.md`, and new `docs/MLS_DASHBOARD_MAPPING.md`.
- `docs/ECUADOR_DASHBOARD_MAPPING.md` remains as an older draft only; it is not the active dashboard mapping.
- Existing Figma file is still an Ecuador LigaPro concept. It has not been changed and is not an approved MLS design.
- The minimal FastAPI skeleton was created locally under `lambda-experimental/backend/platform/api/main.py`; syntax, imports/routes and OpenAPI checks passed. The service has not been started.
- No PostgreSQL access occurred during this documentation update. No database or AlohaScan changes were made.
- Next action: synchronize the local Vultr clone with the documentation commits, inspect Git status (the local backend directory is currently untracked), then continue defining MLS data scope. Do not overwrite or discard the untracked backend files.


## Sesiunea 2026-12-06 — arhitectura multi-campionat și politica API-urilor oficiale

### Decizie de produs confirmată de utilizator
Lambda Experimental va fi o platformă centrală cu motoare independente pentru fiecare campionat selectat explicit de utilizator. MLS este primul motor. Seria A, Bundesliga, Premier League și alte competiții sunt exemple de motoare viitoare, nu ligi deja activate sau ordonate.

### Politica surselor
- Pentru fiecare competiție investigăm mai întâi API-ul/feed-ul oficial al organizatorului, ligii sau federației.
- API-ul oficial este sursa preferată, nu o presupunere: verificăm accesul, termenii, rate limits, endpoint-urile, sezoanele, fazele și acoperirea reală.
- Dacă API-ul oficial nu există sau nu acoperă toate datele, folosim site-uri/documente oficiale și, numai pentru golurile rămase, surse secundare documentate.
- Datele din PostgreSQL pot completa și valida istoricul prin acces strict SELECT-only.
- Fiecare câmp trebuie să păstreze proveniența; conflictele între surse se marchează, nu se suprascriu în tăcere.

### Arhitectura decisă
- Un nucleu comun: registry, API contracts, canonical schema, source adapters, validation, monitoring, dashboard shell.
- Un motor separat pentru fiecare ligă: conectori, configurare, feature engineering, model, Lambda, backtesting și monitorizare proprii.
- Niciun motor nu preia automat Lambda sau parametrii modelului altui campionat.
- Nu se activează/adaugă campionate automat; utilizatorul decide fiecare campionat și momentul.
- Frontend-ul comunică doar cu API-ul intern Lambda, niciodată direct cu PostgreSQL sau API-urile externe.
- Colectăm cât mai multe date relevante disponibile: structură competiție, meciuri/rezultate, echipe/logo-uri, loturi/antrenori, statistici, xG, formă, disponibilitate și context. Acoperirea și timestamp-urile trebuie verificate; mai multe date nu înseamnă automat predicții mai bune.
- Lambda se validează prin backtesting cronologic, fără leakage; meciurile cu același kickoff nu se folosesc reciproc ca informație anterioară. Nu publicăm acuratețe fără metodă, eșantion și perioadă reproductibile.

### MLS — sursa oficială
- MLS rămâne primul motor (mls-usa).
- MLS Stats API este candidatul inițial de sursă oficială.
- Acoperirea endpoint-urilor și sezoanelor, în special 2018–2023, trebuie verificată înainte de a presupune că API-ul acoperă tot istoricul.
- Regular Season și MLS Cup Playoffs trebuie separate; runde, serii Best-of-3, scor regulamentar, prelungiri și penalty-uri trebuie păstrate distinct.
- Nicio integrare MLS nu a fost încă implementată și nu s-a pornit niciun colector.

### Documentație publicată
- Actualizat lambda-experimental/docs/ARCHITECTURE.md cu politica official-source-first, motoare izolate, canonical data/provenance, categorii de date, model validation și limitele de siguranță.
- Creat lambda-experimental/docs/MULTI_LEAGUE_ENGINE_ARCHITECTURE.md ca specificație detaliată a arhitecturii multi-campionat.
- Actualizat acest SESSION_CONTEXT.md cu deciziile și următorii pași.
- Branch țintă: lambda-experimental-foundation.
- Commiturile trebuie verificate după publicare; nu publica pe main.

### Impact și siguranță
- Modificări doar în documentația GitHub a proiectului Lambda.
- Nu s-au rulat comenzi pe Vultr în această sesiune.
- Nu s-a accesat sau modificat PostgreSQL.
- Nu s-au schimbat fișiere, procese, PM2, Nginx, firewall sau servicii AlohaScan.
- Nu s-a instalat niciun pachet și nu s-a pornit niciun serviciu.

### Următorul pas
1. Verifică commitul și conținutul publicat pe lambda-experimental-foundation.
2. Citește specificația nouă înainte de orice implementare.
3. Continuă cu verificarea tehnică a MLS Stats API: endpoints, acces, terms, rate limits și acoperire istorică.
4. Nu implementa conectorul și nu adăuga alt campionat până la verificarea sursei și deciziile utilizatorului.


## Decizie obligatorie — fără apeluri Lambda către API-Football (2026-12-06)

Confirmată explicit de utilizator și aplicabilă tuturor motoarelor, serviciilor și proceselor Lambda Experimental:

- **Lambda Experimental nu face niciun apel direct către API-Football.** Nu implementează client API-Football, nu trimite request-uri către endpoint-urile API-Football și nu distribuie apeluri prin motoarele competițiilor.
- Motivul: furnizorul a clarificat că accesul API-Football este destinat unui singur utilizator.
- Integrarea existentă AlohaScan preia deja datele API-Football și le stochează în PostgreSQL. Lambda poate citi numai câmpurile brute aprobate care există deja în baza comună, folosind rolul dedicat read-only și SELECT-only. Acest lucru nu autorizează apeluri API-Football din Lambda.
- Pentru completare/verificare, fiecare motor investighează API-ul/feed-ul oficial al ligii, organizatorului sau federației respective, în limitele termenilor și accesului oferit de sursa respectivă. API-Football nu este fallback pentru Lambda.
- Fluxul țintă: `API-Football ingestion existent → PostgreSQL AlohaScan → Lambda Experimental → Lambda Serving API → consumator AlohaScan`.
- Lambda Serving API este un strat separat de publicare a rezultatelor calculate independent de Lambda Experimental, numai după validare documentată și aprobare de publicare. Nu scrie în PostgreSQL Aloha.
- Serving API poate fi proiectat/dezvoltat înainte ca toate motoarele să fie validate, dar nu trebuie să publice rezultate nevalidate ca rezultate aprobate. AlohaScan nu îl consumă până când utilizatorul nu aprobă separat integrarea. Nu este autorizată nicio modificare Aloha.
- Obiectiv pe termen lung: până la aproximativ 200 de motoare independente, fiecare adăugat numai la selecția explicită a utilizatorului. Este un obiectiv, nu numărul actual de motoare și nu o garanție de acuratețe.
- Această regulă este documentată în `docs/ARCHITECTURE.md` și `docs/MULTI_LEAGUE_ENGINE_ARCHITECTURE.md`.

### Publicare documentație
- Actualizat `lambda-experimental/docs/ARCHITECTURE.md` — commit `fb6da976383a9b8572c3514d50ce485ca821028c`.
- Actualizat `lambda-experimental/docs/MULTI_LEAGUE_ENGINE_ARCHITECTURE.md` — commit `73642220db8c05e4290025440b581d20c1618c0a`.
- Urmează actualizarea acestui jurnal pentru a păstra decizia și handoff-ul.
- Acestea au fost exclusiv modificări de documentație GitHub pe branch-ul `lambda-experimental-foundation`; nu s-au rulat comenzi pe server, nu s-a accesat/modificat PostgreSQL și AlohaScan nu a fost atins.


## Decizie nouă — colector API-Football separat, exclusiv MLS (2026-12-06)

Utilizatorul a aprobat explicit o excepție limitată de la regula anterioară fără apeluri API-Football din Lambda:

- Se autorizează proiectarea și implementarea unui colector separat care face apeluri API-Football **numai pentru MLS**, engine `mls-usa`, API-Football league ID `253`.
- Nu se extinde permisiunea la niciun alt campionat. Fiecare campionat viitor necesită o aprobare separată.
- Locație dedicată: `/opt/lambda-experimental/data/mls-usa/`, cu arhivă raw, date normalizate și proveniență/timestamp-uri.
- Colectorul, codul, configurația și credentialele rămân complet separate de AlohaScan. Nu se citește/copiază/modifică `.env` sau cheia API din Aloha.
- Nu se modifică AlohaScan, PostgreSQL, PM2, Nginx, firewall sau servicii. Nu se scrie în baza PostgreSQL comună.
- Se păstrează accesul PostgreSQL al Lambda strict SELECT-only pentru sursele istorice aprobate.
- Înainte de orice apel live trebuie verificată starea curentă a abonamentului API-Football, termenii de utilizare, limitele și quota. Ultima stare cunoscută era Mega până la 2026-11-27; la data deciziei (2026-12-06) data a trecut, deci abonamentul nu poate fi presupus activ.
- Până la confirmarea abonamentului și configurarea separată a credentialelor, se poate lucra numai cu proiectare, teste mock și răspunsuri deja salvate; nu se fac apeluri live.

### Următorul pas
1. Verifică dacă abonamentul API-Football a fost reînnoit și dacă permite colectorul MLS separat.
2. Definitivează inventarul endpoint-urilor MLS și sezoanelor 2025, 2026 și apoi 2027; nu porni colectarea până la verificarea accesului.
3. Proiectează colectorul cu quota/rate-limit monitor, pacing, retry/backoff, pagination, resume și duplicate protection.
4. Configurează un secret/API key dedicat Lambda, fără să citești sau să atingi credențialele Aloha.
5. Testează mai întâi cu mock/saved responses; apoi cere confirmare înainte de primul apel live.

### Impact
- Actualizate documentele GitHub `docs/ARCHITECTURE.md` și `docs/MULTI_LEAGUE_ENGINE_ARCHITECTURE.md` pe branch-ul `lambda-experimental-foundation`.
- Nu s-au rulat comenzi pe Vultr.
- Nu s-au făcut apeluri API-Football.
- Nu s-a accesat sau modificat PostgreSQL.
- AlohaScan nu a fost atins.


## Sesiunea 2026-12-06 — documentul de decizii MLS

- Creat documentul de referință `lambda-experimental/docs/ENGINE_DECISIONS/MLS_DECISIONS.md`.
- Documentul consemnează cele 60 de decizii ale utilizatorului pentru motorul MLS, în forma prezentată și confirmată în conversație.
- Locația `docs/ENGINE_DECISIONS/` este destinată documentelor de decizii specifice fiecărui motor. Pentru motoarele viitoare se va crea câte un document separat, fără a copia automat deciziile MLS ca reguli universale.
- Commit GitHub pe branch-ul `lambda-experimental-foundation`: `9b366c853e6fb841cdd2be69550cbda20323b0d7`.
- Această operațiune a creat un fișier de documentație în GitHub. Nu s-au rulat comenzi pe Vultr, nu s-a accesat sau modificat PostgreSQL și AlohaScan nu a fost atins.
- Documentul rămâne reper de decizii, nu autorizație de implementare. Orice execuție tehnică necesită aprobarea planului.



## Sesiunea 2026-12-06 — primul modul automat de audit MLS

### Decizii de produs confirmate în conversație
- Auditul PostgreSQL MLS este metoda standard; verificările repetitive nu vor fi delegate manual utilizatorului.
- Domeniu inițial: sezoanele 2024–2026.
- Prima etapă: inventarierea meciurilor, apoi statisticile și celelalte câmpuri, etapizat.
- Auditul este pornit numai la cerere, prin dashboard; nu rulează în fundal.
- Se păstrează doar ultimul raport.
- Problemele sunt clasificate și însoțite de soluția recomandată; auditul nu remediază automat datele.
- Dashboardul afișează un singur scor general 0–100 și verdictul privind pregătirea datelor pentru dezvoltarea modelului, cu soluții concrete dacă există blocaje.
- Sursele externe sunt doar verificate în această etapă; descărcarea necesită aprobarea utilizatorului.
- Datele externe aprobate sunt arhivate separat sub `/opt/lambda-experimental/data/mls-usa/`.
- Prioritatea principală a motorului rămâne precizia estimărilor Lambda Home, Lambda Away și Lambda Total. Alegerile matematice și testarea modelelor sunt responsabilitatea tehnică a asistentului, nu chestionare pentru utilizator.

### Fișier creat în GitHub
- `lambda-experimental/backend/platform/audit/mls_postgres.py`
- Modulul rulează inventarul pentru league_id 253 și sezoanele 2024–2026.
- Folosește numai coloanele aprobate din `fixtures_history`, `fixtures` și `match_stats`.
- Verifică explicit tranzacția PostgreSQL read-only și execută SELECT-uri; închide tranzacția prin ROLLBACK.
- Produce un raport JSON-ready: acoperire pe sezoane, statistică disponibilă, comparație între fixtures și fixtures_history, grupuri de identitate duplicate, probleme și recomandări.
- Scorul 0–100 este marcat provizoriu și măsoară completitudinea/consistența inventarului, nu precizia predicțiilor.
- Nu este încă legat de FastAPI, de persistența ultimului raport sau de dashboard. Nu a fost executat împotriva bazei de date și nu a fost testat pe server.
- Commit creare: `3ccafaf2e8568b7e3af7a6fda676ae1ad3749a0a`.
- Commit corecție: `03f28b742918ba9da55b75e4bc0011b88b88e6e9`.

### Impact și siguranță
- Modificări doar în GitHub, branch `lambda-experimental-foundation`.
- Nu s-au rulat comenzi pe Vultr.
- Nu s-a deschis nicio conexiune PostgreSQL și nu s-a executat niciun audit real.
- Nu s-au făcut apeluri către API-urile externe.
- Nu s-a pornit niciun serviciu.
- AlohaScan și baza de date au rămas neatinse.

### Următorul pas concret
- Adaugă test offline pentru modulul de audit și un adaptor de conexiune care folosește exclusiv rolul `cartelinho_reader` și fișierul `.pgpass` deja configurat.
- Integrează auditul ca acțiune explicită în API-ul FastAPI, cu păstrarea unui singur raport local.
- Înainte de rularea pe date reale, verifică în Termius branch-ul și fișierele locale; utilizatorul execută comenzile, fiecare pe o singură linie.
- După integrare și verificarea locală, conectează butonul dashboard. Nu porni serviciul și nu expune API-ul fără aprobare separată.


### Offline tests added
- Added `lambda-experimental/backend/tests/test_mls_postgres_audit.py`.
- Tests use a fake PostgreSQL connection/cursor and the Python standard library; they do not connect to a database or network.
- Covers a complete inventory, missing/incomplete statistics and xG reporting, read-only verification and rollback after failure.
- Commit test file: `317dc8569a1b050d83912b2bcba484f3eb771b84`.
- Commit test harness correction: `6136039bc49368586c774575a4c47011c8226182`.
- These tests are authored but have not yet been executed in the Vultr virtual environment. Do not describe them as passing until run.


### API layer — rute MLS audit pregătite
- Added `lambda-experimental/backend/platform/api/mls_audit_routes.py`.
- `POST /api/audit/mls` pornește auditul numai la cerere; deschide conexiunea abia la apel, cu baza `elefant` și rolul fix `cartelinho_reader`.
- Parola nu este codificată; libpq o citește din `PGPASSFILE` (implicit `/opt/lambda-experimental/.pgpass`). Host-ul trebuie configurat explicit prin `PGHOST`; fără el, nu încearcă o conexiune.
- `GET /api/audit/mls/latest` returnează ultimul raport fără a porni un audit nou.
- Se păstrează un singur fișier `audit/latest.json` sub `LAMBDA_MLS_DATA_DIR` (implicit `/opt/lambda-experimental/data/mls-usa`), înlocuit atomic.
- Routerul este pregătit, dar **nu este încă inclus în aplicația FastAPI principală**: `backend/platform/api/main.py` există doar în copia locală nepublicată și nu se găsește în branch-ul GitHub. Nu am creat o copie paralelă pentru a evita conflictul cu fișierul local.
- Nu s-au rulat endpointurile, nu s-a conectat la PostgreSQL, nu s-a pornit FastAPI și nu s-au modificat fișiere pe server.
- Commit router: `a4ce281bb1266e71181887592cb94392c7456c36`; corecție import: `0282a5d18ec9d2b2440dd58279a64963df2a61fe`.
- Înainte de includerea routerului, trebuie reconciliat fișierul local `main.py` cu branch-ul, apoi testate importurile și endpointurile local/offline. Nu expune endpointurile public până nu este stabilită protecția de acces.
