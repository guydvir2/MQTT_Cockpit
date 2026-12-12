#!/usr/bin/env bash
# deploy.sh - one-command update for a Docker Compose app.   Designed by Guy Dvir · template v1.1.0 (+ first-run defaults)
# Pull newest code -> back up -> rebuild + recreate -> wait until healthy -> roll back if not.
#
#   ./deploy.sh            update the branch checked out now
#   ./deploy.sh <branch>   switch to <branch> first
#   DEPLOY_PIN=<commit> ./deploy.sh   redeploy an earlier commit (manual rollback; the next update moves forward again)
#
# Exit codes: 0 updated · 2 new version failed, rolled back to the previous one · 1 failed
# Per app: copy this file into the app folder as deploy.sh, set NAME and BACKUP_ITEMS below, chmod +x.
set -euo pipefail

NAME="${NAME:-mqtt-cockpit}"                    # container_name from docker-compose.yml
BACKUP_ITEMS="${BACKUP_ITEMS:-data config.local.ini cockpit.env}"         # files/folders to back up, space separated (add the secrets file)
HEALTH_WAIT="${HEALTH_WAIT:-60}"             # seconds to wait for "healthy"
BACKUP_DIR="${BACKUP_DIR:-$HOME/app-backups/$NAME}"
KEEP="${KEEP:-10}"                           # backups to keep

SELF="$(readlink -f "$0")"
cd "$(dirname "$SELF")"
STAMP="$(date +%F_%H%M%S)"

# ---- step 0: get the newest code, then re-run the (maybe new) script ----
if [ -z "${DEPLOY_REEXEC:-}" ]; then
    if ! git diff --quiet HEAD --; then
        echo "🔴 Tracked files were edited here. Commit or discard them first (they are never overwritten):" >&2
        git status --short >&2
        exit 1
    fi
    PREV="$(git rev-parse HEAD)"
    PREV_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
    if [ -n "${DEPLOY_PIN:-}" ]; then
        echo "🟡 Going back to ${DEPLOY_PIN}"
        git cat-file -e "${DEPLOY_PIN}^{commit}"
        git reset --hard "$DEPLOY_PIN"
    else
        echo "🟡 Updating the code"
        git fetch origin
        if [ -n "${1:-}" ]; then git checkout "$1"; fi
        git pull --ff-only origin "$(git rev-parse --abbrev-ref HEAD)"
    fi
    echo "🟢 Now on $(git rev-parse --abbrev-ref HEAD) @ $(git rev-parse --short HEAD) (was ${PREV:0:7})"
    DEPLOY_REEXEC=1 DEPLOY_PREV="$PREV" DEPLOY_PREV_BRANCH="$PREV_BRANCH" DEPLOY_PIN="" exec "$SELF" "$@"
fi
PREV="${DEPLOY_PREV:-}"
PREV_BRANCH="${DEPLOY_PREV_BRANCH:-}"

# ---- first run: files that are never in git get safe defaults (edit them later, then restart) ----
if [ ! -e config.local.ini ]; then
    cat > config.local.ini <<'INI'
; MQTT Cockpit - local settings (never in git). Overrides config.ini.
; After editing: restart the container (Portainer > mqtt-cockpit > Restart).

[MQTT]
; password =

[UPDATE]
; set a PIN to enable the Update button, e.g.  pin = 1234
pin =
INI
    echo "🟡 Created config.local.ini with defaults: set [UPDATE] pin (and the MQTT password if needed), then restart"
elif [ -d config.local.ini ]; then
    echo "🔴 config.local.ini is a folder (Docker made it when the file was missing). Remove it: rmdir config.local.ini" >&2
    exit 1
fi
if [ ! -e cockpit.env ]; then
    ( umask 077; echo "UPDATER_TOKEN=$(python3 -c 'import secrets;print(secrets.token_hex(24))')" > cockpit.env )
    echo "🟡 Created cockpit.env with a new updater token: run 'sudo systemctl restart app-updater' once so it knows it"
fi

# ---- step 1: backup ----
echo "🟡 1/3  Backing up: $BACKUP_ITEMS"
mkdir -p "$BACKUP_DIR"
BACKUP="$BACKUP_DIR/$NAME-$STAMP.tgz"
ITEMS=""
for i in $BACKUP_ITEMS; do
    if [ -e "$i" ]; then ITEMS="$ITEMS $i"; fi
done
if [ -z "$ITEMS" ]; then
    echo "🟡 Nothing to back up"
    BACKUP=""
elif ! ( umask 077; tar czf "$BACKUP" $ITEMS ) 2>/dev/null; then
    rm -f "$BACKUP"
    echo "🟡 Some files are owned by root (written by the container): backing up through Docker"
    docker run --rm -v "$PWD:/w" -w /w alpine \
        sh -c "umask 077 && tar czf .backup.tmp $ITEMS && chown $(id -u):$(id -g) .backup.tmp"
    mv .backup.tmp "$BACKUP"
fi
if [ -n "$BACKUP" ]; then echo "🟢 Backup: $BACKUP ($(du -h "$BACKUP" | cut -f1))"; fi
ls -1t "$BACKUP_DIR"/"$NAME"-*.tgz 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm -f

# ---- step 2: rebuild + recreate ----
build_and_start() {
    export BUILD_BRANCH BUILD_COMMIT
    BUILD_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
    BUILD_COMMIT="$(git rev-parse --short HEAD)"
    # one-time migration: remove a container that was not created by compose
    if [ -n "$(docker ps -aq -f name="^${NAME}$")" ] && \
       [ -z "$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$NAME" 2>/dev/null)" ]; then
        docker rm -f "$NAME" >/dev/null
    fi
    docker compose up -d --build
}

# ---- step 3: health ----
wait_healthy() {
    local t=0 s
    while [ "$t" -lt "$HEALTH_WAIT" ]; do
        s="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' \
             "$NAME" 2>/dev/null || echo missing)"
        case "$s" in
            healthy) return 0 ;;
            running) if [ "$t" -ge 15 ]; then return 0; fi ;;          # no HEALTHCHECK: up 15 s counts as ok
            unhealthy|exited|dead|missing) if [ "$t" -ge 10 ]; then return 1; fi ;;
        esac
        sleep 3
        t=$((t + 3))
    done
    return 1
}

echo "🟡 2/3  Rebuilding and recreating (mounted data is kept)"
build_and_start
echo "🟡 3/3  Waiting up to ${HEALTH_WAIT}s for $NAME to be healthy"
if wait_healthy; then
    echo "🟢 $NAME is up on $BUILD_BRANCH @ $BUILD_COMMIT. Last log lines:"
    docker logs --tail 15 "$NAME" 2>&1 || true
    exit 0
fi

# ---- rollback ----
echo "🔴 The new version is NOT healthy. Logs:"
docker logs --tail 40 "$NAME" 2>&1 || true
if [ -z "$PREV" ] || [ "$PREV" = "$(git rev-parse HEAD)" ]; then
    echo "🔴 Nothing to roll back to (same commit). Backup: ${BACKUP:-none}"
    exit 1
fi
echo "🟡 Rolling back to ${PREV:0:7}"
if [ -n "$PREV_BRANCH" ] && [ "$(git rev-parse --abbrev-ref HEAD)" != "$PREV_BRANCH" ]; then
    git checkout "$PREV_BRANCH"                  # branch switch: the old branch still points at PREV
else
    git reset --hard "$PREV"                     # same branch: step back one update
fi
build_and_start
if wait_healthy; then
    echo "🟡 Rolled back: $NAME runs the previous version ${PREV:0:7}. Fix the code and update again."
    exit 2
fi
echo "🔴 The rollback is not healthy either. Your backup: ${BACKUP:-none}"
exit 1
