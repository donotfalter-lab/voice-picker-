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
- `db/`: `schema.sql`, `seed.sql` (run automatically on first DB volume creation), `practice.sql`
- `backend/app/`: `main.py`, `config.py`, `db.py`, `picking.py`, `routers/`
- `backend/tests/`: pytest
- `frontend/`: Vite React app
- `scripts/`: `reset_db.sh`

## Domain notes
- Check digits are 3 digits (100–999), fixed per slot in seed.sql.
- Each item has exactly ONE pick slot (floor level, `slot_type='pick'`, `locations.item_id`).
  Extra stock sits in reserve slots overhead (`slot_type='reserve'`); pickers never go there.
- A **drop** = a reach-truck driver moving stock from reserve down into the pick slot.
- If the pick slot can't cover the line, the picker picks what's there, the task is `short`,
  a `drop_requests` row is opened, and the picker moves on (no waiting, no second slot).
- `pick_sequence` is the walking path over pick slots (snake through aisles, freezer last).
- Seed test cases: SKU 10006 napkins (5 in pick slot, 40 in reserve → short 3 + drop) and
  SKU 10011 chicken (2 total, nothing in reserve → true short).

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
./scripts/reset_db.sh                 # wipe + reseed the warehouse (schema.sql then seed.sql)
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /db/practice.sql'
cp frontend/.env.example frontend/.env   # first time; set VITE_API_URL to your API port
cd frontend && npm install && npm run dev   # React app (http://localhost:5173)
docker compose down                   # stop (add -v to wipe the database volume)
```
