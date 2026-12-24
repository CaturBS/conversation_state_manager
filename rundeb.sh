COORDINATOR_STARTUP_DELAY=0 COORDINATOR_POLL_INTERVAL=5 COORDINATOR_DEBOUNCE=0.2 PYTHONPATH=src python -m uvicorn conversation_state_manager.main:app --port 8000 --workers 1
