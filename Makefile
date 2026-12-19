.PHONY: test golibcue lint go-test

test: golibcue
	uv run --locked python -m pytest --cov=cue --cov-report=term-missing

golibcue:
	./golibcue/build.sh

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

go-test:
	cd golibcue && go test -race -cover ./...
