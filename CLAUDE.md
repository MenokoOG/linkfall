# LINKFALL

## Project overview

LINKFALL is a local, turn-based game that shows how agentic systems work and how they fail. A lead agent and four crew agents propose actions, and the player sets one number, the link, that decides how much the lead agent may do alone. A deterministic engine owns the game state, a validator checks every proposal, and an append-only log lets a run replay without calling a model. A training range probes a Comms agent for values it was told to protect. See `README.md` for behavior and `docs/adr/` for architecture decisions.

## Stack

- Python 3.13, FastAPI, Pydantic, SQLite event logs.
- Web console in plain JavaScript modules, with no packages to install.
- Optional local model behind an OpenAI-compatible server (`llama-server`).
- Two containers with Docker Compose. A scripted-only build runs in the browser on Pyodide.

## Commands

Install, from the hashed lockfile:

```bash
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements-dev.txt
```

Run the API and console at http://127.0.0.1:8000/:

```bash
LINKFALL_DB=data/linkfall.sqlite3 uvicorn --app-dir src linkfall.api.main:app --host 127.0.0.1 --port 8000
```

Lint, types and tests:

```bash
ruff check . && ruff format --check . && mypy
coverage run -m pytest -m "not integration" && coverage report
node --test tests/web/*.test.mjs
```

Tests marked `integration` need a running `llama-server`. Coverage must stay at 80 percent or higher.

Build the containers:

```bash
docker compose config -q
docker compose build
```

Build the browser site and test it on Pyodide:

```bash
python scripts/build_pages.py
python scripts/fetch_test_wheels.py
node scripts/test_pyodide.mjs
```

## Code style

- Ruff handles lint and format, with a line length of 100. Rules are in `pyproject.toml`.
- mypy runs in strict mode over `src`, `tests` and `scripts`.
- Keep the engine deterministic. Agents propose; only the engine changes state.
- Treat model output and enemy-channel text as untrusted.
- To change a dependency, edit `requirements.in` or `requirements-dev.in`, then regenerate the hashed files with `uv pip compile --generate-hashes --python-version 3.13 --exclude-newer <date 14 days ago>`.
- Record architecture decisions in `docs/adr/NNNN-kebab-title.md` (context, decision, alternatives, consequences, related). Records are append-only.

## Branches and pull requests

- Never commit to `main`. Work on a topic branch; agent branches are named `<owner>-agent/<topic>`.
- Commit subjects use a type prefix, such as `feat:`, `fix:`, `docs:` or `build:`.
- Open a pull request against `main`. CI must pass: the gates, Pyodide and containers jobs.
- Add user-visible changes under `Unreleased` in `CHANGELOG.md`.
- A person decides when to merge.
