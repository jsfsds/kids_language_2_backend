# Repository Guidelines

## Project Structure & Module Organization
- `kids_language_2/` holds Django project settings, URLs, and WSGI/ASGI entrypoints.
- `agent_system/` and `user_system/` are Django apps; business logic lives in `views.py`, `models.py`, `serializers.py`, and `mqtt_*.py`.
- `agent_system/agents/` contains LangChain-based agent implementations.
- `*/migrations/` tracks schema changes; keep migrations small and focused.
- `.docs/APIdoc/` stores API documentation that should be updated with endpoint changes.
- `manage.py` is the main CLI entrypoint; `requirements.txt` lists dependencies.

## Build, Test, and Development Commands
- `python -m venv venv` then `venv\Scripts\activate` to create and activate a local venv (Windows).
- `pip install -r requirements.txt` to install dependencies.
- `python manage.py migrate` to apply database migrations.
- `python manage.py runserver` to run the dev server at `http://localhost:8000`.
- `gunicorn -c kids_language_2/gunicorn_config.py kids_language_2.wsgi:application` for production-style runs.

## Coding Style & Naming Conventions
- Use 4-space indentation, snake_case for Python functions/variables, and CamelCase for classes.
- Follow Django conventions for app layout and settings organization.
- Format with `black .` and lint with `flake8 .` before committing.
- Keep secrets in `.env`; update `.env.example` when introducing new variables.

## Testing Guidelines
- Tests live in `agent_system/tests.py` and `user_system/tests.py` using Django `TestCase`.
- Run the full suite with `python manage.py test`.
- Add or update tests when changing API behavior or data models.

## Commit & Pull Request Guidelines
- Keep commit messages short and lowercase; recent history uses simple phrases like `update agent` or version tags like `alpha v0.1.0`.
- Pull requests should include a brief summary, steps to verify, and notes on migrations or `.env` changes.
- If API behavior changes, update `.docs/APIdoc/` and mention it in the PR.

## Security & Configuration Tips
- Do not commit `.env` or API keys; use `.env.example` for placeholders.
- Required services: PostgreSQL, EMQX (MQTT), and external LLM providers configured via environment variables.
