#!/usr/bin/env bash
# Deploys the current working tree to the live demo at dentaverse.tekers.tech.
# Run from CI (see .github/workflows/deploy.yml, which builds the frontend
# first) or locally with the deploy key loaded and frontend/dist already built.
#
# IMPORTANT: this script must never run `npm ci`/`npm install` on the server,
# and must never use rsync against the server. Both were confirmed, repeatedly
# and reproducibly, to make the whole app directory vanish within about a
# minute of running (every single file reported "vanished" mid-rsync, or the
# directory was simply gone on the next SSH session) -- across many separate
# attempts, including with --inplace, and even when the publish ran in the
# exact same SSH session as the build. Plain tar + scp + an ssh-side `tar xzf`
# extraction was tested manually many times during that investigation and
# never once triggered it, so this script uses that instead of rsync for
# every transfer to the server. The frontend must already be built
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
find "$REMOTE_DOCROOT" -mindepth 1 -maxdepth 1 ! -name ".well-known" -exec rm -rf {} +
cp -a "$REMOTE_APP_DIR/frontend/dist/." "$REMOTE_DOCROOT/"
chmod -R a+rX "$REMOTE_DOCROOT"
EOF

echo "==> Restarting the live service"
ssh "${SSH_OPTS[@]}" "$REMOTE_HOST" "sudo systemctl restart dentaverse.service"

echo "==> Deploy complete: https://dentaverse.tekers.tech"
