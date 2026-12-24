#!/usr/bin/env bash
# Build the Flutter state-machine viewer (WASM) and copy the result
# into the state manager's static folder, where FastAPI serves it
# under /viewer when DEBUG_ENDPOINTS=1.
set -euo pipefail

cd "$(dirname "$0")"

cd viewer
# --base-href /viewer/ is required: the build is served under
# /viewer, not at the root. Without it the page loads but every
# asset 404s.
flutter build web --wasm --base-href /viewer/
cd ..

DEST="src/conversation_state_manager/static/viewer"
mkdir -p "$DEST"
rm -rf "${DEST:?}"/*
cp -r viewer/build/web/. "$DEST/"

echo "Viewer built and copied to $DEST"
echo "Run the state manager with DEBUG_ENDPOINTS=1, then open:"
echo "  http://localhost:8000/viewer"
