# Lambda

Platformă independentă pentru motoare Lambda separate pe fiecare competiție. Nu este produs de ponturi, cote, pariuri sau predicții de meci.

## Prima interfață: MLS

Interfața mobilă are următoarele ecrane:
1. Ecran de intrare: Λ LAMBDA.
2. Alegerea competiției: un singur cartonaș Major League Soccer (MLS).
3. MLS: Lambda total și două module, MLS Vest și MLS Est.
4. Clasamente Vest/Est, cu poziția exactă din clasament, numele echipei și placeholder Lambda.
5. Ecran echipă: numele, Lambda, ultimele cinci meciuri încheiate și Lambda total.

Valorile Lambda sunt intenționat afișate ca —. În această etapă nu se execută formule, învățare sau calcule și nu se afișează rezultate ale motorului existent. Clasamentele provin din standings pentru MLS (league_id=253, season=2026), separate prin group_name și ordonate după rank. Pentru echipe duplicate se păstrează rândul cu updated_at cel mai nou. Meciurile echipei provin din ultimele cinci înregistrări încheiate din fixtures_history.

Dacă baza de date nu răspunde sau nu furnizează înregistrări, interfața comunică explicit indisponibilitatea. Nu se inventează echipe, poziții, date sau scoruri.

## API

- GET /health
- GET /api/v1/leagues
- GET /api/v1/mls/overview
- GET /api/v1/mls/standings/west
- GET /api/v1/mls/standings/east
- GET /api/v1/mls/teams/{team_id}

API-ul de prezentare folosește exclusiv conexiune PostgreSQL read-only prin rolul cartelinho_reader și fișierul de parole protejat /opt/lambda-experimental/.pgpass, prin helperul backend.core.read_only_db.connect_read_only. Nu citește credențiale AlohaScan și nu face apeluri API externe.

## Reguli de date și siguranță

- Baza elefant este accesată numai cu rolul cartelinho_reader, în tranzacții read-only.
- Nu se execută INSERT, UPDATE, DELETE, DDL, migrații sau modificări de permisiuni.
- Nu se folosesc site-ul, domeniile, API-urile sau datele oficiale MLS.
- Nu se apelează direct API-Football.
- Nu se modifică AlohaScan, PM2, cron, Nginx, firewall sau serviciile sale.
- Nu se comit credențiale, parole, IP-uri private sau stringuri de conexiune.
- Orice câmp neverificat sau indisponibil este reprezentat prin —.

## Rulare locală

Din directorul proiectului:

```bash
PYTHONPATH=. .venv/bin/uvicorn backend.platform.api.app:app --host 127.0.0.1 --port 8765
```

Testele contractului API și ale interacțiunii browser:

```bash
PYTHONPATH=. .venv/bin/pytest -q backend/tests tests
```

Aceste comenzi sunt instrucțiuni; testele și pornirea pe server trebuie confirmate separat înainte de a declara aplicația verificată sau funcțională.
