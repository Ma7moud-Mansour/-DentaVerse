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

echo "==> Installing backend dependencies and rebuilding frontend on the server"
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
EOF

echo "==> Publishing the built frontend to the nginx docroot"
# $REMOTE_APP_DIR is where the app source lives and gets built, but nginx's
# docroot for the domain is $REMOTE_DOCROOT itself (a sibling directory, not
# $REMOTE_APP_DIR/frontend/dist) -- without this step the site's index.html
# updates but its JS/CSS 404, since they were never copied where nginx looks.
# --exclude ".well-known" preserves ACME/certbot challenge files already there.
ssh "${SSH_OPTS[@]}" "$REMOTE_HOST" bash -s <<EOF
set -uo pipefail
rsync -a --delete --exclude ".well-known" \
  "$REMOTE_APP_DIR/frontend/dist/" "$REMOTE_DOCROOT/"
rc=\$?
# rsync exit 24 ("some files vanished before they could be transferred") is
# benign here -- it only means a transient file disappeared mid-copy, not
# that the publish failed; anything else should still fail the deploy.
if [ "\$rc" -ne 0 ] && [ "\$rc" -ne 24 ]; then
  exit "\$rc"
fi
chmod -R a+rX "$REMOTE_DOCROOT"
EOF

echo "==> Restarting the live service"
ssh "${SSH_OPTS[@]}" "$REMOTE_HOST" "sudo systemctl restart dentaverse.service"

echo "==> Deploy complete: https://dentaverse.tekers.tech"
