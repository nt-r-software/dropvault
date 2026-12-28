.PHONY: up down setup lint test-python test-infra test test-integration

up: ## Start LocalStack, provision it with Terraform, start the app
	docker compose up --build --detach --wait app
	@echo "DropVault: http://localhost:8000"

down: ## Stop everything and delete all local data
	docker compose down --volumes

setup: ## Install Python dev dependencies in .venv
	python3 -m venv .venv
	.venv/bin/pip install --quiet -r requirements-dev.txt

lint:
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .
	terraform fmt -check -recursive infra

test-python: ## API tests against an in-process fake AWS (moto)
	.venv/bin/pytest

test-infra: ## Terraform tests with a mocked AWS provider
	terraform -chdir=infra init -backend=false -input=false
	terraform -chdir=infra validate
	terraform -chdir=infra test

test: lint test-python test-infra

test-integration: ## Needs `make up` first
	.venv/bin/pytest -m integration
