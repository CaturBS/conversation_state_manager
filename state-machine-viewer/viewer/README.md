# State Machine Viewer (Flutter Web)

Generic viewer for the conversation state machine: conversation
list, state diagram drawn from `GET /states` metadata, raw context
as a JSON tree, message list, step history with context diff, and
debug actions (step, coordinator scan, send test message with a
manual `chat_id`).

It knows nothing about specific states or context fields — add a
state in Python and the diagram follows; change the context shape
and the JSON tree follows.

## Build and serve (normal use)

From the project root:

```bash
./build_viewer.sh
```

This builds the WASM web bundle (`flutter build web --wasm
--base-href /viewer/`) and copies it to
`src/conversation_state_manager/static/viewer/`. FastAPI serves it
at `http://localhost:8000/viewer` when `DEBUG_ENDPOINTS=1` — same
origin as the API, so no CORS. Browsers without WasmGC support fall
back to the JavaScript build automatically.

## Develop

```bash
cd viewer
flutter run -d web-server --web-port 7357 \
  --dart-define=API_BASE_URL=http://localhost:8000
```

Note: during development the page origin differs from the API
origin, so the browser will block API calls unless the state
manager allows CORS. The built-and-served mode above avoids that
entirely; use it if calls fail in dev mode.

## Requirements

- Flutter v3.50.0 (web enabled)
- State manager running with `DEBUG_ENDPOINTS=1` (the viewer API
  and static mount exist only then; never enable in production)
