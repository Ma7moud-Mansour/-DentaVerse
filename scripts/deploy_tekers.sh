#!/usr/bin/env bash
# Deploys the current working tree to the live demo at dentaverse.tekers.tech.
# Run from CI (see .github/workflows/deploy.yml) or locally with the deploy key loaded.
set -euo pipefail

REMOTE_HOST="tekers-dentaverse@187.124.165.183"
REMOTE_APP_DIR="/home/tekers-dentaverse/htdocs/dentaverse.tekers.tech/app"
REMOTE_DOCROOT="/home/tekers-dentaverse/htdocs/dentaverse.tekers.tech"
SSH_OPTS=(-o StrictHostKeyChecking=accept-new)

echo "==> Syncing repository to $REMOTE_HOST:$REMOTE_APP_DIR"
rsync -az --delete \
  --exclude ".git" \
  --exclude ".venv" \
  --exclude "node_modules" \
  --exclude "frontend/node_modules" \
  --exclude "frontend/dist" \
  --exclude "data" \
  --exclude ".review" \
  --exclude "*.db" \
  --exclude "logs" \
  -e "ssh ${SSH_OPTS[*]}" \
  ./ "$REMOTE_HOST:$REMOTE_APP_DIR/"

echo "==> Installing backend dependencies, rebuilding frontend, and publishing on the server"
# The frontend build and the docroot publish run in the SAME ssh session/shell
# (not two separate "ssh ... <<EOF" connections) on purpose: a previous version
# of this script opened a fresh connection for the publish step right after the
# build step's connection closed, and rsync reported every single file in
# frontend/dist as "vanished" (exit 24) -- the build's writes hadn't finished
# settling on the server's filesystem from a new connection's point of view
# yet. Keeping both in one session/process avoids that race entirely.
# $REMOTE_APP_DIR is where the app source lives and gets built, but nginx's
# docroot for the domain is $REMOTE_DOCROOT itself (a sibling directory, not
# $REMOTE_APP_DIR/frontend/dist) -- without the publish step the site's
# index.html updates but its JS/CSS 404, since they were never copied where
# nginx looks. --exclude ".well-known" preserves existing ACME/certbot files.
ssh "${SSH_OPTS[@]}" "$REMOTE_HOST" bash -s <<EOF
set -euo pipefail
cd "$REMOTE_APP_DIR"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -q -r backend/requirements-core.txt
cd frontend
npm ci --no-audit --no-fund
npm run build
cd ..
rsync -a --delete --exclude ".well-known" \
  "$REMOTE_APP_DIR/frontend/dist/" "$REMOTE_DOCROOT/"
chmod -R a+rX "$REMOTE_DOCROOT"
EOF

echo "==> Restarting the live service"
ssh "${SSH_OPTS[@]}" "$REMOTE_HOST" "sudo systemctl restart dentaverse.service"

echo "==> Deploy complete: https://dentaverse.tekers.tech"
