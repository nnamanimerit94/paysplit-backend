# PaySplit backend

PaySplit is a FastAPI sandbox API for allocating confirmed NGN salary deposits to savings and beneficiaries. PostgreSQL stores the journal, funds reservations, cycle executions and durable jobs. All amounts use kobo and percentage rules use basis points. The current sandbox readiness and limitations are in the [requirements matrix](docs/requirements-matrix.md).

## Local setup

Use Python 3.14 and Docker Compose. Create a project-local environment and start a fresh database.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
docker compose up -d --wait db
export DATABASE_URL="$(python -c 'from dotenv import dotenv_values; print(dotenv_values(".env")["DATABASE_URL"])')"
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `/` for links to `/docs`, `/health` and `/ready`. The [provider setup guide](docs/PROVIDER_SETUP.md) explains environment variables and sandbox prerequisites. The service accepts Supabase user access tokens. An external client calls Supabase Auth for signup, signin, refresh and recovery. The API fetches public signing keys and verifies user ownership on protected routes.

## Verification

```bash
python -m pytest -q
```

The default local suite uses SQLite where applicable. To exercise PostgreSQL concurrency and append-only enforcement, provide a dedicated, disposable PostgreSQL database in `TEST_DATABASE_URL`, then run:

```bash
DATABASE_URL="$TEST_DATABASE_URL" python -m alembic upgrade head
DATABASE_URL="$TEST_DATABASE_URL" python -m alembic check
python -m pytest -q
```

Adapter tests use injected HTTP failures and fixtures. Live provider flows require the candidate-owned sandbox configuration and separate evidence.

## API and deployment

- [OpenAPI export](docs/openapi.json) and [curl examples](docs/api-examples.md)
- [Architecture](docs/architecture.md) and [decisions](docs/decisions.md)
- [Reviewer notes](docs/REVIEWER_NOTES.md)
- [Deployment and scheduler runbook](docs/deployment.md)
- [Tool choices](docs/tool-choices.md) and [demo checklist](docs/demo.md)

Manual split execution in the local candidate requires a reviewed preview confirmation. Configure `SPLIT_PREVIEW_SECRET` privately before testing that flow. See the [API examples](docs/api-examples.md) for the preview and confirmation requests and [deployment notes](docs/deployment.md) for Production setup.
