# AccessLayer developer commands. Run `make help` to list them.

API   := services/api
WEB   := apps/web
PY    := $(API)/.venv/bin/python

.PHONY: help setup dev api web worker test test-api test-e2e lint bench clean

help: ## Show this help
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

setup: ## Install everything (Python venv + npm packages + test browser)
	cd $(API) && python3 -m venv .venv && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -e ".[dev]"
	cd $(WEB) && npm install && npx playwright install chromium

dev: ## Run the API (with embedded worker) and the web app together
	@echo ""
	@echo "  Open AccessLayer:  http://localhost:3000"
	@echo "  (The API runs on http://localhost:8000; the app uses it, you don't need to open it.)"
	@echo "  Press Ctrl+C to stop both."
	@echo ""
	@trap 'kill 0' INT TERM; \
	  (cd $(API) && .venv/bin/uvicorn accesslayer.api.app:app --reload --port 8000) & \
	  (cd $(WEB) && npm run dev) & \
	  wait

api: ## Run only the API
	cd $(API) && .venv/bin/uvicorn accesslayer.api.app:app --reload --port 8000

web: ## Run only the web app
	cd $(WEB) && npm run dev

worker: ## Run a standalone worker (set ACCESSLAYER_EMBEDDED_WORKER=false for the API)
	cd $(API) && .venv/bin/accesslayer-worker

test: test-api test-e2e ## Run all tests

test-api: ## Python unit + integration tests
	cd $(API) && .venv/bin/pytest -q

test-e2e: ## Browser end-to-end + axe accessibility tests
	cd $(WEB) && npm run test:e2e

lint: ## Lint and type-check
	cd $(API) && .venv/bin/ruff check accesslayer tests && .venv/bin/ruff format --check accesslayer tests
	cd $(WEB) && npm run typecheck

bench: ## Score the pipeline on the annotated benchmark documents
	cd $(API) && .venv/bin/accesslayer-bench ../../benchmarks/accessbench

clean: ## Delete local data (uploaded PDFs, database) and build output
	rm -rf .data $(WEB)/.next $(WEB)/test-results
