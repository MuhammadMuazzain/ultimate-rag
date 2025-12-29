.PHONY: help install setup dev test clean docker-build docker-up docker-down ssh lint format

help:
	@echo "Available commands:"
	@echo "  make install       - Install dependencies"
	@echo "  make setup         - Setup project (create dirs, download models)"
	@echo "  make dev           - Run development server"
	@echo "  make worker        - Run Celery worker"
	@echo "  make flower        - Run Flower monitoring"
	@echo "  make test          - Run tests"
	@echo "  make lint          - Run linting"
	@echo "  make format        - Format code"
	@echo "  make clean         - Clean generated files"
	@echo "  make docker-build  - Build Docker containers"
	@echo "  make docker-up     - Start Docker containers"
	@echo "  make docker-down   - Stop Docker containers"
	@echo "  make ssh           - SSH into web container"

install:
	pip install -r requirements.txt
	python -m spacy download en_core_web_sm

setup:
	mkdir -p data/shared_drives data/vector_db logs
	python scripts/init_db.py

dev:
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

worker:
	celery -A app.celery_app worker --loglevel=info

flower:
	celery -A app.celery_app flower --port=5555

test:
	pytest tests/ -v --cov=app --cov-report=html

lint:
	flake8 app/ --max-line-length=120
	mypy app/

format:
	black app/ tests/
	isort app/ tests/

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache .coverage htmlcov

docker-build:
	docker-compose build

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

ssh:
	docker-compose exec web bash

