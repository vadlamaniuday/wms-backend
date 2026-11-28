# Warehouse Management System — API

Django REST Framework API for a 5×5 warehouse floor. It owns the warehouse
grid, pallets, shuttle, occupancy history, users and role-based permissions.

The React UI lives in a separate repository:
https://github.com/vadlamaniuday/wms-frontend

Hosted API: https://wms-api-5ed0.onrender.com  
Hosted UI: https://wms-frontend-flax.vercel.app

## Runtime and stack

| Item | Value |
| --- | --- |
| Python | 3.12–3.13 (tested on 3.13.7) |
| Django | 6.1.3 |
| Django REST Framework | 3.18.3 |
| Local database | SQLite, path from `SQLITE_PATH` |
| Hosted database | PostgreSQL through `DATABASE_URL` (Render Postgres used for the demo) |
| Auth | DRF token authentication |
| Server | `runserver` locally, Gunicorn on the hosted service |

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

Copy-Item .env.example .env
# Edit .env: set DJANGO_SECRET_KEY and the six EVAL_* demo credentials.

python manage.py migrate --noinput
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000 --noreload
```

Readiness check: `GET http://127.0.0.1:8000/health/` returns
`{"status": "ok", "database": "ok"}` without authentication.

The evaluator convention is also supported:

```bash
python manage.py migrate --noinput
python manage.py runserver 127.0.0.1:<port> --noreload
```

`SQLITE_PATH` takes precedence over `DATABASE_URL`, so the evaluator can pin the
local database file even if a hosted connection string is present. If neither is
set, `db.sqlite3` in the project root is used.

## Environment variables

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django signing key. Required outside local development. |
| `DJANGO_DEBUG` | `1`/`0`; defaults to `1` locally. Use `0` on the hosted API. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names. |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated HTTPS origins if Django admin is used on a host. |
| `SQLITE_PATH` | Local SQLite file path. Wins over `DATABASE_URL`. |
| `DATABASE_URL` | PostgreSQL connection string, e.g. a Render internal URL or Neon with `sslmode=require`. |
| `CORS_ALLOWED_ORIGINS` | Comma-separated UI origins allowed to call the API. |
| `EVAL_ADMIN_USERNAME` / `EVAL_ADMIN_PASSWORD` | Seeded demo admin. |
| `EVAL_AUDITOR_USERNAME` / `EVAL_AUDITOR_PASSWORD` | Seeded demo auditor. |
| `EVAL_TECHNICIAN_USERNAME` / `EVAL_TECHNICIAN_PASSWORD` | Seeded demo technician. |

Hosted passwords should be disposable values of 12–128 characters with no
whitespace. They are supplied only through the hosting provider's environment
settings and are never stored in this repository.

## Demo data and history

`python manage.py seed_demo` is idempotent:

- ensures the 25 locations (`A1` transfer point + 24 storage cells);
- creates the single `SHTL-01` shuttle if missing;
- creates or updates the three demo accounts from `EVAL_*`;
- seeds eight deterministic demo pallets once, only when no `DEMO-*` pallet
  exists;
- seeds six end-of-day occupancy snapshots once. Today's point is always
  computed live by the API.

No destructive reset command is provided. To start over, point `SQLITE_PATH` at
a fresh file (or use a fresh hosted database), migrate, and seed again.

`python manage.py record_snapshot [--date YYYY-MM-DD]` records the current
occupancy for the selected day. A daily scheduler can call it near 23:59 UTC so
history grows automatically.

## API surface

All endpoints except `POST /api/auth/login/` and `/health/` require
`Authorization: Token <token>`.

| Method | Path | Roles |
| --- | --- | --- |
| POST | `/api/auth/login/` | Public |
| POST | `/api/auth/logout/` | Any authenticated |
| GET | `/api/auth/me/` | Any authenticated |
| GET | `/api/locations/` | Admin, auditor, technician |
| GET | `/api/pallets/<id>/` | Admin, auditor, technician |
| POST | `/api/operations/load/` | Admin, technician |
| POST | `/api/operations/unload/` | Admin, technician |
| GET | `/api/shuttle/` | Admin, auditor, technician |
| GET | `/api/dashboard/summary/` | Admin, auditor |
| GET | `/api/dashboard/history/?days=7` | Admin, auditor |
| GET/POST | `/api/users/` | Admin |
| PATCH | `/api/users/<id>/` | Admin |
| POST | `/api/users/<id>/password/` | Admin |
| GET | `/health/` | Public |

Load/unload validation and concurrency rules are documented in the UI
repository's `DESIGN.md`. In short: one active pallet per storage cell, globally
unique pallet numbers and barcodes, `A1` is never a load destination, occupied
destinations return `409`, and unloaded pallets are retained with status
`REMOVED` for audit.

## Tests

```bash
python manage.py test
```

The suite covers authentication, map visibility, load/unload success and failure
paths, duplicate handling, transfer-point rejection, permissions, database
constraints, dashboard counts/history and user administration. Current result:
**70 tests passing**.

## Evaluation configuration

`evaluation.json` supplies:

- `DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost`
- `CORS_ALLOWED_ORIGINS={ui_url}`
- setup command `python manage.py seed_demo`
- readiness path `/health/`

The seed command reads the six `EVAL_*` variables supplied by the harness. It
does not contain a universal password.

## Hosted deployment notes

- Start command: `gunicorn api.wsgi:application --bind 0.0.0.0:$PORT`.
- Set `DJANGO_DEBUG=0`, a strong `DJANGO_SECRET_KEY`, the hosted
  `DJANGO_ALLOWED_HOSTS`, the Vercel UI URL in `CORS_ALLOWED_ORIGINS`, and
  `DATABASE_URL`.
- Run `python manage.py collectstatic --noinput` for the Django admin/browsable
  API assets, served by WhiteNoise.
- Run `python manage.py migrate` and `python manage.py seed_demo` once with the
  hosted environment variables.
- Free hosted PostgreSQL is persistent. Do not rely on an ephemeral service
  filesystem for durable data.
- The free API service may sleep and cold-start slowly; this affects only the
  hosted demonstration, not local evaluation.
- The free Render PostgreSQL instance expires on 2026-12-28, which covers the
  required 14-day hosted demonstration window after the submission deadline.

## Differences between SQLite and PostgreSQL

- SQLite is used for local evaluation and is the default. Writes serialize, so
  the load/unload transaction is effectively serialized even though
  `select_for_update()` is a no-op.
- PostgreSQL performs real row locking. The partial unique index on active
  pallet locations remains the final safeguard on both databases.
- Constraints, validation, history and permissions behave identically.
