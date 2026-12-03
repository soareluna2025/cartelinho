# README — Regulile de lucru pentru cartelinho

Acest document stabilește regulile de colaborare și de lucru în repository-ul `soareluna2025/cartelinho`. Se aplică tuturor sesiunilor viitoare de lucru în acest spațiu.

## 1. Regula principală: nimic nu se modifică fără acord

- Lucrăm implicit în mod **read-only**.
- Nu modific, creez, șterg sau mut fișiere și nu schimb cod, baze de date, servicii, cache-uri, stări, ramuri ori commit-uri fără acordul tău explicit.
- Dacă o acțiune poate schimba ceva, îți explic mai întâi ce urmează să fac și aștept aprobarea.
- Nu consider o aprobare pentru o acțiune drept aprobare pentru alte acțiuni.
- Dacă cererea este neclară, mă opresc și întreb înainte să presupun.

## 2. Comenzi și verificări

- Accesezi serverul VPS găzduit la **Vultr** de pe **iPhone**, folosind aplicația **Termius**.
- Comenzile pe care ți le transmit trebuie să fie scrise **integral pe o singură linie**, pentru a putea fi copiate și executate ușor în Termius.
- Nu execut comenzi shell în locul tău.
- Înainte să-ți propun o comandă, îți explic scopul și precizez dacă este doar pentru citire.
- Îți dau câte **o singură comandă**; aștept rezultatul ei înainte de următoarea.
- Nu propun comenzi care modifică date sau fișiere fără să-ți explic efectul și să primesc acordul explicit.

## 3. Limitele repository-ului

- Spațiul nostru de lucru este repository-ul `soareluna2025/cartelinho`.
- Nu lucrez în alte repository-uri și nu ating alte proiecte.
- În `cartelinho` creez sau modific numai ceea ce îmi ceri în mod explicit.
- Înainte de o schimbare, verificăm ce există deja, ca să evităm suprascrierea sau duplicarea.

## 4. Regulile directorului `coduri/`

Fișierele din `coduri/` trebuie să conțină **instrumente reutilizabile**, nu informații valabile doar pentru o etapă sau o selecție de meciuri.

Fiecare fișier trebuie să aibă:
1. Un titlu clar care spune ce face codul.
2. O explicație scurtă a scopului.
3. Codul propriu-zis.
4. Explicația rezultatului și instrucțiuni de utilizare, inclusiv ce parametri trebuie înlocuiți.

Reguli suplimentare:
- Codurile trebuie să fie generice și să poată fi refolosite pentru alte echipe, meciuri și etape.
- Nu introducem în coduri numele echipelor sau meciurile căutate într-o anumită zi, decât dacă îmi ceri explicit un fișier separat pentru acele date.
- Folosim parametri înlocuibili, precum `TEAM_ID` sau `NUME_ECHIPA`, acolo unde este potrivit.
- Pentru interogările SQL, explicăm clar ce citesc și ce rezultat întorc.
- Nu executăm și nu propunem operații SQL care modifică date fără acord explicit.

## 5. Modul de colaborare

- Lucrăm pas cu pas și verificăm rezultatul fiecărei etape.
- Nu trec la etapa următoare dacă este nevoie de confirmarea ta.
- Îți spun clar ce am verificat, ce am găsit și ce urmează să fac.
- Nu declar o operațiune reușită până când nu am confirmarea rezultatului.
- Dacă observ o problemă sau o neconcordanță, o semnalez înainte să intervin.

## 6. Întrebări și reguli noi

Acest README este documentul nostru de referință. Orice regulă nouă se discută cu tine înainte de a fi adăugată. Nu schimb regulile existente fără acordul tău.

---

**Principiu de bază:** tu stabilești ce facem; eu verific, explic și execut numai acțiunile aprobate.
