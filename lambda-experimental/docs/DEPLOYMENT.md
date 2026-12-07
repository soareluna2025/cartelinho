# Lambda MLS — instalare și revenire

Instalarea este separată de AlohaScan. Scriptul descarcă sursa din ramura `feat/lambda-mls-complete` cu `git fetch` și `git archive`, fără checkout și fără să atingă fișierele locale necomise din repository.

## Instalare

O singură comandă pe server:

```bash
cd /opt/lambda-experimental && git fetch origin feat/lambda-mls-complete && git show FETCH_HEAD:lambda-experimental/deploy/install-lambda.sh | sudo bash
```

Înainte să oprească serviciul vechi, scriptul:
- pregătește un release separat în `/opt/lambda-experimental/releases/`;
- creează utilizatorul de sistem `lambda-web`, fără shell de login;
- copiază fișierul existent `.pgpass` în release cu proprietar `lambda-web` și permisiunea `0600`, fără să afișeze conținutul;
- verifică dependențele și rulează un preflight read-only pe baza reală: numărul meciurilor, Poisson deviance, reperul mediei ligii, sezonul cel mai nou și privilegiile SELECT pe coloanele necesare;
- dacă lipsește SELECT pe `fixtures`, afișează comanda minimă GRANT pe coloanele lipsă; nu execută GRANT;
- dacă istoricul sau clasamentul nu pot fi citite, se oprește înainte de migrare și păstrează serviciul vechi pornit.

După preflight, scriptul instalează serviciul web pe portul `8502`, cu `CPUQuota=50%`, `MemoryMax=384M` și repornire automată; pornește recalcularea zilnică la 04:15 prin systemd timer; apoi verifică endpoint-ul local `/health`.

Serviciul vechi `lambda-mls-api.service` este păstrat ca unitate de revenire. Scriptul îl oprește și îl dezactivează numai după verificările preliminare. Dacă migrarea eșuează, încearcă automat să restaureze starea anterioară. Firewall-ul și celelalte servicii nu sunt modificate.

## Revenire manuală

```bash
sudo bash /opt/lambda-experimental/rollback-lambda.sh
```

Scriptul oprește timerul și serviciile noi, elimină numai unitățile systemd Lambda nou instalate și restaurează starea anterioară a `lambda-mls-api.service`. Release-ul instalat și datele lui sunt păstrate pentru inspecție. Nu execută modificări în PostgreSQL.
