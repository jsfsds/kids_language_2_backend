# Repository Guidelines

## Project Structure & Module Organization
- Core Django project settings and URL routing live in `kids_language_2/` (`settings.py`, `urls.py`, `db_router.py`, `gunicorn_config.py`).
- Domain apps:
  - `user_system/` for auth, user profiles, and dictionary progress.
  - `agent_system/` for legacy agent flows and MQTT integration.
  - `agent_system_v2/` for current agent pipeline, middleware, personas, and v2 APIs.
- Documentation and reference assets are in `.docs/` and `.docs/APIdoc/`.
- Migrations are kept per app in each `migrations/` directory.

## Build, Test, and Development Commands
- `python -m venv .venv` then `.venv\\Scripts\\activate` (Windows): create/activate local env.
- `pip install -r requirements.txt`: install Django, DRF, LangChain, MQTT, and tooling.
- `python manage.py migrate`: apply database migrations.
- `python manage.py runserver`: start local API server at `http://localhost:8000`.
- `python manage.py test`: run Django test suite.
- `black .` and `flake8 .`: format and lint before opening a PR.
- Production entrypoint: `gunicorn -c kids_language_2/gunicorn_config.py kids_language_2.wsgi:application`.

## Coding Style & Naming Conventions
- Follow PEP 8 with 4-space indentation.
- Use `snake_case` for modules/functions/variables, `PascalCase` for classes, and descriptive serializer/view names (e.g., `UserProfileSerializer`).
- Keep API routes namespaced by app (`/api/user/`, `/api/agent/`, `/api/v2/agent/`).
- Put environment-dependent values in `.env`; never hardcode secrets.

## Testing Guidelines
- Use Django `TestCase`/DRF API tests for models, serializers, views, and auth behavior.
- Prefer file names like `test_auth.py`, `test_agent_routes.py` if expanding beyond default `tests.py`.
- Include regression tests for bug fixes and database-routing-sensitive changes.

## Commit & Pull Request Guidelines
- Current history favors short messages (`update`, `updated ...`, `alpha x.y.z`). Keep messages brief but make scope explicit.
- Recommended format: `type(scope): summary` (example: `fix(agent_v2): handle empty summary payload`).
- PRs should include:
  - clear change summary and affected app(s),
  - linked issue/task,
  - test/lint commands run and results,
  - sample request/response when API behavior changes.

## Security & Configuration Tips
- Start from `.env.example`; keep `.env` local only.
- Validate PostgreSQL and MQTT credentials before running migrations or agent services.
