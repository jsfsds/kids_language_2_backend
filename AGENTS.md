# Repository Guidelines

## Project Structure & Module Organization
- `kids_language_2/` contains Django project settings, URL routing, and WSGI/ASGI entrypoints.
- `agent_system/` and `user_system/` are the main apps; keep business logic in `views.py`, `models.py`, `serializers.py`, and `mqtt_*.py` modules.
- `agent_system/agents/` stores LangChain-based agent implementations.
- `agent_system_v2/` is a secondary app area; treat changes here as isolated and document impact clearly.
- `*/migrations/` tracks schema history; keep migrations small and focused.
- `.docs/APIdoc/` holds API references (`agent_API.md`, `user_API.md`) and must be updated when endpoints change.

## Build, Test, and Development Commands
- `python -m venv .venv` then `.venv\\Scripts\\activate` to create/activate the local environment (Windows).
- `pip install -r requirements.txt` installs dependencies.
- `python manage.py migrate` applies database migrations.
- `python manage.py runserver` starts local development at `http://localhost:8000`.
- `python manage.py test` runs Django test suites (`agent_system/tests.py`, `user_system/tests.py`).
- `gunicorn -c kids_language_2/gunicorn_config.py kids_language_2.wsgi:application` runs a production-style server.

## Coding Style & Naming Conventions
- Use 4-space indentation and follow PEP 8.
- Use `snake_case` for functions/variables and `CamelCase` for classes/models.
- Follow Django conventions for app layout and settings.
- Run `black .` and `flake8 .` before committing.

## Testing Guidelines
- Use Django `TestCase` and place tests in each app¡¯s `tests.py`.
- Add or update tests whenever API behavior, model fields, serializers, or MQTT handlers change.
- Prefer explicit test names like `test_create_profile_returns_201`.

## Commit & Pull Request Guidelines
- Keep commit messages short and lowercase, matching existing history (for example: `update agent`, `updated docs`, `alpha v0.1.0`).
- Keep PRs focused; include a summary, verification steps, and notes on migrations or `.env` changes.
- If API behavior changes, update `.docs/APIdoc/` and call it out in the PR description.

## Security & Configuration Tips
- Never commit `.env`, secrets, or provider keys.
- Add new environment variables to `.env.example` with safe placeholders.
- Core external dependencies include PostgreSQL, EMQX (MQTT), and configured LLM providers.
