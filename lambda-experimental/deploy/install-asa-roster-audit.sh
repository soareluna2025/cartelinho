#!/usr/bin/env bash
set -Eeuo pipefail

ROOT=${LAMBDA_EXPERIMENTAL_ROOT:-/opt/lambda-experimental}
BRANCH=${LAMBDA_EXPERIMENTAL_BRANCH:-feat/asa-mls-roster-audit}
VENV=$ROOT/.venv
BACKUP_DIR=
TMP_DIR=
INSTALLED=0
ROLLBACK_REQUIRED=0

fail() { printf 'ASA roster audit installer: %s\n' "$1" >&2; exit 1; }

rollback_files() {
    [[ -n "$BACKUP_DIR" && -d "$BACKUP_DIR" ]] || return 1
    cp -a "$BACKUP_DIR/asa_source.py" "$MODULE_DIR/asa_source.py"
    if [[ -f "$BACKUP_DIR/roster_audit.py.absent" ]]; then
        rm -f "$MODULE_DIR/roster_audit.py"
    else
        cp -a "$BACKUP_DIR/roster_audit.py" "$MODULE_DIR/roster_audit.py"
    fi
}

cleanup() {
    local rc=$?
    if [[ "$rc" -ne 0 && "$ROLLBACK_REQUIRED" -eq 1 ]]; then
        rollback_files || printf 'ASA roster audit installer: rollback needs manual attention; backup: %s\n' "$BACKUP_DIR" >&2
    fi
    [[ -z "$TMP_DIR" || ! -d "$TMP_DIR" ]] || rm -rf "$TMP_DIR"
    exit "$rc"
}
trap cleanup EXIT

[[ "$EUID" -eq 0 ]] || fail "Run as root."
[[ -d "$ROOT/.git" ]] || fail "Git repository not found at $ROOT."
[[ -x "$VENV/bin/python" ]] || fail "Approved Lambda virtualenv is missing."
[[ -L "$ROOT/current" ]] || fail "Active Lambda release link is missing."
ACTIVE_RELEASE=$(readlink -f "$ROOT/current")
case "$ACTIVE_RELEASE" in "$ROOT"/releases/*) ;; *) fail "Active release is outside the approved releases directory." ;; esac

COMMIT=$(git -C "$ROOT" rev-parse FETCH_HEAD)
[[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]] || fail "FETCH_HEAD does not identify a commit; fetch the audit branch first."
git -C "$ROOT" merge-base --is-ancestor "$(git -C "$ROOT" rev-parse feat/lambda-stage2-isolated-db 2>/dev/null || git -C "$ROOT" rev-parse HEAD)" "$COMMIT"     || fail "ASA audit commit is not based on the active Lambda feature line."

SOURCE_PATH=lambda-experimental/backend/leagues/mls/asa_source.py
AUDIT_PATH=lambda-experimental/backend/leagues/mls/roster_audit.py
git -C "$ROOT" cat-file -e "$COMMIT:$SOURCE_PATH" || fail "ASA source module is missing from fetched commit."
git -C "$ROOT" cat-file -e "$COMMIT:$AUDIT_PATH" || fail "ASA roster audit module is missing from fetched commit."

if [[ -f "$ACTIVE_RELEASE/backend/leagues/mls/asa_source.py" ]]; then
    MODULE_DIR=$ACTIVE_RELEASE/backend/leagues/mls
elif [[ -f "$ACTIVE_RELEASE/src/backend/leagues/mls/asa_source.py" ]]; then
    MODULE_DIR=$ACTIVE_RELEASE/src/backend/leagues/mls
else
    fail "Could not locate the existing ASA source module in the active release."
fi
[[ -d "$MODULE_DIR" ]] || fail "MLS backend module directory is missing."

mkdir -p "$ROOT/update-backups"
BACKUP_DIR=$(mktemp -d "$ROOT/update-backups/asa-roster-audit-$COMMIT.XXXXXX")
chmod 0700 "$BACKUP_DIR"
cp -a "$MODULE_DIR/asa_source.py" "$BACKUP_DIR/asa_source.py"
if [[ -f "$MODULE_DIR/roster_audit.py" ]]; then
    cp -a "$MODULE_DIR/roster_audit.py" "$BACKUP_DIR/roster_audit.py"
else
    : > "$BACKUP_DIR/roster_audit.py.absent"
fi

TMP_DIR=$(mktemp -d "$MODULE_DIR/.asa-roster-audit.XXXXXX")
git -C "$ROOT" show "$COMMIT:$SOURCE_PATH" > "$TMP_DIR/asa_source.py"
git -C "$ROOT" show "$COMMIT:$AUDIT_PATH" > "$TMP_DIR/roster_audit.py"
"$VENV/bin/python" -c 'import ast,pathlib,sys; [ast.parse(pathlib.Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:]]'     "$TMP_DIR/asa_source.py" "$TMP_DIR/roster_audit.py"     || fail "Python syntax validation failed; active files were not changed."

ROLLBACK_REQUIRED=1
install -o root -g lambda-web -m 0640 "$TMP_DIR/asa_source.py" "$MODULE_DIR/asa_source.py.new"
install -o root -g lambda-web -m 0640 "$TMP_DIR/roster_audit.py" "$MODULE_DIR/roster_audit.py.new"
mv -f "$MODULE_DIR/asa_source.py.new" "$MODULE_DIR/asa_source.py"
mv -f "$MODULE_DIR/roster_audit.py.new" "$MODULE_DIR/roster_audit.py"
"$VENV/bin/python" -c 'import ast,pathlib,sys; [ast.parse(pathlib.Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:]]'     "$MODULE_DIR/asa_source.py" "$MODULE_DIR/roster_audit.py"     || fail "Installed Python files failed syntax verification; restoring backups."
ROLLBACK_REQUIRED=0
INSTALLED=1

printf 'ASA roster audit code installed without a Lambda release switch or service restart.\nCommit: %s\nRelease: %s\nBackup: %s\nElefant and Lambda databases: untouched.\n'     "$COMMIT" "$ACTIVE_RELEASE" "$BACKUP_DIR"

runuser -u lambda-sync -- env     PYTHONPATH="$ACTIVE_RELEASE:$ACTIVE_RELEASE/src"     PYTHONDONTWRITEBYTECODE=1     "$VENV/bin/python" -m backend.leagues.mls.roster_audit --season 2026
AUDIT_RC=$?
if [[ "$AUDIT_RC" -eq 2 ]]; then
    printf 'ASA audit completed; fewer than 30 season teams were identified. Review the JSON coverage report above.\n'
elif [[ "$AUDIT_RC" -ne 0 ]]; then
    fail "ASA live audit request failed (exit $AUDIT_RC). Code remains installed; no services or databases were changed."
fi
