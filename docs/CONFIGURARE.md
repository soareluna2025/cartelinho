# Publicarea paginii de lucru Cartelinho

Interfața se află în `docs/index.html`. Pentru a o deschide ca pagină cu butoane funcționale, activează GitHub Pages o singură dată:

1. Deschide repository-ul `soareluna2025/cartelinho`.
2. Intră în **Settings → Pages**.
3. La **Build and deployment**, alege **Deploy from a branch**.
4. Selectează branch-ul **main** și folderul **/docs**.
5. Apasă **Save**.

După publicare, pagina va fi disponibilă la:

`https://soareluna2025.github.io/cartelinho/`

Pagina citește lista activă din `FINALE.md`. Butonul de copiere funcționează în browser. Butonul de curățare deschide workflow-ul GitHub Actions; ștergerea se execută numai după introducerea datei noi și a confirmării exacte.

## Ce se golește la resetare

- `FINALE.md` — lista activă de selecții.
- `Selectii.md` — registrul activ al analizelor zilei.

Nu se creează arhive sau copii zilnice. Documentele metodologice și codurile reutilizabile rămân neschimbate. Nicio resetare automată nu are loc la schimbarea datei.
