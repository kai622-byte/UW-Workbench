.DEFAULT_GOAL := help

# Ports: from the environment, else .env (each Conductor workspace has its own, written
# by scripts/conductor/setup.sh), else the usual 8000 and 5173.
dotenv = $(shell sed -n 's/^$(1)=//p' .env 2>/dev/null | tail -1)
API_PORT ?= $(or $(call dotenv,API_PORT),8000)
WEB_PORT ?= $(or $(call dotenv,WEB_PORT),5173)
# The model's route, as the API reads it; a Foundry route's report has a folder of its own.
MODEL_ROUTE ?= $(or $(call dotenv,MODEL_ROUTE),anthropic)
EVAL_OUT = evals/out$(if $(filter anthropic,$(MODEL_ROUTE)),,/$(MODEL_ROUTE))
.PHONY: help up down reset install services api web api-preview web-preview seed reseed inbox real-inbox agent-cases deliver poll tick hazards-check ofac-lists eval eval-record bombadil lint typecheck test check fmt

help: ## List the commands
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

# -- everything in Docker ------------------------------------------------------

up: ## Start the whole stack in Docker (http://localhost:5173)
	docker compose up --build

down: ## Stop the stack, keeping its data
	docker compose down

reset: ## Stop the stack and delete its data
	docker compose down --volumes

# -- running the code on your machine --------------------------------------------

install: ## Install Python and web dependencies
	uv sync --all-packages
	cd web && pnpm install

services: ## Start only PostgreSQL and Azurite in Docker
	docker compose up -d db azurite

api: ## Run the API with reload (http://localhost:8000/docs, or API_PORT)
	cd api && uv run uvicorn app.main:app --reload --port $(API_PORT)

web: ## Run the web app (http://localhost:5173, or WEB_PORT)
	cd web && API_PROXY_TARGET=http://localhost:$(API_PORT) pnpm dev --port $(WEB_PORT) --strictPort

api-preview: ## Run the local API without the reload watcher
	cd api && uv run uvicorn app.main:app --port $(API_PORT)

web-preview: ## Build and preview production assets locally on WEB_PORT
	cd web && pnpm build && API_PROXY_TARGET=http://localhost:$(API_PORT) pnpm preview --port $(WEB_PORT) --strictPort

seed: ## Migrate, then seed the database if it is empty
	cd api && uv run python -m app.seed --ground-truth ../synth/out/ground_truth.json

reseed: ## Delete all data, migrate and seed again
	cd api && uv run python -m app.seed --reset --ground-truth ../synth/out/ground_truth.json

inbox: ## Render sample broker emails to synth/out/inbox, ready to upload
	uv run uw-synth-docs --out synth/out/inbox

real-inbox: ## Render the demonstration cases that name real businesses (marked simulated) to synth/out/real-businesses
	uv run python -m uw_synth.cases --out synth/out/real-businesses

agent-cases: ## Render the four casualty cases for the underwriter agent (marked simulated) to synth/out/agent-cases
	uv run python -m uw_synth.cases --agent-cases --out synth/out/agent-cases

deliver: ## Post synthetic deliveries, one per line: make deliver KEY=wbk_... [URL=https://...] [BATCH=2]
	uv run python -m uw_synth.deliver --key "$(KEY)" --url "$(or $(URL),http://localhost:$(API_PORT))" --batch $(or $(BATCH),1)

poll: ## Take in .eml files waiting in the local mailbox folder (.local/mailbox)
	cd api && uv run python -m app.intake.poll

tick: ## Run the scheduled work now for today: each person's brief
	cd api && uv run python -m app.tick

hazards-check: ## Ask each public hazard service once about a public landmark and print the answers
	bash scripts/hazards-check.sh

ofac-lists: ## Download OFAC's sanctions lists, keep a publication not held before; print their dates and counts
	bash scripts/ofac-lists.sh

# -- extraction accuracy ----------------------------------------------------------

eval: ## Accuracy per field, per provider, from recorded model responses, for one route (what CI runs)
	MODEL_MODE=replay uv run uw-eval --out $(EVAL_OUT)

eval-record: ## Same, calling the model for anything not recorded yet (needs the route's key)
	MODEL_MODE=record uv run uw-eval --out $(EVAL_OUT)

# -- exploration -------------------------------------------------------------------

bombadil: ## Explore the running stack at random for TIME (default 5m), checking web/bombadil/workbench.ts; changes its data, so make reseed after
	cd web && E2E_BASE_URL=http://localhost:$(WEB_PORT) BOMBADIL_TIME_LIMIT=$(or $(TIME),5m) pnpm test:bombadil

# -- checks (the same ones CI runs) ----------------------------------------------

.PHONY: audit cso security-tests
audit: ## Check both lockfiles against published advisories, including development tools
	bash scripts/ci/dependency-audit.sh

security-tests: ## Exercise the workbench's access and audit controls on the test database
	uv run --frozen --all-packages pytest -n 4 api/tests/access api/tests/test_auth.py \
		api/tests/test_ownership.py api/tests/test_schema.py api/tests/test_agent_contract.py \
		api/tests/test_review_pack.py api/tests/test_submissions.py api/tests/test_security_checks.py \
		api/tests/test_databricks.py api/tests/test_agent_foundry.py api/tests/test_installation_controls.py \
		api/tests/test_deletion.py api/tests/test_installation.py

cso: audit ## Run the security review before release (Docker and test PostgreSQL required)
	bash scripts/ci/cso.sh
	$(MAKE) security-tests

lint: ## Lint Python and TypeScript
	uv run python scripts/ci/comment-policy.py
	uv run ruff check .
	uv run ruff format --check .
	cd web && pnpm lint

typecheck: ## Type-check Python and TypeScript
	uv run mypy
	cd web && pnpm typecheck

test: ## Run all tests (needs PostgreSQL: make services)
	uv run pytest -n 4 --dist loadfile
	cd web && pnpm test

check: lint typecheck test ## Lint, type-check and test

fmt: ## Format Python code
	uv run ruff format .
	uv run ruff check --fix .

.PHONY: install-package
install-package: ## Build a private release from HEAD into an owner-only OUT directory outside Git
	@test -n "$(OUT)" || (echo 'Set OUT to a private directory outside the repository.' >&2; exit 1)
	python3 -I scripts/build-install.py "$(OUT)"
