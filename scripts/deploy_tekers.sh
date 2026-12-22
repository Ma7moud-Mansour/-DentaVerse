#!/usr/bin/env bash
# Deploys the current working tree to the live demo at dentaverse.tekers.tech.
# Run from CI (see .github/workflows/deploy.yml, which builds the frontend
# first) or locally with the deploy key loaded and frontend/dist already built.
#
# The frontend must already be built (frontend/dist present) before this
# script runs.
#
# NOTE on a since-fixed self-inflicted bug: REMOTE_APP_DIR lives INSIDE
# REMOTE_DOCROOT (at "$REMOTE_DOCROOT/app"), not alongside it. The docroot
# cleanup step below used to delete every top-level entry under
# REMOTE_DOCROOT except ".well-known" -- which included "app" itself, so
# every deploy destroyed the very app/backend/venv directory it had just
# unpacked a few lines earlier. That looked exactly like an external,
# periodic hosting-level wipe (triggered by any deploy, regardless of
# rsync vs tar, npm vs no npm) and cost a long investigation before the
# actual cause -- our own `find ... -exec rm -rf` -- was found. The fix is
# to also exclude "app" from that cleanup.
set -euo pipefail

# Deployment targets default to the existing demo host so CI continues working
# until host/path values are migrated into GitHub Secrets (e.g. REMOTE_HOST,
# REMOTE_APP_DIR, REMOTE_DOCROOT). Override them via environment variables when set.
REMOTE_HOST="${REMOTE_HOST:-tekers-dentaverse@187.124.165.183}"
REMOTE_APP_DIR="${REMOTE_APP_DIR:-/home/tekers-dentaverse/htdocs/dentaverse.tekers.tech/app}"
REMOTE_DOCROOT="${REMOTE_DOCROOT:-/home/tekers-dentaverse/htdocs/dentaverse.tekers.tech}"
SSH_OPTS=(-o StrictHostKeyChecking=accept-new)

if [ ! -d frontend/dist ]; then
  echo "frontend/dist is missing -- build it first (npm --prefix frontend run build)." >&2
  exit 1
fi

WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

echo "==> Packing the repository (including the already-built frontend/dist)"
tar czf "$WORKDIR/app.tar.gz" \
  --exclude ".git" \
  --exclude ".venv" \
  --exclude "node_modules" \
  --exclude "frontend/node_modules" \
  --exclude "data" \
  --exclude ".review" \
  --exclude "*.db" \
  --exclude "logs" \
  .

echo "==> Shipping it to $REMOTE_HOST:$REMOTE_APP_DIR"
scp "${SSH_OPTS[@]}" "$WORKDIR/app.tar.gz" "$REMOTE_HOST:/tmp/dentaverse_app.tar.gz"

echo "==> Installing backend dependencies and publishing the frontend to the nginx docroot"
# $REMOTE_APP_DIR is where the app source (and the Python venv) lives, but
# nginx's docroot for the domain is $REMOTE_DOCROOT itself (a sibling
# directory, not $REMOTE_APP_DIR/frontend/dist) -- without this step the
# site's index.html updates but its JS/CSS 404, since they were never copied
# where nginx looks.
ssh "${SSH_OPTS[@]}" "$REMOTE_HOST" bash -s <<EOF
set -euo pipefail
mkdir -p "$REMOTE_APP_DIR"
cd "$REMOTE_APP_DIR"
tar xzf /tmp/dentaverse_app.tar.gz
rm -f /tmp/dentaverse_app.tar.gz
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -q -r backend/requirements-core.txt
mkdir -p "$REMOTE_DOCROOT"
find "$REMOTE_DOCROOT" -mindepth 1 -maxdepth 1 ! -name ".well-known" ! -name "app" -exec rm -rf {} +
cp -a "$REMOTE_APP_DIR/frontend/dist/." "$REMOTE_DOCROOT/"
chmod -R a+rX "$REMOTE_DOCROOT"
EOF

echo "==> Restarting the live service"
ssh "${SSH_OPTS[@]}" "$REMOTE_HOST" "sudo systemctl restart dentaverse.service"

echo "==> Deploy complete: https://dentaverse.tekers.tech"
