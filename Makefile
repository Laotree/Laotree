.PHONY: check test

check:
	python3 -m py_compile .github/scripts/update_summary.py

test:
	python3 -m unittest discover -s tests -v
