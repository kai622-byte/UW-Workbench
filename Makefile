.DEFAULT_GOAL := help
.PHONY: help up down reset install services api web seed reseed inbox poll eval eval-record lint typecheck test check fmt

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

api: ## Run the API with reload (http://localhost:8000/docs)
	cd api && uv run uvicorn app.main:app --reload --port 8000

web: ## Run the web app (http://localhost:5173)
	cd web && pnpm dev

seed: ## Migrate, then seed the database if it is empty
	cd api && uv run python -m app.seed --ground-truth ../synth/out/ground_truth.json

reseed: ## Delete all data, migrate and seed again
	cd api && uv run python -m app.seed --reset --ground-truth ../synth/out/ground_truth.json

inbox: ## Render sample broker emails to synth/out/inbox, ready to upload
	uv run uw-synth-docs --out synth/out/inbox

poll: ## Take in .eml files waiting in the local mailbox folder (.local/mailbox)
	cd api && uv run python -m app.intake.poll

# -- extraction accuracy ----------------------------------------------------------

eval: ## Accuracy per field, per provider, from recorded model responses (what CI runs)
	MODEL_MODE=replay uv run uw-eval --out evals/out

eval-record: ## Same, calling the model for anything not recorded yet (needs ANTHROPIC_API_KEY)
	MODEL_MODE=record uv run uw-eval --out evals/out

# -- checks (the same ones CI runs) ----------------------------------------------

lint: ## Lint Python and TypeScript
	uv run ruff check .
	uv run ruff format --check .
	cd web && pnpm lint

typecheck: ## Type-check Python and TypeScript
	uv run mypy
	cd web && pnpm typecheck

test: ## Run all tests (needs PostgreSQL: make services)
	uv run pytest
	cd web && pnpm test

check: lint typecheck test ## Lint, type-check and test

fmt: ## Format Python code
	uv run ruff format .
	uv run ruff check --fix .
