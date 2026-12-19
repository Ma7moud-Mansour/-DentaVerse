#!/usr/bin/env bash
# Deploys the current working tree to the live demo at dentaverse.tekers.tech.
# Run from CI (see .github/workflows/deploy.yml, which builds the frontend
# first) or locally with the deploy key loaded and frontend/dist already built.
#
# IMPORTANT: this script must never run `npm ci`/`npm install` on the server.
# Doing that used to make the hosting provider's security scanner quarantine
# (silently delete) the entire app directory within about a minute, almost
# certainly because npm ci's burst of writing tens of thousands of small
# node_modules files in seconds reads like ransomware/malware behavior to an
# automated scanner. A `pip install` into a small venv did not trigger it, so
# that part stays server-side, but the frontend must already be built
# (frontend/dist present) before this script runs.
set -euo pipefail

REMOTE_HOST="tekers-dentaverse@187.124.165.183"
REMOTE_APP_DIR="/home/tekers-dentaverse/htdocs/dentaverse.tekers.tech/app"
REMOTE_DOCROOT="/home/tekers-dentaverse/htdocs/dentaverse.tekers.tech"
SSH_OPTS=(-o StrictHostKeyChecking=accept-new)

if [ ! -d frontend/dist ]; then
  echo "frontend/dist is missing -- build it first (npm --prefix frontend run build)." >&2
  exit 1
fi

echo "==> Syncing repository (including the already-built frontend/dist) to $REMOTE_HOST:$REMOTE_APP_DIR"
rsync -az --delete --inplace \
  --exclude ".git" \
  --exclude ".venv" \
  --exclude "node_modules" \
  --exclude "frontend/node_modules" \
  --exclude "data" \
  --exclude ".review" \
  --exclude "*.db" \
  --exclude "logs" \
  -e "ssh ${SSH_OPTS[*]}" \
  ./ "$REMOTE_HOST:$REMOTE_APP_DIR/"

echo "==> Installing backend dependencies and publishing the frontend to the nginx docroot"
# $REMOTE_APP_DIR is where the app source (and the Python venv) lives, but
# nginx's docroot for the domain is $REMOTE_DOCROOT itself (a sibling
# directory, not $REMOTE_APP_DIR/frontend/dist) -- without this step the
# site's index.html updates but its JS/CSS 404, since they were never copied
# where nginx looks. --exclude ".well-known" preserves existing ACME files.
ssh "${SSH_OPTS[@]}" "$REMOTE_HOST" bash -s <<EOF
set -euo pipefail
cd "$REMOTE_APP_DIR"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -q -r backend/requirements-core.txt
rsync -a --delete --inplace --exclude ".well-known" \
  "$REMOTE_APP_DIR/frontend/dist/" "$REMOTE_DOCROOT/"
chmod -R a+rX "$REMOTE_DOCROOT"
EOF

echo "==> Restarting the live service"
ssh "${SSH_OPTS[@]}" "$REMOTE_HOST" "sudo systemctl restart dentaverse.service"

echo "==> Deploy complete: https://dentaverse.tekers.tech"
