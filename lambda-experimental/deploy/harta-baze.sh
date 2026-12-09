#!/usr/bin/env bash
# =============================================================================
#  harta-baze.sh — HARTA REALĂ a bazelor Elefant (Aloha) și Lambda. READ-ONLY.
#
#  Ce face:
#    1. Citește structura și acoperirea bazei Elefant (PostgreSQL 5432) și a bazei
#       izolate Lambda (PostgreSQL 5433). Toate sesiunile sunt read-only
#       (default_transaction_read_only=on) — baza refuză orice scriere.
#    2. Scrie rezultatul în /root/harta-baze/HARTA_ELEFANT.txt și HARTA_LAMBDA.txt.
#    3. Încearcă să publice fișierele în repo cartelinho, ramura
#       feat/lambda-stage2-isolated-db, în lambda-experimental/docs/harta/.
#       Dacă serverul nu are drept de push, fișierele rămân în /root/harta-baze/.
#
#  Nu modifică: baza Elefant, baza Lambda, /root/scannerv2, /opt/lambda-experimental.
#  Nu scrie parole: POSTGRES_URL nu este afișat, x-cron-secret este mascat.
#
#  Rulare (o singură linie, pe VPS):
#    cd /opt/lambda-experimental && git fetch origin feat/lambda-stage2-isolated-db && git show FETCH_HEAD:lambda-experimental/deploy/harta-baze.sh | bash
# =============================================================================
set -u

OUT_DIR="/root/harta-baze"
ELEFANT_OUT="${OUT_DIR}/HARTA_ELEFANT.txt"
LAMBDA_OUT="${OUT_DIR}/HARTA_LAMBDA.txt"
ALOHA_ENV="/root/scannerv2/.env"
LAMBDA_PASSFILE="/opt/lambda-experimental/secrets/lambda-web.pgpass"
REPO_URL="https://github.com/soareluna2025/cartelinho"
BRANCH="feat/lambda-stage2-isolated-db"
REPO_DIR="lambda-experimental/docs/harta"

mkdir -p "${OUT_DIR}"
export PGOPTIONS='-c default_transaction_read_only=on'
EXCLUDE="n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_toast%'"

# ---------------------------------------------------------------------------
# Secțiuni comune (structura) — rulează pentru orice bază prin funcția P
# ---------------------------------------------------------------------------
map_structure() {
  echo "--- 1. SERVER ---"
  P -c "SELECT version(), current_database() AS baza, current_user AS rol, current_setting('TimeZone') AS fus_orar, current_setting('transaction_read_only') AS read_only, pg_size_pretty(pg_database_size(current_database())) AS marime"
  echo "--- 2. SCHEME ---"
  P -c "SELECT n.nspname AS schema, count(c.oid) FILTER (WHERE c.relkind IN ('r','p')) AS tabele, count(c.oid) FILTER (WHERE c.relkind IN ('v','m')) AS view_uri FROM pg_namespace n LEFT JOIN pg_class c ON c.relnamespace=n.oid WHERE ${EXCLUDE} GROUP BY 1 ORDER BY 1"
  echo "--- 3. TABELE (randuri aprox, marime) ---"
  P -c "SELECT n.nspname AS schema, c.relname AS tabel, c.relkind AS tip, s.n_live_tup AS randuri_aprox, pg_size_pretty(pg_total_relation_size(c.oid)) AS marime FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_stat_user_tables s ON s.relid=c.oid WHERE c.relkind IN ('r','v','m','p') AND ${EXCLUDE} ORDER BY 1,2"
  echo "--- 4. COLOANE ---"
  P -c "SELECT table_schema AS schema, table_name AS tabel, ordinal_position AS nr, column_name AS coloana, data_type AS tip, is_nullable AS nul, column_default AS implicit FROM information_schema.columns WHERE table_schema NOT IN ('pg_catalog','information_schema') ORDER BY 1,2,3"
  echo "--- 5. CHEI (p=PK, u=UNIQUE, f=FK, c=CHECK) ---"
  P -c "SELECT n.nspname AS schema, c.relname AS tabel, k.conname AS cheie, k.contype AS tip, pg_get_constraintdef(k.oid) AS definitie FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE ${EXCLUDE} ORDER BY 1,2,4,3"
  echo "--- 6. INDEXURI ---"
  P -c "SELECT schemaname AS schema, tablename AS tabel, indexname AS index, indexdef AS definitie FROM pg_indexes WHERE schemaname NOT IN ('pg_catalog','information_schema') ORDER BY 1,2,3"
  echo "--- 7. TIPUL ID-URILOR PE TABELE ---"
  P -c "SELECT column_name AS id, data_type AS tip, string_agg(table_schema||'.'||table_name, ', ' ORDER BY table_schema, table_name) AS tabele FROM information_schema.columns WHERE table_schema NOT IN ('pg_catalog','information_schema') AND column_name IN ('fixture_id','team_id','home_team_id','away_team_id','league_id','season','player_id','match_date','asa_game_id') GROUP BY 1,2 ORDER BY 1,2"
  echo "--- 8. ACOPERIRE: tabele cu league_id + season ---"
  local t
  for t in $(P -Atc "SELECT table_schema||'.'||table_name FROM information_schema.columns WHERE table_schema NOT IN ('pg_catalog','information_schema') AND column_name='league_id' INTERSECT SELECT table_schema||'.'||table_name FROM information_schema.columns WHERE table_schema NOT IN ('pg_catalog','information_schema') AND column_name='season' ORDER BY 1"); do
    echo "-- ${t}"
    P -c "SELECT count(*) AS randuri, count(DISTINCT league_id) AS ligi, min(season) AS sezon_min, max(season) AS sezon_max FROM ${t}"
  done
}

# ---------------------------------------------------------------------------
# ELEFANT
# ---------------------------------------------------------------------------
map_elefant() {
  echo "=== HARTA ELEFANT — $(date -u '+%F %T') UTC ==="
  set -a; . "${ALOHA_ENV}" 2>/dev/null; set +a
  if [ -z "${POSTGRES_URL:-}" ]; then echo "EROARE: POSTGRES_URL lipsește din ${ALOHA_ENV}"; return 1; fi
  P() { psql "${POSTGRES_URL}" -X -P pager=off -v ON_ERROR_STOP=0 "$@"; }
  map_structure
  echo "--- 9. MATRICE LIGA x SEZON (fixtures_history) ---"
  P -c "SELECT f.league_id, l.name AS liga, l.country AS tara, f.season, count(*) AS meciuri, count(*) FILTER (WHERE f.status_short='FT') AS ft, count(*) FILTER (WHERE f.status_short IN ('AET','PEN')) AS aet_pen, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM match_stats s WHERE s.fixture_id=f.fixture_id)) AS cu_stats, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM match_stats s WHERE s.fixture_id=f.fixture_id AND s.expected_goals IS NOT NULL)) AS cu_xg, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM match_events e WHERE e.fixture_id=f.fixture_id)) AS cu_evenimente, count(*) FILTER (WHERE EXISTS (SELECT 1 FROM player_stats p WHERE p.fixture_id=f.fixture_id)) AS cu_jucatori, min(f.match_date)::date AS primul, max(f.match_date)::date AS ultimul FROM fixtures_history f LEFT JOIN leagues l ON l.league_id=f.league_id GROUP BY 1,2,3,4 ORDER BY 1,4"
  echo "--- 10. VALORI status_short (fixtures_history) ---"
  P -c "SELECT status_short, count(*) FROM fixtures_history GROUP BY 1 ORDER BY 2 DESC"
  echo "--- 11. CRON (cine scrie; secretul este mascat) ---"
  crontab -l 2>/dev/null | sed 's/x-cron-secret: [^"]*/x-cron-secret: ***/g'
}

# ---------------------------------------------------------------------------
# LAMBDA (baza izolată, rolul read-only lambda_web)
# ---------------------------------------------------------------------------
map_lambda() {
  echo "=== HARTA LAMBDA — $(date -u '+%F %T') UTC ==="
  if [ ! -f "${LAMBDA_PASSFILE}" ]; then echo "EROARE: lipsește ${LAMBDA_PASSFILE}"; return 1; fi
  P() { PGPASSFILE="${LAMBDA_PASSFILE}" psql -h 127.0.0.1 -p 5433 -U lambda_web -d lambda -X -P pager=off -v ON_ERROR_STOP=0 "$@"; }
  map_structure
  echo "--- 9. FAZE MLS (usa_mls.matches) ---"
  P -c "SELECT season, competition_phase, status_short, count(*) AS meciuri FROM usa_mls.matches GROUP BY 1,2,3 ORDER BY 1,2,3"
  echo "--- 10. xG ASA (usa_mls.match_xg) pe status de reconciliere ---"
  P -c "SELECT reconciliation_status, count(*) AS randuri, count(DISTINCT fixture_id) AS meciuri, min(retrieved_at) AS primul, max(retrieved_at) AS ultimul FROM usa_mls.match_xg GROUP BY 1 ORDER BY 1"
  echo "--- 11. SNAPSHOT-URI λ (usa_mls.lambda_snapshots) ---"
  P -c "SELECT * FROM usa_mls.lambda_snapshots LIMIT 0"
  P -c "SELECT count(*) AS snapshot_uri FROM usa_mls.lambda_snapshots"
}

echo "Harta Elefant..."
map_elefant > "${ELEFANT_OUT}" 2>&1
echo "  -> ${ELEFANT_OUT}: $(wc -l < "${ELEFANT_OUT}") linii"
echo "Harta Lambda..."
map_lambda > "${LAMBDA_OUT}" 2>&1
echo "  -> ${LAMBDA_OUT}: $(wc -l < "${LAMBDA_OUT}") linii"

# Control: niciun fișier nu trebuie să conțină parola din POSTGRES_URL.
set -a; . "${ALOHA_ENV}" 2>/dev/null; set +a
PW=$(printf '%s' "${POSTGRES_URL:-}" | sed -n 's|.*://[^:]*:\([^@]*\)@.*|\1|p')
if [ -n "${PW}" ] && grep -qF "${PW}" "${ELEFANT_OUT}" "${LAMBDA_OUT}"; then
  echo "OPRIT: un fișier conține parola bazei. NU s-a publicat nimic. Fișierele rămân în ${OUT_DIR}."
  exit 1
fi

# ---------------------------------------------------------------------------
# Publicare în repo (clonă temporară în /tmp; nu atinge /opt/lambda-experimental)
# ---------------------------------------------------------------------------
TMP=$(mktemp -d /tmp/harta-repo.XXXXXX)
export GIT_TERMINAL_PROMPT=0
if timeout 120 git clone -q --depth 1 -b "${BRANCH}" "${REPO_URL}" "${TMP}" \
   && mkdir -p "${TMP}/${REPO_DIR}" \
   && cp "${ELEFANT_OUT}" "${LAMBDA_OUT}" "${TMP}/${REPO_DIR}/" \
   && git -C "${TMP}" add "${REPO_DIR}" \
   && git -C "${TMP}" -c user.name="lambda-vps" -c user.email="lambda-vps@localhost" commit -q -m "docs(harta): harta reala Elefant + Lambda $(date -u '+%F %H:%M') UTC" \
   && timeout 60 git -C "${TMP}" push -q origin "${BRANCH}"; then
  echo "PUBLICAT în repo: ${BRANCH} -> ${REPO_DIR}/ (commit $(git -C "${TMP}" rev-parse --short HEAD))"
else
  echo "NEPUBLICAT: serverul nu are drept de push (sau nu s-a schimbat nimic)."
  echo "Fișierele sunt în ${OUT_DIR}/ — descarcă-le prin SFTP și trimite-le în chat."
fi
rm -rf "${TMP}"
