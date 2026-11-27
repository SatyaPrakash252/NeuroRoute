.PHONY: check lint test smoke-bench bench setup dev clean

# === Primary gate: must pass before every commit ===
check: lint test smoke-bench
	@echo "✅ All checks passed."

# === Linting ===
lint:
	python -m ruff check backend bench tests scripts
	python -m ruff format --check backend bench tests scripts
	python -m mypy backend --ignore-missing-imports
	cd frontend && npm run lint && npm run typecheck
	@echo "Lint passed."

# === Tests ===
test:
	python -m pytest tests/ --cov=backend/core --cov-report=term-missing --cov-fail-under=80 -x -q
	cd frontend && npm run test
	@echo "Tests passed."

# === Smoke benchmark (small, fast - runs 10 queries on val set) ===
smoke-bench:
	python bench/scripts/run_benchmark.py --system B5 --split val --max-queries 10
	@echo "Smoke benchmark complete."

# === Full benchmark (all systems, full test set) ===
bench:
	python bench/scripts/run_benchmark.py --all-systems --split test \
		--output-dir bench/results/full_$$(date +%Y%m%d_%H%M%S)_$$(git rev-parse --short HEAD 2>/dev/null || echo "nogit")
	python bench/scripts/run_ablations.py \
		--output-dir bench/results/ablations_$$(date +%Y%m%d_%H%M%S)_$$(git rev-parse --short HEAD 2>/dev/null || echo "nogit")
	python bench/scripts/generate_reports.py --results-dir bench/results/ --output-dir bench/reports/
	@echo "✅ Full benchmark complete. Results in bench/results/, reports in bench/reports/"

# === Setup ===
setup:
	python -m pip install -e ".[dev]"
	cd frontend && npm install
	python bench/scripts/download_datasets.py
	@echo "✅ Setup complete. Copy .env.example to .env and add your API keys."

# === Dev servers ===
dev-backend:
	cd backend && uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	cd frontend && npm run dev

dev: 
	@echo "Run 'make dev-backend' and 'make dev-frontend' in separate terminals."

# === Docker ===
docker-up:
	docker-compose up --build

docker-down:
	docker-compose down

# === Clean ===
clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	rm -f *.db *.sqlite *.sqlite3
	@echo "✅ Cleaned."
