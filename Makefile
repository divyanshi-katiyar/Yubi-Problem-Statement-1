.PHONY: run test benchmark serve

run:
	python -m src.cli --demo

test:
	pytest -v

benchmark:
	python -m benchmarks.run_benchmarks

serve:
	python -m src.cli --serve --port 8000
