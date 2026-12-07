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

## Actualizare instalare existentă

Actualizarea nu rulează instalatorul inițial și nu face checkout/reset/clean în repository-ul serverului. O singură comandă, pe o linie:

```bash
cd /opt/lambda-experimental && git fetch origin feat/lambda-stage2-isolated-db && git show FETCH_HEAD:lambda-experimental/deploy/update-existing-install.sh | sudo bash
```

Scriptul:
- verifică serviciile Lambda existente și păstrează utilizatorul `lambda-web`, portul `8502`, timerul și limitele systemd;
- pregătește un release nou fără să șteargă release-uri sau date;
- copiază incremental datele vechi în `/opt/lambda-experimental/data`, în afara directoarelor versionate;
- păstrează passfile-ul în `/opt/lambda-experimental/secrets`, fără să îl afișeze;
- rulează preflight-ul read-only înainte de schimbarea configurației serviciilor;
- folosește drop-in-uri systemd dedicate și verifică `/health`;
- restaurează automat drop-in-urile anterioare dacă actualizarea eșuează.

Revenire manuală la configurația anterioară, tot pe o singură linie:

```bash
sudo bash /opt/lambda-experimental/releases/mls-COMMIT/deploy/rollback-existing-install.sh
```

Rollback-ul folosește ultimul backup din `/opt/lambda-experimental/update-backups/latest`; păstrează release-urile și datele pentru inspecție. Nu atinge AlohaScan, PostgreSQL `14/main`, firewall-ul sau alte servicii.
