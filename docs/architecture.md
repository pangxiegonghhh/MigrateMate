# Architecture v0

Day 2 uses a dependency-free mock stack:

- `services/api/app/server.py`: local JSON API based on Python stdlib.
- `services/api/app/mock_data.py`: stable Day 2 mock payloads.
- `apps/web/src/`: static frontend that calls the local API.
- `scripts/dev.py`: starts API and web server together.

Later replacement path:

1. Replace stdlib API with FastAPI routers while preserving route contracts.
2. Replace static frontend with React + Vite while preserving page flow.
3. Add Tauri desktop shell after web/API flow is stable.
