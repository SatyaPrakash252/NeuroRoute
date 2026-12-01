#!/usr/bin/env bash
set -euo pipefail

python -m ruff check backend bench tests scripts
python -m ruff format --check backend bench tests scripts
python -m mypy backend --ignore-missing-imports
python -m pytest tests/ --cov=backend/core --cov-report=term-missing --cov-fail-under=80 -q

cd frontend
npm run lint
npm run typecheck
npm run test
npm run build
