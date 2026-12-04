# CLAUDE.md

## Project
A voice-directed warehouse picking system modeled on Lucas Systems' Jennifer.
A voice assistant called **Nova** tells a picker where to go. The picker reads
back the slot's **check digit**, then says the **quantity picked**. Postgres
inventory updates on every confirmed pick.

## Stack
- PostgreSQL 16
- Python 3.12, FastAPI, psycopg 3 with plain SQL (no ORM), Pydantic v2, pytest
- React with Vite, browser Web Speech API
- Gemini (google-genai) for intent parsing (later phase)
- Postgres and the API run in Docker Compose; the React app runs with `npm run dev`.

## Layout
- `db/`: `schema.sql`, `seed.sql` (run automatically on first DB volume creation)
- `backend/app/`: `main.py`, `config.py`, `db.py`, `picking.py`, `routers/`
- `backend/tests/`: pytest
- `frontend/`: Vite React app
- `scripts/`: `reset_db.sh`

## Rules
- All config comes from environment variables, with a `.env.example` file.
- Never commit secrets. `.env` is in `.gitignore`.
- Every inventory change happens inside one database transaction on the server.
- The frontend and the AI never change inventory directly; they call the API.
- Write the SQL by hand and explain any query that uses a JOIN, lock, or subquery.
- Every new rule in `picking.py` gets at least one pytest test.
- Explain what you built in plain language at the end of each task.

## Commands
```bash
cp .env.example .env                  # first time only; set POSTGRES_PASSWORD (and API_PORT if 8000 is taken)
docker compose up -d --build          # start postgres + api (http://localhost:8000)
docker compose logs -f api            # follow api logs
docker compose exec api pytest        # run backend tests
cd frontend && npm install && npm run dev   # React app (http://localhost:5173)
docker compose down                   # stop (add -v to wipe the database volume)
```
