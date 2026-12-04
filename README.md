# Nova Voice Picking

A voice-directed warehouse picking system. Nova tells the picker where to go,
the picker reads back the slot's check digit and says the quantity picked, and
inventory in Postgres updates on every confirmed pick.

## Quick start
```bash
cp .env.example .env                  # set POSTGRES_PASSWORD (and API_PORT if 8000 is taken)
docker compose up -d --build          # Postgres + API on http://localhost:8000
curl http://localhost:8000/health
cd frontend && npm install && npm run dev   # http://localhost:5173
```

See `CLAUDE.md` for project rules and layout.
