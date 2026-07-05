# Repository Guidelines

## Project Overview
- `quantop` is a local financial data analysis MVP.
- Backend: Python, FastAPI, SQLAlchemy, SQLite, APScheduler, pandas.
- Frontend: Vue 3, TypeScript, Vite, ECharts.
- Runtime database defaults to `data/quantop.db`; do not commit local `.db` files.

## Layout
- `backend/app/api`: FastAPI routes.
- `backend/app/core`: settings, database, logging, shared runtime state.
- `backend/app/data_sources`: data-source clients and normalization.
- `backend/app/factors`: factor calculation logic.
- `backend/app/jobs`: scheduler setup.
- `backend/app/models`: SQLAlchemy models.
- `backend/app/schemas`: Pydantic response/request schemas.
- `backend/app/services`: application service layer.
- `frontend/src/components`: reusable Vue components.
- `frontend/src/views`: route-level Vue views.
- `frontend/src/lib/api.ts`: frontend API client.
- `scripts/init_db.py`: database initialization helper.
- `docs`: architecture and project notes.

## Backend Commands
Run from the repository root unless noted.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
python scripts\init_db.py
```

Start the API:

```powershell
cd backend
..\.venv\Scripts\Activate.ps1
python run.py
```

The API defaults to `http://127.0.0.1:8000/api`; Swagger is at `http://127.0.0.1:8000/docs`.

Optional scheduler:

```powershell
python run.py --scheduler
```

Data source can be selected with:

```powershell
$env:QUANTOP_DATA_SOURCE = "akshare"
$env:QUANTOP_DATA_SOURCE = "baostock"
```

## Frontend Commands

```powershell
cd frontend
npm install
npm run dev
npm run build
```

The Vite dev server defaults to `http://127.0.0.1:3000`.

If the backend API base changes:

```powershell
$env:VITE_API_BASE = "http://127.0.0.1:8000/api"
npm run dev
```

## Verification
- Backend currently has no dedicated test command in the repo. Prefer focused smoke checks through FastAPI endpoints after backend changes.
- Frontend verification command is `npm run build`; it runs `vue-tsc -b` and `vite build`.
- For schema/model/service changes, initialize a fresh local SQLite database with `python scripts\init_db.py` when practical.

## Coding Notes
- Preserve the existing layered backend style: routes should stay thin and delegate to services.
- Keep data-source-specific behavior in `backend/app/data_sources` and normalized domain behavior in services/factors.
- Use SQLAlchemy models in `models`, Pydantic schemas in `schemas`, and avoid mixing those responsibilities.
- Keep frontend API shape centralized in `frontend/src/lib/api.ts`.
- Vue views should compose reusable components from `frontend/src/components` when behavior repeats.
- Avoid broad refactors while feature work is in progress; this repo may have uncommitted local changes.

## Git Hygiene
- Check `git status --short` before editing.
- Do not overwrite local database files, generated logs, or unrelated dirty files.
- Do not revert existing uncommitted changes unless explicitly asked.
