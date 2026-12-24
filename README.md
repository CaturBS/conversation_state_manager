# Conversation State Manager

A conversation state machine engine for an Indonesian
spatial-planning chatbot. FastAPI + PostgreSQL, with a
Flutter state viewer.

Developed with AI assistance (Muse).

## How it works

Each user message runs through a sequential chain of states:

```
accept_message
  -> context_interpreter    (rules: language patterns + action)
  -> intent_classification  (IndoBERT)
  -> dialogue_act           (conversational action)
  -> active_intent          (the running task intent)
  -> router                 (one main router + 4 sub-routers)
  -> slot_extractor         (fills task slots)
  -> slot_question | task_confirm
  -> task_execute | reject_handler
  -> back to accept_message (SUSPEND, waiting for the next message)
```

Design principles:

- One state, one REST API call to an external service.
- Routers only read context; they never change it.
- Slots are filled only by the slot extractor, a single
  source of truth.
- Parameter, enum, and context field names are English;
  replies to the user are Indonesian.
- The conversational action can be decided by rules
  (context interpreter) without an LLM, switched by the
  `DIALOGUE_ACT_MODE=llm|compare|rule` environment variable.

## Running

Requires PostgreSQL and `DATABASE_URL` in the environment
(the `.env` file is not in this repo).

```bash
mamba activate conversation-state-manager
# or: conda activate conversation-state-manager
# If you use Python's default venv, you are on your own.
export DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/state_manager
alembic upgrade head
PYTHONPATH=src uvicorn conversation_state_manager.main:app --port 8000 --workers 1
```

Supporting services on separate ports: context interpreter
(18100), intent classification (18101), conversation act
dialogue (18102), slot extraction (18103), and the web
chat backend (8001).

## Viewer

The Flutter viewer lives in `state-machine-viewer/viewer`.
Build output is not stored in this repo; see
`README-viewer-build.md` for building and copying it
manually.

## License

MIT, see `LICENSE`.
