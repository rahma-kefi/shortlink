.PHONY: install run test lint
install:
		pip install -r requirements-dev.txt
run:
	API_KEY=$${API_KEY:-dev-secret} uvicorn app.main:app --reload
test:
	 pytest -q
lint:
	 ruff check . && ruff format --check .